import base64
import json
import os
import stat
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock, patch
from ams_touch.settings import Settings
from ams_touch.web import WebState, handler_for
from ams_touch.operations import OperationBusy

FORM=dict(studio_url='https://studio:3001/api/pelorus',studio_user='test',studio_password='studio-secret',
          studio_verify=False,temperature_unit='F',auto_read=True,mqtt_enabled=False,printer_host='',
          printer_serial='',printer_code='',verified_leaf=False)
MQTT=dict(mqtt_enabled=True,printer_host='192.168.1.77',printer_serial='TESTSERIAL01',
          printer_code='private-code',verified_leaf=True)

class WebSettings(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.data=Path(self.tmp.name); self.store=Settings(self.data,{})
        p=patch('ams_touch.settings.Pelorus'); self.studio=p.start(); self.addCleanup(p.stop)
    def test_fresh_save_and_private_credentials(self):
        self.assertFalse(self.store.configured())
        self.assertFalse(self.store.public()['studio_password_set'])
        self.store.save(dict(FORM))
        self.studio.return_value.desktop.assert_called_once_with()
        self.studio.return_value.close.assert_called_once_with()
        self.assertEqual(stat.S_IMODE(self.store.path.stat().st_mode),0o600)
        saved=Settings(self.data,{})
        self.assertTrue(saved.configured())
        self.assertEqual(saved.effective()['PELORUS_PASSWORD'],'studio-secret')
        self.assertNotIn('studio-secret',json.dumps(saved.public()))
        self.assertNotIn('studio_password',saved.public())
        self.assertEqual(saved.effective()['AMS_MQTT_ENABLED'],'false')
        self.assertEqual(saved.catalog_suffix(),self.store.catalog_suffix())
    def test_env_compatibility_and_blank_secret_preserved(self):
        env={'PELORUS_URL':FORM['studio_url'],'PELORUS_USERNAME':'old','PELORUS_PASSWORD':'existing-secret'}
        store=Settings(self.data,env)
        self.assertTrue(store.configured())
        store.save(dict(FORM,studio_user='old',studio_password=''))
        self.assertEqual(Settings(self.data,env).effective()['PELORUS_PASSWORD'],'existing-secret')
        self.assertNotIn('existing-secret',json.dumps(store.public()))
    def test_prepare_leaf_and_verify_before_store(self):
        form=dict(FORM,**MQTT)
        with self.assertRaises(ValueError): self.store.save(form)
        self.assertFalse(self.store.path.exists())
        self.store.leaf.write_text('test leaf')
        with patch.object(self.store,'verify_leaf') as verify:
            self.store.save(form)
        cfg=verify.call_args.args[0]
        self.assertEqual(cfg.host,form['printer_host'])
        self.assertEqual(cfg.serial,form['printer_serial'])
        self.assertTrue(cfg.verify)
        self.assertFalse(cfg.check_hostname)
        self.assertEqual(cfg.legacy_cert,'auto')
        self.assertEqual(cfg.ca_file,str(self.store.leaf))
        self.assertNotIn('private-code',json.dumps(self.store.public()))
        self.assertNotIn('printer_code',self.store.public())
    def test_changed_destination_requires_new_secret(self):
        self.store.save(dict(FORM))
        with self.assertRaisesRegex(ValueError,'Re-enter'):
            self.store.save(dict(FORM,studio_url='https://another:3001/api/pelorus',studio_password=''))
        self.assertEqual(self.store.effective()['PELORUS_URL'],FORM['studio_url'])
    def test_automatic_enrollment_without_host_helper(self):
        pin=self.data/'mqtt-printer-verified.pem'
        pin.write_text('test pin')
        with patch('ams_touch.settings.enroll_printer',return_value=str(pin)) as enroll:
            with patch.object(self.store,'verify_leaf') as verify:
                self.store.save(dict(FORM,**{**MQTT,'verified_leaf':False}))
        enroll.assert_called_once_with(MQTT['printer_host'],MQTT['printer_serial'],self.data)
        cfg=verify.call_args.args[0]
        self.assertTrue(cfg.verify)
        self.assertEqual(cfg.legacy_cert,'auto')
        self.assertEqual(cfg.ca_file,str(pin))
        self.assertEqual(self.store.effective()['AMS_MQTT_CA_FILE'],str(pin))
        self.assertNotIn(MQTT['printer_code'],json.dumps(self.store.public()))
    def test_automatic_enrollment_failure_does_not_save_credentials(self):
        with patch('ams_touch.settings.enroll_printer',side_effect=ValueError('not trusted')):
            with self.assertRaises(ValueError):
                self.store.save(dict(FORM,**{**MQTT,'verified_leaf':False}))
        self.assertFalse(self.store.path.exists())
    def test_failed_leaf_never_saves(self):
        self.store.leaf.write_text('wrong leaf')
        with patch.object(self.store,'verify_leaf',side_effect=ValueError('verify failed')):
            with self.assertRaises(ValueError): self.store.save(dict(FORM,**MQTT))
        self.assertFalse(self.store.path.exists())
    def test_new_identity_cannot_reuse_old_certificate_without_confirmation(self):
        self.store.leaf.write_text('leaf')
        with patch.object(self.store,'verify_leaf'):
            self.store.save(dict(FORM,**MQTT))
        old=self.store.catalog_suffix()
        with patch('ams_touch.settings.enroll_printer',side_effect=ValueError('certificate not trusted')):
            with self.assertRaises(ValueError):
                self.store.save(dict(FORM,**{**MQTT,'printer_host':'192.168.1.88','verified_leaf':False}))
        self.assertEqual(self.store.catalog_suffix(),old)
        with patch.object(self.store,'verify_leaf'):
            self.store.save(dict(FORM,**{**MQTT,'printer_host':'192.168.1.88'}))
        self.assertNotEqual(self.store.catalog_suffix(),old)
    def test_reject_unsafe_or_incomplete_and_unexpected_fields(self):
        for form in (dict(FORM,studio_url='https://user:secret@host/api/pelorus'),
                     dict(FORM,studio_url='http://studio:3001/api/pelorus'),
                     dict(FORM,studio_password=''),
                     dict(FORM,studio_verify='false'),
                     dict(FORM,extra='surprise')):
            with self.assertRaises(ValueError): self.store.save(form)
        self.assertFalse(self.store.path.exists())
    def test_insecure_file_does_not_fall_back_to_environment(self):
        self.store.path.write_text('{}')
        self.store.path.chmod(0o644)
        store=Settings(self.data,{'PELORUS_URL':FORM['studio_url'],'PELORUS_USERNAME':'a','PELORUS_PASSWORD':'b'})
        self.assertTrue(store.invalid)
        self.assertFalse(store.configured())
    def test_active_operation_blocks_settings_save(self):
        state=WebState(self.data,settings=self.store)
        state.job={'state':'running'}
        with self.assertRaises(OperationBusy): state.save_settings(FORM)
        self.assertFalse(self.store.path.exists())
    def test_saved_settings_block_operations_until_reload(self):
        state=WebState(self.data,settings=self.store)
        state.save_settings(FORM)
        self.assertTrue(state.settings_pending)
        self.assertTrue(state.startup_cancel.is_set())
        with self.assertRaises(OperationBusy):
            state.start({'action':'refresh','confirmed':True})
    def test_http_settings_authenticated_and_csrf_guarded(self):
        state=WebState(self.data,settings=self.store)
        server=ThreadingHTTPServer(('127.0.0.1',0),handler_for(state,'admin','test-password-123'))
        worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url=f'http://127.0.0.1:{server.server_port}'
        auth={'Authorization':'Basic '+base64.b64encode(b'admin:test-password-123').decode()}
        with self.assertRaises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(url+'/api/settings',timeout=3)
        self.assertEqual(err.exception.code,401)
        with urllib.request.urlopen(urllib.request.Request(url+'/api/settings',headers=auth),timeout=3) as r:
            reply=json.load(r)
        self.assertNotIn('studio_password',reply)
        req=urllib.request.Request(url+'/api/settings',data=json.dumps(FORM).encode(),headers={**auth,'Content-Type':'application/json'})
        with self.assertRaises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(req,timeout=3)
        self.assertEqual(err.exception.code,403)
        req.add_header('X-AMS-CSRF',reply['csrf'])
        with urllib.request.urlopen(req,timeout=3) as r:
            self.assertEqual(json.load(r),{'saved':True})
        self.assertTrue(state.settings_pending)
        self.assertTrue(self.store.path.exists())
        worker.join(3)
        self.assertFalse(worker.is_alive())
