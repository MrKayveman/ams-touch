import json
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import Mock, patch
from ams_touch.operations import operation_lock, OperationBusy
from ams_touch.scheduler import status, approve, tick
from ams_touch.catalog import save_catalog

class SchedulerTests(unittest.TestCase):
    def setUp(self):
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
        self.cache(timedelta(hours=23)); self.assertFalse(status(self.catalog,self.now)['due'])
        self.cache(timedelta(hours=24)); self.assertTrue(status(self.catalog,self.now)['due'])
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
