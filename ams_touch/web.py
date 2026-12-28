"""LAN-only pre-alpha WebUI; no direct Pelorus access from browsers."""
import base64
import hmac
import json
import os
import re
import secrets
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from .pelorus import Pelorus
from .diagnostics import MESSAGES, SetupError, data_problem
from .gui import preflight, GUIBlocked, layout
from .vision import AMSViewportError
from .slots import read_slot, slot_label
from .assign import assign_slot, UnverifiedWrite, PendingSettingsError
from .catalog import scan, save_catalog
from .colors import suggest, load_overrides, remember
from .operations import operation_lock, OperationBusy
from .scheduler import status, refresh_interval
from .telemetry import Telemetry, start_from_env, temperature_unit_from_env
from .activity import inspect as inspect_activity
from . import usage
from .settings import Settings
from .timing import timed
from .preset_lookup import resolve as resolve_presets

SLOTS=('A1','A2','A3','A4')
STARTUP_READ_TIMEOUT=600
STARTUP_NAVIGATION_TIMEOUT=90
STARTUP_STUDIO_WAIT='Waiting for Bambu Studio Device tab and AMS controls to become ready. Check its container if this persists.'
STARTUP_RETRYABLE_PELORUS=frozenset(('pelorus_connection','pelorus_response','pelorus_tls_handshake'))

class PrinterUnavailable(ValueError):
    pass

class StartupPreflightPending(RuntimeError):
    """Startup preflight failed before any GUI interaction was attempted."""

def valid_snapshot(data):
    if not isinstance(data,dict): return False
    try:
        saved=datetime.fromisoformat(data['saved_at']); rows=data['slots']
        return (saved.tzinfo is not None and saved<=datetime.now(timezone.utc)
                and isinstance(rows,list) and len(rows)==4
                and all(isinstance(row,dict) and isinstance(row.get('profile'),str)
                        and row['profile'].strip() and isinstance(row.get('color'),str)
                        and re.fullmatch(r'#[0-9A-Fa-f]{8}',row['color']) for row in rows)
                and [row.get('slot') for row in rows]==list(SLOTS))
    except (ValueError,TypeError,KeyError): return False

def load_snapshot(path):
    try:
        data=json.loads(path.read_text())
        if valid_snapshot(data): return data
    except (OSError,ValueError,TypeError): pass
    return None

class WebState:
    def __init__(self, data_dir='/data', factory=Pelorus, telemetry=None, settings=None, settings_env=None):
        self.telemetry=telemetry if telemetry is not None else Telemetry()
        self.temperature_unit=temperature_unit_from_env(settings_env)
        self.settings=settings; self.settings_env=settings_env; self.settings_pending=False
        self.preset_dir=os.environ.get('AMS_MQTT_PRESET_DIR','')
        self.system_preset_dir=os.environ.get('AMS_MQTT_SYSTEM_PRESET_DIR','')
        self.printer_profile=os.environ.get('AMS_MQTT_PRINTER_PROFILE','')
        self.data=Path(data_dir); self.factory=factory
        suffix=settings.catalog_suffix() if settings is not None else ''
        self.catalog=self.data/('filaments'+suffix+'.json'); self.overrides=self.data/'colors.json'; self.usage_file=self.data/'filament-usage.json'
        self.guard=threading.Lock(); self.slots=[]; self.job={'state':'idle','message':'Read AMS to begin.'}
        self.slot_cache=self.data/('slots'+suffix+'.json'); self.cached=load_snapshot(self.slot_cache)
        if self.cached: self.job['message']='Saved AMS snapshot is unverified. Confirm printer idle and tap Read AMS to unlock editing.'
        self.token=secrets.token_urlsafe(32)
        self.startup_cancel=threading.Event()
        self.startup_started=False
        self.data_error=None; self.last_data_probe=0
        self.check_data()
    def check_data(self):
        previous=self.data_error
        self.data_error=data_problem(self.data)
        self.last_data_probe=time.monotonic()
        if self.data_error and self.data_error!=previous:
            print('AMS-Touch storage: '+MESSAGES[self.data_error],flush=True)
        return self.data_error
    def profiles(self):
        if not status(self.catalog)['last_sync']: return []
        try: data=json.loads(self.catalog.read_text())['manufacturers']
        except FileNotFoundError: return []
        overrides=load_overrides(self.overrides)
        history={}
        for row in usage.ranked(usage.load(self.usage_file)):
            history.setdefault((row['manufacturer'],row['profile']),[]).append({k:row[k] for k in ('color','count','last_used')})
        return [{'manufacturer':m,'profile':p,**suggest(m,p,overrides=overrides),'usage':history.get((m,p),[])} for m,ps in data.items() for p in ps]
    def reset_usage(self):
        with self.guard:
            if self.job['state']=='running' or self.settings_pending: raise OperationBusy('An operation is already running or settings are being applied')
            if self.check_data(): raise SetupError(self.data_error)
            with operation_lock(self.data): usage.reset(self.usage_file)
    def save_settings(self, data):
        if self.settings is None: raise ValueError('Web setup unavailable')
        with self.guard:
            if self.job['state']=='running' or self.settings_pending: raise OperationBusy('Wait for the current operation to finish.')
            if self.check_data(): raise SetupError(self.data_error)
            try: self.settings.save(data)
            except (ValueError,SetupError): raise
            except Exception: raise ValueError('Could not verify or save setup. Check Bambu Studio and appdata.') from None
            self.startup_cancel.set()
            self.settings_pending=True
            self.slots=[]
            self.job={'state':'idle','message':'Settings saved. Reloading AMS-Touch…'}
    def snapshot(self):
        with self.guard:
            if self.data_error and time.monotonic()-self.last_data_probe>=15: self.check_data()
            return {'settings_required':bool(self.settings and not self.settings.configured()),'data_diagnostic':MESSAGES.get(self.data_error),'slots':list(self.slots),'cached_slots':self.cached if not self.slots else None,'job':dict(self.job),'catalog':status(self.catalog),'csrf':self.token,'telemetry':self.telemetry.snapshot(),'temperature_unit':self.temperature_unit,'printer':self.telemetry.printer_snapshot()}
    def require_available(self, data):
        mode=data.get('idle_mode','manual')
        if mode not in ('manual','auto'):
            raise PrinterUnavailable('Invalid idle confirmation mode.')
        admission=self.telemetry.printer_snapshot()['admission']
        if admission=='blocked':
            raise PrinterUnavailable('Printer or AMS is busy; wait until it is idle.')
        if mode=='auto' and admission!='auto':
            raise PrinterUnavailable('Automatic idle verification is no longer available; check printer and retry.')

    def begin_startup_read(self):
        """On by default, one shot per process; never fall back to manual authorization."""
        enabled=(os.environ if self.settings_env is None else self.settings_env).get('AMS_AUTO_READ_ON_START','true').strip().lower()
        if enabled not in ('true','false'):
            print('Startup AMS read: invalid setting; disabled.',flush=True)
        if enabled!='true': return None
        with self.guard:
            if self.startup_started or self.startup_cancel.is_set() or (self.settings and not self.settings.configured()): return None
            self.startup_started=True
            if self.check_data():
                self.job['message']=MESSAGES[self.data_error]
                print('Startup AMS read: skipped; appdata unavailable.',flush=True)
                return None
            if not status(self.catalog)['last_sync']:
                print('Startup AMS read: skipped; initial catalog setup required.',flush=True)
                return None
            if not self.telemetry.config or not self.telemetry.config.verify:
                self.job['message']='Startup AMS read skipped: verified MQTT required. Tap Read AMS when idle.'
                print('Startup AMS read: skipped; verified MQTT required.',flush=True)
                return None
            self.job.update(startup='waiting',message='Waiting for a current report confirming the printer and AMS are idle.')
            worker=threading.Thread(target=self.wait_for_startup_read,daemon=True)
            worker.start()
            return worker

    def startup_studio_ready(self):
        """Read-only desktop readiness probe; never navigate or click while waiting."""
        client=self.factory()
        try:
            layout(client.desktop())
        finally:
            client.close()

    def wait_for_startup_read(self, timeout=STARTUP_READ_TIMEOUT, interval=2):
        deadline=time.monotonic()+timeout
        wait_message='Waiting for a current report confirming the printer and AMS are idle.'
        while not self.startup_cancel.is_set() and time.monotonic()<deadline:
            try:
                self.require_available({'idle_mode':'auto'})
                # Unraid containers have independent boot toggles. Wait for the
                # upstream GUI to exist, without doing any GUI recovery or operation.
                # A fully resolved MQTT read does not depend on the Studio GUI.
                if self.fast_read({'idle_mode':'auto'}) is None:
                    self.startup_studio_ready()
                if time.monotonic()>=deadline or self.startup_cancel.is_set(): break
                # The startup waiter owns the read attempt. A pre-interaction
                # readiness failure can release the lock and return to waiting.
                retry=self.start({'action':'read','confirmed':True,'idle_mode':'auto'},startup=True,startup_deadline=deadline)
                if not retry:
                    self.startup_cancel.set()
                    return
                if wait_message!=STARTUP_STUDIO_WAIT:
                    print('Startup AMS read: '+STARTUP_STUDIO_WAIT,flush=True)
                wait_message=STARTUP_STUDIO_WAIT
            except PrinterUnavailable:
                wait_message='Waiting for a current report confirming the printer and AMS are idle.'
            except SetupError as exc:
                if exc.code=='pelorus_tls_handshake' and wait_message!=MESSAGES[exc.code]:
                    print('Startup AMS read: '+MESSAGES[exc.code],flush=True)
                wait_message=MESSAGES[exc.code]
                if exc.code not in STARTUP_RETRYABLE_PELORUS:
                    break # Configuration/authentication failures need operator action.
            except (GUIBlocked, OSError, KeyError, TypeError):
                wait_message='Waiting for Bambu Studio desktop to become ready. Check its container if this persists.'
            except (OperationBusy,ValueError):
                break
            with self.guard:
                if self.job['state']=='idle' and not self.startup_cancel.is_set():
                    self.job['message']=wait_message
            self.startup_cancel.wait(max(0,min(interval,deadline-time.monotonic())))
        with self.guard:
            if not self.startup_cancel.is_set() and self.job['state']=='idle':
                self.job.pop('startup',None)
                self.job['message']='Startup AMS read skipped: '+wait_message+' Tap Read AMS when idle and Studio is ready.'
                print('Startup AMS read: skipped; '+wait_message,flush=True)
            self.startup_cancel.set()

    def start(self, data, *, startup=False,startup_deadline=None):
        if not isinstance(data,dict) or data.get('confirmed') is not True: raise ValueError('Confirm printer idle and reserve Bambu Studio.')
        action=data.get('action')
        if action not in ('read','refresh','assign'): raise ValueError('Invalid operation')
        with self.guard:
            if self.settings_pending: raise OperationBusy('Settings are being applied.')
            if self.settings and not self.settings.configured(): raise SetupError('pelorus_configuration')
            if startup and (self.startup_cancel.is_set() or self.job['state']!='idle'):
                raise OperationBusy('Startup read superseded by another operation')
            if self.job['state']=='running': raise OperationBusy('A WebUI operation is already running')
            if self.check_data(): raise SetupError(self.data_error)
            if action!='refresh' and not status(self.catalog)['last_sync']:
                raise ValueError('Initial catalog refresh required. Refresh catalog first.')
            self.require_available(data)
            expected=None
            if action=='assign':
                slot=data.get('slot'); m=data.get('manufacturer'); p=data.get('profile'); color=data.get('color')
                if slot not in SLOTS or not isinstance(color,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',color): raise ValueError('Invalid slot or color')
                if not any(x['manufacturer']==m and x['profile']==p for x in self.profiles()): raise ValueError('Profile is not in the current catalog')
                expected=next((x for x in self.slots if x['slot']==slot),None)
                if expected is None or data.get('expected')!={k:expected[k] for k in ('profile','color')}: raise ValueError('Read AMS again; selected slot is stale')
                expected={k:expected[k] for k in ('profile','color')}
                if not isinstance(data.get('remember',False),bool): raise ValueError('Invalid remember option')
            # An accepted manual operation takes precedence over the startup waiter.
            if not startup: self.startup_cancel.set()
            self.job={'state':'running','message':'Automatic startup AMS read: waiting for GUI lock...' if startup else 'Waiting for GUI lock...','action':action}
            if startup: self.job['startup']='reading'
            if action=='refresh' and not status(self.catalog)['last_sync']:
                self.job['initial_setup']=True
            if not startup:
                threading.Thread(target=self.run,args=(dict(data),expected),daemon=True).start()
                return
        # Already on the startup worker thread; do not spawn an untracked read
        # or cancel the waiter until the attempt has succeeded or failed finally.
        return self.run(dict(data),expected,startup=True,startup_deadline=startup_deadline)
    def progress(self,message,step=None,total=None):
        with self.guard:
            self.job['message']=message
            if step is not None: self.job.update(step=step,total=total)
    def read_all(self,client,prefix='',data=None):
        slots=[]
        for i,s in enumerate(SLOTS,1):
            if data is not None: self.require_available(data)
            self.progress(prefix+'Reading '+slot_label(s)+'...',i,len(SLOTS)); slots.append(read_slot(client,s))
        if data is not None: self.require_available(data)
        return slots
    def profile_fingerprint(self,manufacturer,profile):
        # The catalog scan captures whole profile panes, rejects duplicate lists.
        # Recheck that the stored list is unique before using it for early clicks.
        try:
            brands=json.loads(self.catalog.read_text())['manufacturers']
            names=brands[manufacturer]
            if not isinstance(names,list) or not all(isinstance(n,str) and n for n in names):
                return None
            expected=frozenset(names)
            if profile not in expected or len(expected)!=len(names):
                return None
            if any(brand!=manufacturer and frozenset(other)==expected for brand,other in brands.items()):
                return None
            return expected
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            return None

    def mqtt_diagnostic(self,operation,reason):
        if os.environ.get('AMS_TIMING','false').lower()=='true':
            print(f'MQTT {operation}: {reason}',flush=True)

    def resolve_mqtt_presets(self,report,operation,manufacturer=None):
        args=(self.preset_dir,self.catalog,report,lambda reason:self.mqtt_diagnostic(operation,reason))
        if self.system_preset_dir:
            return resolve_presets(*args,manufacturer,self.system_preset_dir,self.printer_profile)
        return resolve_presets(*args,manufacturer) if manufacturer is not None else resolve_presets(*args)

    def fast_read(self,data):
        # Only a read operation, and only with fresh verified idle and a complete
        # resolved report. No GUI clicks, no MQTT publish, no changes to write guards.
        if not (self.preset_dir or self.system_preset_dir) or data.get('idle_mode')!='auto':
            self.mqtt_diagnostic('Read AMS','preset directory not configured or manual idle mode')
            return None
        if self.telemetry.printer_snapshot()['admission']!='auto':
            self.mqtt_diagnostic('Read AMS','fresh verified idle not available')
            return None
        report=self.telemetry.slot_snapshot()
        if report is None:
            self.mqtt_diagnostic('Read AMS',self.telemetry.slot_snapshot_diagnostic())
            return None
        with timed('Resolve MQTT slot identities'):
            rows=self.resolve_mqtt_presets(report,'Read AMS')
        latest=self.telemetry.slot_snapshot()
        if not rows: return None
        if latest is None or latest['rows']!=report['rows']:
            self.mqtt_diagnostic('Read AMS','report changed or expired during lookup')
            return None
        self.require_available(data)
        return rows

    def mqtt_verify_assignment(self,slot,desired,manufacturer=None):
        # Caller has invalidated snapshots after the commit click returned.
        # Require a newly received, complete, verified report; no waiting or publish.
        if not (self.preset_dir or self.system_preset_dir):
            return None
        report=self.telemetry.slot_snapshot()
        if report is None:
            self.mqtt_diagnostic('assignment readback',self.telemetry.slot_snapshot_diagnostic())
            return None
        # Still require a full four-tray report, but verifying one changed slot
        # does not depend on resolving the identities of unrelated spools.
        if slot not in SLOTS: return None
        selected=tuple(r for r in report['rows'] if r[0]==SLOTS.index(slot))
        if len(selected)!=1: return None
        rows=self.resolve_mqtt_presets({**report,'rows':selected},'assignment readback',manufacturer)
        latest=self.telemetry.slot_snapshot()
        if not rows: return None
        if latest is None or latest['rows']!=report['rows']:
            self.mqtt_diagnostic('assignment readback','report changed or expired during lookup')
            return None
        observed=next(({k:r[k] for k in ('profile','color')} for r in rows if r['slot']==slot),None)
        if observed!=desired:
            self.mqtt_diagnostic('assignment readback','reported profile or color differs from requested settings')
            return None
        return observed

    def run(self,data,expected,*,startup=False,startup_deadline=None):
        action=data['action']; new_slots=None; catalog_saved=False
        try:
            with operation_lock(self.data):
                if action!='refresh' and not status(self.catalog)['last_sync']:
                    raise ValueError('Initial catalog refresh required')
                self.require_available(data)
                (self.data/'refresh-approval.json').unlink(missing_ok=True)
                if action=='read':
                    self.progress('Checking complete MQTT slot report...')
                    new_slots=self.fast_read(data)
                if new_slots is not None:
                    message='All four slots read from verified local MQTT. No changes submitted.'
                    print('AMS read: complete local MQTT snapshot resolved; GUI not used.',flush=True)
                else:
                    if action=='read' and (self.preset_dir or self.system_preset_dir):
                        print('AMS read: MQTT snapshot unavailable or ambiguous; using GUI.',flush=True)
                    client=self.factory()
                    self.progress("Checking Bambu Studio windows and Device tab...")
                    with timed('WebUI GUI preflight'):
                        if startup:
                            interaction_attempted=False
                            def before_action():
                                nonlocal interaction_attempted
                                self.require_available(data)
                                if startup_deadline is not None and time.monotonic()>=startup_deadline:
                                    raise StartupPreflightPending()
                                interaction_attempted=True
                            navigation_timeout=STARTUP_NAVIGATION_TIMEOUT
                            if startup_deadline is not None:
                                navigation_timeout=min(navigation_timeout,max(0,startup_deadline-time.monotonic()))
                            try:
                                detection=preflight(client,before_recovery=before_action,before_action=before_action,navigation_timeout=navigation_timeout)
                            except (GUIBlocked,SetupError) as exc:
                                client.close()
                                if interaction_attempted or (isinstance(exc,SetupError) and exc.code not in STARTUP_RETRYABLE_PELORUS):
                                    raise
                                raise StartupPreflightPending() from None
                            # A confirmed navigation may have spent the remaining
                            # startup window. Do not open any slot after it expires.
                            if startup_deadline is not None and time.monotonic()>=startup_deadline:
                                raise StartupPreflightPending()
                        else:
                            detection=preflight(client,before_recovery=lambda:self.require_available(data))
                    with timed('WebUI GUI activity inspection'):
                        if os.environ.get("AMS_REUSE_PREFLIGHT_DETECTION","true").lower()=="true" and isinstance(detection,tuple) and len(detection)==3:
                            activity=inspect_activity(client,detection=detection)
                        else:
                            activity=inspect_activity(client)
                    if activity.get('state') in ('running','paused','busy'):
                        raise PrinterUnavailable('Bambu Studio shows active printing; wait until idle.')
                    self.require_available(data)
                    if action=='read':
                        with timed('WebUI Read AMS four slots'):
                            new_slots=self.read_all(client,data=data)
                        message='All four slots read. No changes submitted.'
                    elif action=='refresh':
                        self.progress('Scanning filament catalog...')
                        def scan_progress(*args, **kwargs):
                            self.require_available(data)
                            self.progress(*args, **kwargs)
                        save_catalog(self.catalog,scan(client,progress=scan_progress)); catalog_saved=True
                        # Keep the same GUI lock and idle confirmation for both read-only phases.
                        new_slots=self.read_all(client,'Catalog refreshed. ',data=data)
                        message='Catalog refreshed and all four AMS slots read. No changes submitted.'
                    else:
                        self.progress('Checking '+slot_label(data['slot'])+' and applying confirmed settings...')
                        self.telemetry.invalidate_slot_snapshot()
                        options={}
                        if (self.preset_dir or self.system_preset_dir) and os.environ.get('AMS_MQTT_VERIFY_ASSIGNMENT','false').lower()=='true':
                            options=dict(after_commit_click=self.telemetry.invalidate_slot_snapshot,verify_committed=lambda slot,desired:self.mqtt_verify_assignment(slot,desired,data['manufacturer']))
                        if os.environ.get('AMS_PROFILE_READY_POLL','false').lower()=='true':
                            fingerprint=self.profile_fingerprint(data['manufacturer'],data['profile'])
                            if fingerprint is not None: options['expected_profiles']=fingerprint
                            else: print('Profile readiness: catalog fingerprint unavailable; using normal pacing.',flush=True)
                        try:
                            with timed('WebUI assignment workflow'):
                                result=assign_slot(client,data['slot'],data['manufacturer'],data['profile'],data['color'],lambda:True,expected=expected,progress=self.progress,before_commit=lambda:self.require_available(data),**options)
                        finally:
                            self.telemetry.invalidate_slot_snapshot() # Require a subsequent report after any attempted assignment.
                        if result['status'] not in ('no-change','verified-readback'): raise RuntimeError('Assignment not verified')
                        new_slots=[{**x,**{k:result[k] for k in ('profile','color')}} if x['slot']==data['slot'] else x for x in self.slots]
                        message='Verified '+slot_label(data['slot'])+'.' if result['status']=='verified-readback' else 'No change needed.'
                        if result.get('verification_source')=='mqtt': message='Verified '+slot_label(data['slot'])+' via MQTT.'
                        if result['status']=='verified-readback' and (result['profile']!=expected['profile'] or result['color'].upper()!=expected['color'].upper()):
                            try: usage.record(self.usage_file,data['manufacturer'],result['profile'],result['color'])
                            except Exception: message+=' Usage history could not be saved.'
                        if data.get('remember'):
                            try: remember(self.overrides,data['manufacturer'],data['profile'],data['color'])
                            except Exception: message+=' Color preference could not be saved.'
                if new_slots is not None:
                    candidate={'saved_at':datetime.now(timezone.utc).isoformat(),'slots':new_slots}
                    if valid_snapshot(candidate):
                        try:
                            save_catalog(self.slot_cache,candidate)
                            self.cached=candidate
                        except OSError: message+=' Startup snapshot could not be saved.'
            with self.guard:
                if new_slots is not None: self.slots=new_slots
                self.job={'state':'done','message':message,'action':action}
            if startup: print('Startup AMS read: completed using verified idle evidence.',flush=True)
        except StartupPreflightPending:
            # The GUI lock has exited before exposing idle/waiting, so a manual
            # operation can safely supersede the startup attempt between probes.
            with self.guard:
                self.job={'state':'idle','startup':'waiting','message':STARTUP_STUDIO_WAIT}; self.slots=[]
            return True
        except SetupError as exc:
            message=MESSAGES[exc.code]+' Read AMS again before editing; do not resend an uncertain assignment.'
            print('AMS-Touch setup: '+MESSAGES[exc.code],flush=True)
            with self.guard: self.job={'state':'error','message':message,'action':action}; self.slots=[]
        except OSError as exc:
            import errno
            with self.guard:
                problem=self.check_data() or ('data_storage' if exc.errno in (errno.EACCES,errno.EPERM,errno.ENOSPC,errno.EROFS,errno.EDQUOT) else None)
                message=MESSAGES[problem] if problem else 'Operation failed. Check Bambu Studio and appdata before retrying.'
                print('AMS-Touch operation: '+message,flush=True)
                self.job={'state':'error','message':message+' Read AMS again before editing; do not resend an uncertain assignment.','action':action}; self.slots=[]
        except PrinterUnavailable as exc:
            with self.guard: self.job={'state':'error','message':str(exc)+' Read AMS again before editing.','action':action}; self.slots=[]
        except OperationBusy:
            with self.guard: self.job={'state':'error','message':'Another AMS-Touch operation is running. Read again when idle.','action':action}; self.slots=[]
        except AMSViewportError:
            with self.guard: self.job={'state':'error','message':'AMS viewport or edit icons are not safely visible. Resize Bambu Studio or increase its virtual display width so all four AMS slots and the external spool edit icon are visible, then Read AMS again.','action':action}; self.slots=[]
        except GUIBlocked:
            with self.guard: self.job={'state':'error','message':'Bambu Studio not ready. Close unexpected dialogs, open Device with AMS visible, confirm printer idle and retry.','action':action}; self.slots=[]
        except PendingSettingsError:
            with self.guard: self.job={'state':'error','message':'Pending filament or color did not verify. NOT committed. Inspect Bambu Studio, close the pending dialog without confirming, and read AMS again.','action':action}; self.slots=[]
        except UnverifiedWrite:
            with self.guard: self.job={'state':'error','message':'Write outcome unverified. Inspect Bambu Studio and read AMS again. Do not resend blindly.','action':action}; self.slots=[]
        except Exception:
            # No remote exception text, credentials or HTTP response payloads in UI/logs.
            with self.guard: self.job={'state':'error','message':('Catalog saved, but AMS read failed. Check Bambu Studio Device tab, close unexpected dialogs and tap Read AMS to retry.' if catalog_saved else 'Catalog refresh failed. Check Bambu Studio Device tab, close unexpected dialogs and retry.') if action=='refresh' else 'Operation aborted. Check Bambu Studio Device tab, close unexpected dialogs and read AMS again.','action':action}; self.slots=[]

def handler_for(state, username, password):
    expected=('Basic '+base64.b64encode((username+':'+password).encode()).decode()).encode()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def send(self,code,body,kind='application/json; charset=utf-8'):
            if not isinstance(body,bytes): body=json.dumps(body).encode()
            self.send_response(code); self.send_header('Content-Type',kind); self.send_header('Content-Length',str(len(body)))
            self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('X-Frame-Options','DENY')
            self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers(); self.wfile.write(body)
        def auth(self):
            supplied=self.headers.get('Authorization','').encode()
            if hmac.compare_digest(supplied,expected): return True
            self.send_response(401); self.send_header('WWW-Authenticate','Basic realm="AMS-Touch"'); self.send_header('Content-Length','0'); self.send_header('Cache-Control','no-store'); self.end_headers(); return False
        def do_GET(self):
            if not self.auth(): return
            try:
                if self.path=='/api/state': self.send(200,state.snapshot())
                elif self.path=='/api/catalog': self.send(200,state.profiles())
                elif self.path=='/api/settings' and state.settings is not None:
                    self.send(200,{**state.settings.public(),'csrf':state.token,'data_diagnostic':state.snapshot()['data_diagnostic']})
                elif self.path in ('/','/app.js','/app.css','/mode.js','/enhanced.css','/settings','/settings.js','/settings.css'):
                    name,kind={'/':('index.html','text/html'),'/app.js':('app.js','application/javascript'),'/app.css':('app.css','text/css'),'/mode.js':('mode.js','application/javascript'),'/enhanced.css':('enhanced.css','text/css'),'/settings':('settings.html','text/html'),'/settings.js':('settings.js','application/javascript'),'/settings.css':('settings.css','text/css')}[self.path]
                    self.send(200,(Path(__file__).parent/'static'/name).read_bytes(),kind+'; charset=utf-8')
                else: self.send(404,{'error':'Not found'})
            except Exception: self.send(500,{'error':'Unable to read application data'})
        def do_POST(self):
            if not self.auth(): return
            if self.path not in ('/api/operation','/api/usage/reset','/api/settings'): return self.send(404,{'error':'Not found'})
            if not hmac.compare_digest(self.headers.get('X-AMS-CSRF',''),state.token): return self.send(403,{'error':'Missing or expired request token. Reload page.'})
            if self.headers.get('Content-Type','').split(';')[0]!='application/json': return self.send(415,{'error':'JSON required'})
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=8192: raise ValueError('Invalid request size')
                data=json.loads(self.rfile.read(size))
                if self.path=='/api/settings':
                    state.save_settings(data)
                    try: self.send(200,{'saved':True})
                    finally: threading.Thread(target=self.server.shutdown,daemon=True).start()
                elif self.path=='/api/usage/reset':
                    if not isinstance(data,dict) or set(data)!={'confirmed'} or data['confirmed'] is not True: raise ValueError('Confirm usage history reset')
                    state.reset_usage(); self.send(200,{'reset':True})
                else:
                    state.start(data); self.send(202,{'accepted':True})
            except OperationBusy as exc: self.send(409,{'error':str(exc)})
            except (ValueError,TypeError) as exc: self.send(400,{'error':str(exc)})
            except Exception: self.send(500,{'error':'Operation could not start'})
    return Handler

def serve(data_dir):
    refresh_interval() # Validate cadence before accepting requests.
    username=os.environ.get('AMS_WEB_USER','admin'); password=os.environ.get('AMS_WEB_PASSWORD','')
    if not username or ':' in username or len(password)<12: raise ValueError('Set AMS_WEB_USER and AMS_WEB_PASSWORD (12+ characters)')
    # Rebuild the server and telemetry after an authenticated settings save. The
    # container keeps running as UID 10001; there is no Docker socket or host script.
    while True:
        settings=Settings(data_dir)
        effective=settings.effective()
        state=WebState(data_dir, factory=lambda:Pelorus(env=effective),
                       telemetry=start_from_env(effective), settings=settings, settings_env=effective)
        server=ThreadingHTTPServer(('0.0.0.0',8080),handler_for(state,username,password))
        print('AMS-Touch LAN test WebUI listening on port 8080; HTTP only, do not expose externally.',flush=True)
        try:
            state.begin_startup_read()
            server.serve_forever()
        finally:
            state.startup_cancel.set()
            state.telemetry.stop()
            server.server_close()
        if not state.settings_pending: break
