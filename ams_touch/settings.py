"""Authenticated WebUI setup, with private persistent settings and legacy env fallback."""
import hashlib
import json
import os
import re
import stat
import socket
import ssl
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from .diagnostics import SetupError, regular_file
from .pelorus import Pelorus
from .telemetry import Config, tls_context

# Deliberately exclude the WebUI credentials, advanced paths, and runtime controls.
MANAGED = frozenset((
    'PELORUS_URL','PELORUS_USERNAME','PELORUS_PASSWORD','PELORUS_PASSWORD_FILE','PELORUS_TLS_VERIFY',
    'AMS_TEMPERATURE_UNIT','AMS_AUTO_READ_ON_START','AMS_MQTT_ENABLED','AMS_MQTT_HOST','AMS_MQTT_SERIAL',
    'AMS_MQTT_ACCESS_CODE','AMS_MQTT_ACCESS_CODE_FILE','AMS_MQTT_CA_FILE','AMS_MQTT_TLS_VERIFY',
    'AMS_MQTT_TLS_CHECK_HOSTNAME','AMS_MQTT_TLS_LEGACY_CERT',
))
INPUTS = frozenset(('studio_url','studio_user','studio_password','studio_verify','temperature_unit',
                    'auto_read','mqtt_enabled','printer_host','printer_serial','printer_code','verified_leaf'))

def valid_url(value):
    if not isinstance(value,str) or not value or len(value)>512 or any(c.isspace() for c in value):
        return False
    try:
        u=urlsplit(value)
        return bool(u.scheme=='https' and u.hostname and u.path.rstrip('/')=='/api/pelorus'
                    and not (u.username or u.password or u.query or u.fragment) and 0<(u.port or 443)<65536)
    except ValueError:
        return False

def boolean(value):
    if type(value) is not bool: raise ValueError('Invalid checkbox value.')
    return 'true' if value else 'false'

def field(payload,key,limit):
    value=payload.get(key)
    if not isinstance(value,str) or len(value)>limit or any(ord(c)<32 or ord(c)==127 for c in value):
        raise ValueError('Invalid setup field.')
    return value

class Settings:
    def __init__(self, data, env=None):
        self.data=Path(data)
        self.path=self.data/'settings.json'
        self.leaf=self.data/'printer-leaf.pem'
        self.base=dict(os.environ if env is None else env)
        self.saved={}
        self.invalid=False
        try:
            fd=os.open(self.path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
            with os.fdopen(fd,'r',encoding='utf-8') as f:
                info=os.fstat(f.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_size>16384:
                    raise ValueError('Invalid private settings file.')
                obj=json.load(f)
                if (not isinstance(obj,dict) or set(obj)-MANAGED or
                        any(not isinstance(v,str) or len(v)>4096 for v in obj.values())):
                    raise ValueError('Invalid setup document.')
                self.saved=obj
        except FileNotFoundError:
            pass
        except (OSError,ValueError,UnicodeError):
            # Do not silently fall back to old credentials or a different printer.
            self.invalid=True

    def effective(self):
        result=dict(self.base)
        if self.invalid:
            for key in MANAGED: result.pop(key,None)
        else:
            result.update(self.saved)
        return result

    def configured(self):
        e=self.effective()
        return valid_url(e.get('PELORUS_URL')) and bool(e.get('PELORUS_USERNAME') and
               (e.get('PELORUS_PASSWORD') or e.get('PELORUS_PASSWORD_FILE')))

    def catalog_suffix(self):
        # A UI-managed connection gets its own catalog/snapshot. Changing printers
        # or Studio never reuses another connection's saved read or profile catalog.
        if not self.saved: return ''
        e=self.effective()
        key=[e.get('PELORUS_URL',''),e.get('AMS_MQTT_HOST',''),e.get('AMS_MQTT_SERIAL','')]
        return '-'+hashlib.sha256(json.dumps(key).encode()).hexdigest()[:16]

    def verify_leaf(self, cfg):
        """Require the exact independently provided leaf AND serial on the live peer."""
        try:
            pem=Path(cfg.ca_file).read_text(encoding='ascii')
            if pem.count('-----BEGIN CERTIFICATE-----')!=1 or pem.count('-----END CERTIFICATE-----')!=1:
                raise ValueError
            expected=ssl.PEM_cert_to_DER_cert(pem.strip())
            context,pending=tls_context(cfg)
            if pending: raise ValueError
            context.check_hostname=True
            with socket.create_connection((cfg.host,8883),timeout=4) as sock:
                with context.wrap_socket(sock,server_hostname=cfg.serial) as peer:
                    if peer.getpeercert(binary_form=True)!=expected: raise ValueError
        except (OSError,ValueError,UnicodeError,SetupError):
            raise ValueError('Could not verify the exact printer certificate and serial. Check printer connectivity and rerun the verified certificate helper.') from None

    def public(self):
        e=self.effective()
        try:
            regular_file(self.leaf,'mqtt_certificate_missing','mqtt_certificate_unreadable')
            leaf_ready=True
        except SetupError:
            leaf_ready=False
        return {
            'configured':self.configured(),'invalid_settings':self.invalid,
            'studio_url':e.get('PELORUS_URL','') if valid_url(e.get('PELORUS_URL')) else '',
            'studio_user':e.get('PELORUS_USERNAME',''),
            'studio_password_set':bool(e.get('PELORUS_PASSWORD') or e.get('PELORUS_PASSWORD_FILE')),
            'studio_verify':e.get('PELORUS_TLS_VERIFY','true').lower()=='true',
            'temperature_unit': 'F' if e.get('AMS_TEMPERATURE_UNIT','C').upper()=='F' else 'C',
            'auto_read':e.get('AMS_AUTO_READ_ON_START','true').lower()=='true',
            'mqtt_enabled':e.get('AMS_MQTT_ENABLED','false').lower()=='true',
            'printer_host':e.get('AMS_MQTT_HOST',''),
            'printer_serial':e.get('AMS_MQTT_SERIAL',''),
            'printer_code_set':bool(e.get('AMS_MQTT_ACCESS_CODE') or e.get('AMS_MQTT_ACCESS_CODE_FILE')),
            'leaf_ready':leaf_ready,
            'existing_mqtt_trust':bool(e.get('AMS_MQTT_CA_FILE') and e.get('AMS_MQTT_TLS_VERIFY','true')=='true'),
        }

    def save(self, payload):
        """Validate a full settings form; empty passwords retain existing credentials."""
        if not isinstance(payload,dict) or set(payload)!=INPUTS:
            raise ValueError('Invalid setup form.')
        # Start with previous managed settings, keeping externally configured secret files
        # in the environment unless the operator explicitly enters a replacement.
        old=self.effective()
        new=dict(self.saved)
        if self.invalid:
            new.update(PELORUS_PASSWORD_FILE='',AMS_MQTT_HOST='',AMS_MQTT_SERIAL='',AMS_MQTT_ACCESS_CODE='',
                       AMS_MQTT_ACCESS_CODE_FILE='',AMS_MQTT_CA_FILE='')
        url=field(payload,'studio_url',512).strip()
        if not valid_url(url):
            raise ValueError('Enter the HTTPS Bambu Studio address ending in /api/pelorus.')
        username=field(payload,'studio_user',256).strip()
        password=field(payload,'studio_password',1024)
        if not username or ':' in username:
            raise ValueError('Enter the Bambu Studio container WebUI username.')
        new.update(PELORUS_URL=url.rstrip('/'),PELORUS_USERNAME=username,PELORUS_TLS_VERIFY=boolean(payload['studio_verify']))
        if not password and (url.rstrip('/')!=old.get('PELORUS_URL','').rstrip('/') or username!=old.get('PELORUS_USERNAME')):
            raise ValueError('Re-enter the Studio password when changing its address or username.')
        if password:
            new.update(PELORUS_PASSWORD=password,PELORUS_PASSWORD_FILE='')
        elif old.get('PELORUS_PASSWORD_FILE'):
            new.update(PELORUS_PASSWORD='',PELORUS_PASSWORD_FILE=old['PELORUS_PASSWORD_FILE'])
        elif old.get('PELORUS_PASSWORD'):
            new.update(PELORUS_PASSWORD=old['PELORUS_PASSWORD'],PELORUS_PASSWORD_FILE='')
        else:
            raise ValueError('Enter the Bambu Studio container WebUI password.')
        if payload['temperature_unit'] not in ('C','F'):
            raise ValueError('Choose Celsius or Fahrenheit.')
        new.update(AMS_TEMPERATURE_UNIT=payload['temperature_unit'],AMS_AUTO_READ_ON_START=boolean(payload['auto_read']),
                   AMS_MQTT_ENABLED=boolean(payload['mqtt_enabled']))
        verified=boolean(payload['verified_leaf'])=='true'
        host=field(payload,'printer_host',64).strip()
        serial=field(payload,'printer_serial',40).strip()
        code=field(payload,'printer_code',128)
        if payload['mqtt_enabled']:
            new.update(AMS_MQTT_HOST=host,AMS_MQTT_SERIAL=serial)
            if not code and (host!=old.get('AMS_MQTT_HOST') or serial!=old.get('AMS_MQTT_SERIAL')):
                raise ValueError('Re-enter the access code when changing the printer address or serial.')
            if code:
                new.update(AMS_MQTT_ACCESS_CODE=code,AMS_MQTT_ACCESS_CODE_FILE='')
            elif old.get('AMS_MQTT_ACCESS_CODE_FILE'):
                new.update(AMS_MQTT_ACCESS_CODE='',AMS_MQTT_ACCESS_CODE_FILE=old['AMS_MQTT_ACCESS_CODE_FILE'])
            elif old.get('AMS_MQTT_ACCESS_CODE'):
                new.update(AMS_MQTT_ACCESS_CODE=old['AMS_MQTT_ACCESS_CODE'],AMS_MQTT_ACCESS_CODE_FILE='')
            else:
                raise ValueError('Enter the printer LAN access code.')
            if verified:
                # The documented host helper authenticates the serial against the installed
                # Studio CA and pins that exact leaf. No new Docker mount or unverified fetch.
                regular_file(self.leaf,'mqtt_certificate_missing','mqtt_certificate_unreadable')
                new.update(AMS_MQTT_CA_FILE=str(self.leaf),AMS_MQTT_TLS_VERIFY='true',
                           AMS_MQTT_TLS_CHECK_HOSTNAME='false',AMS_MQTT_TLS_LEGACY_CERT='auto')
            elif (host==old.get('AMS_MQTT_HOST') and serial==old.get('AMS_MQTT_SERIAL') and
                  old.get('AMS_MQTT_CA_FILE') and old.get('AMS_MQTT_TLS_VERIFY','true')=='true'):
                # Existing independently configured trust is preserved only for the same identity.
                regular_file(old['AMS_MQTT_CA_FILE'],'mqtt_certificate_missing','mqtt_certificate_unreadable')
                for key in ('AMS_MQTT_CA_FILE','AMS_MQTT_TLS_VERIFY','AMS_MQTT_TLS_CHECK_HOSTNAME','AMS_MQTT_TLS_LEGACY_CERT'):
                    if key in old: new[key]=old[key]
            else:
                raise ValueError('Prepare the verified printer certificate using the instructions, then confirm it was verified.')
        # Do not let invalid-file recovery accidentally reintroduce previously supplied secrets.
        effective={**old,**new}
        client=Pelorus(env=effective)
        try:
            client.desktop() # GET only: test Studio credentials/HTTPS, never navigate or click.
        finally:
            client.close()
        try:
            cfg=Config.from_env(effective)
        except SetupError:
            raise
        except (ValueError,TypeError):
            raise ValueError('Check the printer private IPv4 address, serial and LAN access code.') from None
        if cfg and verified: self.verify_leaf(cfg)
        # Persist atomically, with private permissions; no password or access code is returned.
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=self.data,prefix='.settings-',delete=False) as f:
            tmp=Path(f.name)
            try:
                os.fchmod(f.fileno(),0o600)
                json.dump(new,f)
                f.flush()
                os.fsync(f.fileno())
                os.replace(tmp,self.path)
            finally:
                tmp.unlink(missing_ok=True)
        self.saved=new
        self.invalid=False
