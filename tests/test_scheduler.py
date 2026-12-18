import json
import os
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import Mock, patch
from ams_touch.operations import operation_lock, OperationBusy
from ams_touch.scheduler import status, approve, tick, watch
from ams_touch.catalog import save_catalog
from ams_touch.web import serve

class SchedulerTests(unittest.TestCase):
    def setUp(self):
        env=patch.dict(os.environ); env.start(); self.addCleanup(env.stop)
        os.environ.pop('AMS_CATALOG_REFRESH_MINUTES',None)
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.data=Path(self.temp.name); self.catalog=self.data/'filaments.json'
        self.now=datetime(2026,12,14,tzinfo=timezone.utc); self.client=Mock()
    def cache(self,age):
        result={'last_sync':(self.now-age).isoformat(),'manufacturers':{'INLAND':['PLA']}}
        save_catalog(self.catalog,result); return result
    def test_lock_contention_and_release(self):
        with operation_lock(self.data):
            with self.assertRaises(OperationBusy):
                with operation_lock(self.data): pass
            self.assertEqual(tick(self.data,self.catalog,self.client,self.now),'busy')
        with operation_lock(self.data): pass
        self.client.assert_not_called()
    def test_due_boundary(self):
        self.cache(timedelta(minutes=29,seconds=59)); s=status(self.catalog,self.now)
        self.assertFalse(s['due'])
        self.assertEqual(s['next_sync'],(self.now+timedelta(seconds=1)).isoformat())
        self.cache(timedelta(minutes=30)); s=status(self.catalog,self.now)
        self.assertTrue(s['due']); self.assertEqual(s['next_sync'],self.now.isoformat())
        self.assertTrue(status(self.catalog,self.now+timedelta(seconds=1))['due'])
    def test_custom_interval(self):
        os.environ['AMS_CATALOG_REFRESH_MINUTES']='360'
        self.cache(timedelta(minutes=359,seconds=59))
        self.assertFalse(status(self.catalog,self.now)['due'])
        self.assertEqual(status(self.catalog,self.now)['next_sync'],(self.now+timedelta(seconds=1)).isoformat())
        self.assertEqual(tick(self.data,self.catalog,self.client,self.now),'not-due')
        self.cache(timedelta(hours=6))
        self.assertTrue(status(self.catalog,self.now)['due'])
        self.assertEqual(tick(self.data,self.catalog,self.client,self.now),'awaiting-idle-confirmation')
        self.client.assert_not_called()
    def test_manual_only_preserves_valid_catalog_and_consumes_stale_approval(self):
        self.cache(timedelta(days=2))
        self.assertEqual(approve(self.data,self.catalog,lambda:True,self.now),'approved')
        os.environ['AMS_CATALOG_REFRESH_MINUTES']='0'
        s=status(self.catalog,self.now)
        self.assertFalse(s['due'])
        self.assertIsNone(s['next_sync'])
        self.assertIsNotNone(s['last_sync'])
        confirm=Mock(return_value=True)
        self.assertEqual(approve(self.data,self.catalog,confirm,self.now),'not-due')
        self.assertEqual(tick(self.data,self.catalog,self.client,self.now),'not-due')
        self.assertFalse((self.data/'refresh-approval.json').exists())
        confirm.assert_not_called(); self.client.assert_not_called()
    def test_manual_only_does_not_skip_first_run(self):
        os.environ['AMS_CATALOG_REFRESH_MINUTES']='0'
        self.assertTrue(status(self.catalog,self.now)['due'])
        self.assertIsNone(status(self.catalog,self.now)['last_sync'])
        self.catalog.write_text('corrupt')
        self.assertTrue(status(self.catalog,self.now)['due'])
        self.assertEqual(tick(self.data,self.catalog,self.client,self.now),'awaiting-idle-confirmation')
        self.client.assert_not_called()
    def test_invalid_interval_rejected_before_gui(self):
        for value in ('', '-1','0.5','abc','525601','9'*100):
            with self.subTest(value=value):
                os.environ['AMS_CATALOG_REFRESH_MINUTES']=value
                with self.assertRaisesRegex(ValueError,'AMS_CATALOG_REFRESH_MINUTES'):
                    status(self.catalog,self.now)
                with self.assertRaisesRegex(ValueError,'AMS_CATALOG_REFRESH_MINUTES'):
                    tick(self.data,self.catalog,self.client,self.now)
                with self.assertRaisesRegex(ValueError,'AMS_CATALOG_REFRESH_MINUTES'):
                    watch(self.data,self.catalog,self.client)
                with patch('ams_touch.web.ThreadingHTTPServer') as server:
                    with self.assertRaisesRegex(ValueError,'AMS_CATALOG_REFRESH_MINUTES'):
                        serve(self.data)
                    server.assert_not_called()
        self.client.assert_not_called()
    def test_due_cached_catalog_never_starts_unapproved_scan(self):
        old=self.cache(timedelta(minutes=30))
        for age in (0,30,60):
            self.assertEqual(tick(self.data,self.catalog,self.client,self.now+timedelta(minutes=age)),'awaiting-idle-confirmation')
        self.client.assert_not_called(); self.assertEqual(json.loads(self.catalog.read_text()),old)
    def test_current_catalog_does_not_prompt_or_scan(self):
        self.cache(timedelta(minutes=1)); confirm=Mock(return_value=True)
        self.assertEqual(approve(self.data,self.catalog,confirm,self.now),'not-due')
        self.assertEqual(tick(self.data,self.catalog,self.client,self.now),'not-due')
        confirm.assert_not_called(); self.client.assert_not_called()
    def test_due_busy_then_unapproved(self):
        self.cache(timedelta(minutes=30))
        with operation_lock(self.data):
            self.assertEqual(tick(self.data,self.catalog,self.client,self.now),'busy')
        self.assertEqual(tick(self.data,self.catalog,self.client,self.now),'awaiting-idle-confirmation')
        self.client.assert_not_called()
    def test_no_approval_no_gui(self):
        self.assertEqual(tick(self.data,self.catalog,self.client,self.now),'awaiting-idle-confirmation')
        self.client.assert_not_called()
    def test_expired_approval(self):
        approve(self.data,self.catalog,lambda:True,self.now)
        self.assertEqual(tick(self.data,self.catalog,self.client,self.now+timedelta(seconds=61)),'approval-expired')
        self.client.assert_not_called()
    @patch('ams_touch.scheduler.scan')
    def test_approved_refresh_once(self,scan):
        scan.return_value={'last_sync':self.now.isoformat(),'manufacturers':{'INLAND':['PLA']}}
        self.assertEqual(approve(self.data,self.catalog,lambda:True,self.now),'approved')
        self.assertEqual(tick(self.data,self.catalog,self.client,self.now),'refreshed')
        self.assertEqual(tick(self.data,self.catalog,self.client,self.now),'not-due')
        scan.assert_called_once()
        self.assertEqual(status(self.catalog,self.now)['next_sync'],(self.now+timedelta(minutes=30)).isoformat())
    @patch('ams_touch.scheduler.scan',side_effect=RuntimeError('failure'))
    def test_failure_preserves_cache_and_consumes_approval(self,scan):
        old=self.cache(timedelta(days=2)); approve(self.data,self.catalog,lambda:True,self.now)
        with self.assertRaises(RuntimeError): tick(self.data,self.catalog,self.client,self.now)
        self.assertEqual(json.loads(self.catalog.read_text()),old)
        self.assertEqual(tick(self.data,self.catalog,self.client,self.now),'awaiting-idle-confirmation')
        scan.assert_called_once()
    def test_cancelled_approval(self):
        self.assertEqual(approve(self.data,self.catalog,lambda:False,self.now),'cancelled')
        self.assertFalse((self.data/'refresh-approval.json').exists())
