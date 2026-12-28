import io
import os
import ssl
import tempfile
import urllib.error
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from ams_touch.diagnostics import SetupError, data_problem
from ams_touch.telemetry import Config, Telemetry, start_from_env, tls_context
from ams_touch.pelorus import Pelorus

ENV = {'AMS_MQTT_ENABLED':'true','AMS_MQTT_HOST':'192.168.1.20',
       'AMS_MQTT_SERIAL':'TESTSERIAL01','AMS_MQTT_ACCESS_CODE':'private-code'}
PEM = '-----BEGIN CERTIFICATE-----\nYQ==\n-----END CERTIFICATE-----\n'

def cert_error(message):
    exc=ssl.SSLCertVerificationError(1, 'untrusted remote text')
    exc.verify_message=message
    return exc

class InstallDiagnostics(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.leaf=self.root/'leaf.pem'
    def test_missing_certificate_and_directory_are_distinct_from_secret(self):
        for name,path,code in [('AMS_MQTT_CA_FILE',self.leaf,'certificate missing'),
                               ('AMS_MQTT_CA_FILE',self.root,'certificate unreadable'),
                               ('AMS_MQTT_ACCESS_CODE_FILE',self.leaf,'access-code file missing')]:
            env={**ENV,name:str(path)}
            if name.endswith('ACCESS_CODE_FILE'): env.pop('AMS_MQTT_ACCESS_CODE')
            output=io.StringIO()
            with patch.dict(os.environ,env,clear=True),redirect_stdout(output):
                t=start_from_env()
            self.assertEqual(t.snapshot()['status'],'configuration_error')
            self.assertIn(code,t.snapshot()['diagnostic'])
            self.assertIn(code,output.getvalue())
            self.assertNotIn('private-code',output.getvalue()+str(t.snapshot()))
            self.assertNotIn(str(path),output.getvalue()+str(t.snapshot()))
        self.assertIn('/certs/printer-ca.pem', str(start_message('mqtt_certificate_missing')))
    def test_data_probe_missing_or_non_directory(self):
        self.assertIsNone(data_problem(self.root))
        self.assertEqual(list(self.root.iterdir()),[])
        self.assertEqual(data_problem(self.root/'missing'),'data_unwritable')
        self.leaf.write_text(PEM)
        self.assertEqual(data_problem(self.leaf),'data_unwritable')
        with patch('tempfile.NamedTemporaryFile',side_effect=PermissionError('private path')):
            self.assertEqual(data_problem(self.root),'data_unwritable')
    def test_auto_legacy_strict_then_exact_verified_leaf(self):
        self.leaf.write_text(PEM)
        cfg=Config.from_env({**ENV,'AMS_MQTT_CA_FILE':str(self.leaf),'AMS_MQTT_TLS_CHECK_HOSTNAME':'false'})
        self.assertEqual(cfg.legacy_cert,'auto')
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        flags=[]
        def probe(context,host):
            flags.append(context.verify_flags)
            self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
            if len(flags)==1: raise cert_error('CA cert does not include key usage extension')
            return b'a'
        with patch('ssl.create_default_context',return_value=ctx),patch('ams_touch.telemetry._probe_peer',side_effect=probe):
            result,pending=tls_context(cfg)
        self.assertIs(result,ctx);self.assertFalse(pending)
        self.assertTrue(flags[0]&ssl.VERIFY_X509_STRICT)
        self.assertFalse(flags[1]&ssl.VERIFY_X509_STRICT)
    def test_wrong_leaf_and_other_validation_errors_never_relax(self):
        self.leaf.write_text(PEM)
        cfg=Config.from_env({**ENV,'AMS_MQTT_CA_FILE':str(self.leaf)})
        for responses in ([cert_error('certificate has expired')],
                          [cert_error('CA cert does not include key usage extension'),b'wrong peer']):
            ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            with patch('ssl.create_default_context',return_value=ctx),patch('ams_touch.telemetry._probe_peer',side_effect=responses):
                with self.assertRaises(SetupError) as error: tls_context(cfg)
            self.assertEqual(error.exception.code,'mqtt_certificate_invalid')
            self.assertTrue(ctx.verify_flags&ssl.VERIFY_X509_STRICT)
            self.assertEqual(ctx.verify_mode,ssl.CERT_REQUIRED)
    def test_strict_forced_and_offline_auto(self):
        self.leaf.write_text(PEM)
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        env={**ENV,'AMS_MQTT_CA_FILE':str(self.leaf)}
        with patch('ssl.create_default_context',return_value=ctx),patch('ams_touch.telemetry._probe_peer',side_effect=cert_error('CA cert does not include key usage extension')):
            with self.assertRaises(SetupError) as error: tls_context(Config.from_env({**env,'AMS_MQTT_TLS_LEGACY_CERT':'false'}))
        self.assertEqual(error.exception.code,'mqtt_legacy_required')
        with patch('ssl.create_default_context',return_value=ctx),patch('ams_touch.telemetry._probe_peer',side_effect=TimeoutError):
            result,pending=tls_context(Config.from_env(env))
        self.assertTrue(pending);self.assertTrue(result.verify_flags&ssl.VERIFY_X509_STRICT)
        t=Telemetry(Config.from_env(env));t._tls_context=ctx;t._legacy_probe_pending=True;t._last_legacy_probe=-100
        with patch('ams_touch.telemetry._auto_legacy_probe',return_value=True) as probe:
            t._on_connect_fail(None,None);probe.assert_called_once();self.assertFalse(t._legacy_probe_pending)
    def test_pelorus_tls_auth_and_connection_are_specific(self):
        env={'PELORUS_URL':'https://192.168.1.5:3001/api/pelorus','PELORUS_USERNAME':'test','PELORUS_PASSWORD':'private-password','PELORUS_TLS_VERIFY':'true','PELORUS_CA_FILE':''}
        with patch.dict(os.environ,env,clear=True):
            p=Pelorus()
        for failure,code in ((urllib.error.HTTPError('https://private',401,'private',{},None),'pelorus_authentication'),
                             (urllib.error.URLError(ssl.SSLCertVerificationError('private')),'pelorus_tls'),
                             (ssl.SSLCertVerificationError('private'),'pelorus_tls'),
                             (urllib.error.URLError(ssl.SSLEOFError('private')),'pelorus_tls_handshake'),
                             (ssl.SSLError('private'),'pelorus_tls_handshake'),
                             (urllib.error.URLError(TimeoutError('private')),'pelorus_connection')):
            with patch.object(p,'_one_shot_api',side_effect=failure):
                with self.assertRaises(SetupError) as error: p.desktop()
            self.assertEqual(error.exception.code,code)
            self.assertNotIn('private-password',str(error.exception))
            self.assertNotIn('https://private',str(error.exception))
            self.assertNotIn('private',str(error.exception))
            self.assertEqual(p.context.verify_mode,ssl.CERT_REQUIRED)

    def test_pelorus_unverified_context_can_still_have_handshake_error(self):
        p=Pelorus({'PELORUS_URL':'https://example.test:3001/api/pelorus','PELORUS_USERNAME':'test','PELORUS_PASSWORD':'example','PELORUS_TLS_VERIFY':'false'})
        with patch.object(p,'_one_shot_api',side_effect=urllib.error.URLError(ssl.SSLEOFError('private'))) as api:
            with self.assertRaises(SetupError) as error: p.desktop()
        api.assert_called_once()
        self.assertEqual(error.exception.code,'pelorus_tls_handshake')
        self.assertEqual(p.context.verify_mode,ssl.CERT_NONE)
        self.assertNotIn('certificate verification failed',str(error.exception))

def start_message(code):
    from ams_touch.diagnostics import MESSAGES
    return MESSAGES[code]

if __name__=='__main__': unittest.main()
