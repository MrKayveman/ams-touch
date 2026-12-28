import base64
import json
import http.client
import os
import ssl
import urllib.request
import urllib.error
from .diagnostics import SetupError
from pathlib import Path
from urllib.parse import urlsplit

class Pelorus:
    def __init__(self, env=None):
        env = os.environ if env is None else env
        self.base = env.get('PELORUS_URL', '').rstrip('/')
        url = urlsplit(self.base)
        if url.scheme != 'https' or not url.hostname or url.username or url.password or url.query or url.fragment:
            raise SetupError('pelorus_configuration')
        username = env.get('PELORUS_USERNAME', '')
        secret = env.get('PELORUS_PASSWORD_FILE')
        try:
            password = Path(secret).read_text().rstrip('\r\n') if secret else env.get('PELORUS_PASSWORD', '')
        except (OSError, UnicodeError):
            raise SetupError('pelorus_configuration') from None
        if not username or not password:
            raise SetupError('pelorus_configuration')
        self.auth = base64.b64encode(f'{username}:{password}'.encode()).decode()
        verify = env.get('PELORUS_TLS_VERIFY', 'true').lower()
        if verify not in ('true', 'false'):
            raise SetupError('pelorus_configuration')
        try:
            self.context = (ssl.create_default_context(cafile=env.get('PELORUS_CA_FILE') or None)
                            if verify == 'true' else ssl._create_unverified_context())
        except (ssl.SSLError, OSError):
            raise SetupError('pelorus_tls') from None
        self.keepalive = env.get('AMS_KEEPALIVE', 'false').lower() == 'true'
        self.url = url
        self.connection = None
    def close(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None
    def _persistent_api(self, path, payload):
        # Never replay a request on transport failure: /tool may have clicked.
        if self.connection is None:
            self.connection = http.client.HTTPSConnection(self.url.hostname, self.url.port or 443,
                                                          context=self.context, timeout=30)
        connection = self.connection
        try:
            connection.request('GET' if payload is None else 'POST', self.url.path.rstrip('/') + path,
                               body=None if payload is None else json.dumps(payload).encode(),
                               headers={'Authorization':'Basic '+self.auth,'Content-Type':'application/json'})
            response = connection.getresponse()
            body = response.read()
            if response.will_close:
                self.close()
            if not 200 <= response.status < 300:
                raise SetupError('pelorus_authentication' if response.status in (401,403) else 'pelorus_connection')
            return json.loads(body)
        except Exception:
            self.close()
            raise
    def api(self, path, payload=None):
        try:
            if self.keepalive:
                result = self._persistent_api(path, payload)
            else:
                result = self._one_shot_api(path, payload)
        except urllib.error.HTTPError as exc:
            raise SetupError('pelorus_authentication' if exc.code in (401,403) else 'pelorus_connection') from None
        except (urllib.error.URLError, OSError, http.client.HTTPException) as exc:
            cause = getattr(exc, 'reason', exc)
            # A generic TLS handshake error (e.g. EOF while Studio's proxy
            # starts) is NOT a certificate verification failure. Keep the
            # configured TLS context unchanged; never replay a request here.
            if isinstance(cause, ssl.SSLCertVerificationError):
                code='pelorus_tls'
            elif isinstance(cause, ssl.SSLError):
                code='pelorus_tls_handshake'
            else:
                code='pelorus_connection'
            raise SetupError(code) from None
        except (json.JSONDecodeError, UnicodeError):
            raise SetupError('pelorus_response') from None
        if not isinstance(result, dict):
            raise SetupError('pelorus_response')
        if result.get('failed'):
            raise RuntimeError(result.get('text', 'Pelorus operation failed'))
        return result
    def _one_shot_api(self, path, payload=None):
        request = urllib.request.Request(self.base + path,
            data=None if payload is None else json.dumps(payload).encode(),
            headers={'Authorization':'Basic ' + self.auth, 'Content-Type':'application/json'})
        with urllib.request.urlopen(request, context=self.context, timeout=30) as response:
            result = json.load(response)
        return result
    def tool(self, name, **args):
        return self.api('/tool', {'name':name, 'arguments':args})
    def desktop(self): return self.api('/desktop')
    def tree(self, wid): return self.api(f'/window/{wid}/tree')
    def look(self, wid): return self.tool('look', window=wid)['text']
