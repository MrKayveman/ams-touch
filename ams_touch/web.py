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
from .gui import preflight, GUIBlocked
from .slots import read_slot, slot_label
from .assign import assign_slot, UnverifiedWrite, PendingSettingsError
from .catalog import scan, save_catalog
from .colors import suggest, load_overrides, remember
from .operations import operation_lock, OperationBusy
from .scheduler import status, refresh_interval
from .telemetry import Telemetry, start_from_env, temperature_unit_from_env
from .activity import inspect as inspect_activity

SLOTS=('A1','A2','A3','A4')
STARTUP_READ_TIMEOUT=600

class PrinterUnavailable(ValueError):
    pass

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
    def __init__(self, data_dir='/data', factory=Pelorus, telemetry=None):
        self.telemetry=telemetry if telemetry is not None else Telemetry()
        self.temperature_unit=temperature_unit_from_env()
        self.data=Path(data_dir); self.factory=factory
        self.catalog=self.data/'filaments.json'; self.overrides=self.data/'colors.json'
        self.guard=threading.Lock(); self.slots=[]; self.job={'state':'idle','message':'Read AMS to begin.'}
        self.slot_cache=self.data/'slots.json'; self.cached=load_snapshot(self.slot_cache)
        if self.cached: self.job['message']='Saved AMS snapshot is unverified. Confirm printer idle and tap Read AMS to unlock editing.'
        self.token=secrets.token_urlsafe(32)
        self.startup_cancel=threading.Event()
        self.startup_started=False
    def profiles(self):
        if not status(self.catalog)['last_sync']: return []
        try: data=json.loads(self.catalog.read_text())['manufacturers']
        except FileNotFoundError: return []
        overrides=load_overrides(self.overrides)
        return [{'manufacturer':m,'profile':p,**suggest(m,p,overrides=overrides)} for m,ps in data.items() for p in ps]
    def snapshot(self):
        with self.guard:
            return {'slots':list(self.slots),'cached_slots':self.cached if not self.slots else None,'job':dict(self.job),'catalog':status(self.catalog),'csrf':self.token,'telemetry':self.telemetry.snapshot(),'temperature_unit':self.temperature_unit,'printer':self.telemetry.printer_snapshot()}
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
        enabled=os.environ.get('AMS_AUTO_READ_ON_START','true').strip().lower()
        if enabled not in ('true','false'):
            print('Startup AMS read: invalid setting; disabled.',flush=True)
        if enabled!='true': return None
        with self.guard:
            if self.startup_started or self.startup_cancel.is_set(): return None
            self.startup_started=True
            if not status(self.catalog)['last_sync']:
                print('Startup AMS read: skipped; initial catalog setup required.',flush=True)
                return None
            if not self.telemetry.config or not self.telemetry.config.verify:
                self.job['message']='Startup AMS read skipped: verified MQTT required. Tap Read AMS when idle.'
                print('Startup AMS read: skipped; verified MQTT required.',flush=True)
                return None
            self.job['message']='Automatic startup AMS read: waiting for verified printer idle.'
            worker=threading.Thread(target=self.wait_for_startup_read,daemon=True)
            worker.start()
            return worker

    def wait_for_startup_read(self, timeout=STARTUP_READ_TIMEOUT, interval=2):
        deadline=time.monotonic()+timeout
        while not self.startup_cancel.is_set() and time.monotonic()<deadline:
            try:
                self.start({'action':'read','confirmed':True,'idle_mode':'auto'},startup=True)
                print('Startup AMS read: started using verified idle evidence.',flush=True)
                return
            except PrinterUnavailable:
                pass # Wait for fresh, verified idle reports.
            except (OperationBusy,ValueError):
                break
            self.startup_cancel.wait(max(0,min(interval,deadline-time.monotonic())))
        with self.guard:
            if not self.startup_cancel.is_set() and self.job['state']=='idle':
                self.job['message']='Startup AMS read skipped: idle not verified in time. Tap Read AMS when idle.'
                print('Startup AMS read: skipped; idle not verified or catalog unavailable.',flush=True)
            self.startup_cancel.set()

    def start(self, data, *, startup=False):
        if not isinstance(data,dict) or data.get('confirmed') is not True: raise ValueError('Confirm printer idle and reserve Bambu Studio.')
        action=data.get('action')
        if action not in ('read','refresh','assign'): raise ValueError('Invalid operation')
        with self.guard:
            if startup and (self.startup_cancel.is_set() or self.job['state']!='idle'):
                raise OperationBusy('Startup read superseded by another operation')
            if self.job['state']=='running': raise OperationBusy('A WebUI operation is already running')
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
            self.startup_cancel.set()
            self.job={'state':'running','message':'Automatic startup AMS read: waiting for GUI lock...' if startup else 'Waiting for GUI lock...','action':action}
            if action=='refresh' and not status(self.catalog)['last_sync']:
                self.job['initial_setup']=True
            threading.Thread(target=self.run,args=(dict(data),expected),daemon=True).start()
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
    def run(self,data,expected):
        action=data['action']; new_slots=None; catalog_saved=False
        try:
            with operation_lock(self.data):
                if action!='refresh' and not status(self.catalog)['last_sync']:
                    raise ValueError('Initial catalog refresh required')
                self.require_available(data)
                (self.data/'refresh-approval.json').unlink(missing_ok=True)
                client=self.factory()
                self.progress("Checking Bambu Studio windows and Device tab...")
                preflight(client)
                if inspect_activity(client).get('state') in ('running','paused','busy'):
                    raise PrinterUnavailable('Bambu Studio shows active printing; wait until idle.')
                self.require_available(data)
                if action=='read':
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
                    result=assign_slot(client,data['slot'],data['manufacturer'],data['profile'],data['color'],lambda:True,expected=expected,progress=self.progress,before_commit=lambda:self.require_available(data))
                    if result['status'] not in ('no-change','verified-readback'): raise RuntimeError('Assignment not verified')
                    new_slots=[{**x,**{k:result[k] for k in ('profile','color')}} if x['slot']==data['slot'] else x for x in self.slots]
                    message='Verified '+slot_label(data['slot'])+'.' if result['status']=='verified-readback' else 'No change needed.'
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
        except PrinterUnavailable as exc:
            with self.guard: self.job={'state':'error','message':str(exc)+' Read AMS again before editing.','action':action}; self.slots=[]
        except OperationBusy:
            with self.guard: self.job={'state':'error','message':'Another AMS-Touch operation is running. Read again when idle.','action':action}; self.slots=[]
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
                elif self.path in ('/','/app.js','/app.css','/mode.js','/enhanced.css'):
                    name,kind={'/':('index.html','text/html'),'/app.js':('app.js','application/javascript'),'/app.css':('app.css','text/css'),'/mode.js':('mode.js','application/javascript'),'/enhanced.css':('enhanced.css','text/css')}[self.path]
                    self.send(200,(Path(__file__).parent/'static'/name).read_bytes(),kind+'; charset=utf-8')
                else: self.send(404,{'error':'Not found'})
            except Exception: self.send(500,{'error':'Unable to read application data'})
        def do_POST(self):
            if not self.auth(): return
            if self.path!='/api/operation': return self.send(404,{'error':'Not found'})
            if not hmac.compare_digest(self.headers.get('X-AMS-CSRF',''),state.token): return self.send(403,{'error':'Missing or expired request token. Reload page.'})
            if self.headers.get('Content-Type','').split(';')[0]!='application/json': return self.send(415,{'error':'JSON required'})
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=8192: raise ValueError('Invalid request size')
                data=json.loads(self.rfile.read(size)); state.start(data); self.send(202,{'accepted':True})
            except OperationBusy as exc: self.send(409,{'error':str(exc)})
            except (ValueError,TypeError) as exc: self.send(400,{'error':str(exc)})
            except Exception: self.send(500,{'error':'Operation could not start'})
    return Handler

def serve(data_dir):
    refresh_interval() # Validate cadence before accepting requests.
    username=os.environ.get('AMS_WEB_USER','admin'); password=os.environ.get('AMS_WEB_PASSWORD','')
    if not username or ':' in username or len(password)<12: raise ValueError('Set AMS_WEB_USER and AMS_WEB_PASSWORD (12+ characters)')
    state=WebState(data_dir, telemetry=start_from_env())
    server=ThreadingHTTPServer(('0.0.0.0',8080),handler_for(state,username,password))
    print('AMS-Touch LAN test WebUI listening on port 8080; HTTP only, do not expose externally.',flush=True)
    try:
        state.begin_startup_read()
        server.serve_forever()
    finally:
        state.startup_cancel.set()
        state.telemetry.stop()
        server.server_close()
