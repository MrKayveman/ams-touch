import base64
import json
import http.client
import os
import ssl
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

class Pelorus:
    def __init__(self):
        self.base = os.environ['PELORUS_URL'].rstrip('/')
        url = urlsplit(self.base)
        if url.scheme != 'https' or not url.hostname or url.username or url.password or url.query or url.fragment:
            raise ValueError('PELORUS_URL must be an HTTPS API URL without credentials')
        username = os.environ['PELORUS_USERNAME']
        secret = os.environ.get('PELORUS_PASSWORD_FILE')
        password = Path(secret).read_text().rstrip('\r\n') if secret else os.environ['PELORUS_PASSWORD']
        if not username or not password:
            raise ValueError('Pelorus credentials must not be empty')
        self.auth = base64.b64encode(f'{username}:{password}'.encode()).decode()
        verify = os.environ.get('PELORUS_TLS_VERIFY', 'true').lower()
        if verify not in ('true', 'false'):
            raise ValueError('PELORUS_TLS_VERIFY must be true or false')
        self.context = (ssl.create_default_context(cafile=os.environ.get('PELORUS_CA_FILE'))
                        if verify == 'true' else ssl._create_unverified_context())
        self.keepalive = os.environ.get('AMS_KEEPALIVE', 'false').lower() == 'true'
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
                raise RuntimeError(f'Pelorus HTTP status {response.status}')
            return json.loads(body)
        except Exception:
            self.close()
            raise
    def api(self, path, payload=None):
        if self.keepalive:
            result = self._persistent_api(path, payload)
        else:
            result = self._one_shot_api(path, payload)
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
