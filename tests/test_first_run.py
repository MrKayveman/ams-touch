import tempfile, unittest
from pathlib import Path
from unittest.mock import Mock, patch
from datetime import datetime, timezone
from ams_touch.web import WebState
from ams_touch.catalog import save_catalog
from ams_touch.scheduler import status
from ams_touch.operations import operation_lock, OperationBusy
import threading
import test_web

class FirstRun(unittest.TestCase):
    def setUp(self):
        guard=patch('ams_touch.web.preflight'); self.guard_mock=guard.start(); self.addCleanup(guard.stop)
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.factory=Mock(); self.state=WebState(self.tmp.name,self.factory)
        self.data={'last_sync':datetime.now(timezone.utc).isoformat(),'manufacturers':{'INLAND':['PLA White']}}
    def wait(self):
        return test_web.Web.wait(self)
    def test_missing_catalog_blocks_read_and_assign(self):
        for action in ('read','assign'):
            with self.assertRaisesRegex(ValueError,'Initial catalog refresh required'):
                self.state.start({'action':action,'confirmed':True})
        self.factory.assert_not_called()
        self.assertEqual(self.state.profiles(),[])
    def test_corrupt_or_empty_catalog_blocks_read(self):
        for data in ({'manufacturers':{}}, {'manufacturers':{'INLAND':[]}}, {'manufacturers':{'INLAND':'PLA'}}, {'manufacturers':{'INLAND':[42]}}):
            save_catalog(self.state.catalog,{**self.data,**data})
            self.assertIsNone(status(self.state.catalog)['last_sync'])
            with self.assertRaisesRegex(ValueError,'Initial catalog refresh required'):
                self.state.start({'action':'read','confirmed':True})
        self.state.catalog.write_text('broken json')
        self.assertEqual(self.state.profiles(),[])
        self.factory.assert_not_called()
    @patch('ams_touch.web.scan')
    @patch('ams_touch.web.read_slot')
    def test_refresh_failure_then_success_unlocks(self,read,scan):
        scan.side_effect=[RuntimeError('remote secret'),self.data]
        self.state.start({'action':'refresh','confirmed':True}); result=self.wait()
        self.assertEqual(result['job']['state'],'error'); self.assertIn('retry',result['job']['message']); self.assertIsNone(result['catalog']['last_sync'])
        read.assert_not_called()
        read.side_effect=lambda c,s:{'slot':s,'profile':'PLA White','color':'#FFFFFFFF'}
        self.state.start({'action':'refresh','confirmed':True}); result=self.wait()
        self.assertEqual(result['job']['state'],'done'); self.assertIsNotNone(result['catalog']['last_sync'])
        self.assertEqual([s['slot'] for s in result['slots']],['A1','A2','A3','A4'])
        self.assertEqual(read.call_count,4)
    def test_valid_existing_catalog_does_not_require_refresh(self):
        save_catalog(self.state.catalog,self.data)
        self.assertEqual(len(self.state.profiles()),1)
        self.assertIsNotNone(self.state.snapshot()['catalog']['last_sync'])
    def test_refresh_requires_confirmation(self):
        with self.assertRaises(ValueError): self.state.start({'action':'refresh','confirmed':False})
        self.factory.assert_not_called()

    @patch('ams_touch.web.scan')
    @patch('ams_touch.web.read_slot')
    def test_refresh_read_failure_retains_catalog_and_allows_retry(self,read,scan):
        scan.return_value=self.data
        read.side_effect=[{'slot':'A1'}, RuntimeError('remote secret')]
        self.state.start({'action':'refresh','confirmed':True}); result=self.wait()
        self.assertEqual(result['job']['state'],'error')
        self.assertIn('Catalog saved',result['job']['message'])
        self.assertNotIn('remote secret',result['job']['message'])
        self.assertEqual(result['slots'],[])
        self.assertEqual(len(self.state.profiles()),1)
        read.side_effect=lambda c,s:{'slot':s,'profile':'PLA White','color':'#FFFFFFFF'}
        self.state.start({'action':'read','confirmed':True}); result=self.wait()
        self.assertEqual(result['job']['state'],'done')
        self.assertEqual(len(result['slots']),4)
        scan.assert_called_once()

    @patch('ams_touch.web.scan')
    @patch('ams_touch.web.read_slot')
    def test_first_run_holds_lock_and_stays_busy_until_complete(self,read,scan):
        scan.return_value=self.data
        entered=threading.Event(); release=threading.Event()
        def read_one(client,slot):
            with self.assertRaises(OperationBusy):
                with operation_lock(self.tmp.name): pass
            self.assertIsNotNone(status(self.state.catalog)['last_sync'])
            if slot=='A1':
                entered.set()
                if not release.wait(2): raise RuntimeError('test timed out')
            return {'slot':slot,'profile':'PLA White','color':'#FFFFFFFF'}
        read.side_effect=read_one
        self.state.start({'action':'refresh','confirmed':True})
        try:
            self.assertTrue(entered.wait(2))
            snap=self.state.snapshot()
            self.assertTrue(snap['job']['initial_setup'])
            self.assertEqual(snap['job']['state'],'running')
            self.assertEqual(snap['slots'],[])
            with self.assertRaises(OperationBusy): self.state.start({'action':'read','confirmed':True})
        finally: release.set()
        self.assertEqual(self.wait()['job']['state'],'done')
        self.factory.assert_called_once()

    @patch.dict('os.environ', {'AMS_CATALOG_REFRESH_MINUTES':'0'})
    @patch('ams_touch.web.scan')
    @patch('ams_touch.web.read_slot')
    def test_existing_catalog_manual_refresh_also_pulls_slots(self,read,scan):
        save_catalog(self.state.catalog,self.data)
        self.assertFalse(self.state.snapshot()['catalog']['due'])
        self.assertIsNone(self.state.snapshot()['catalog']['next_sync'])
        scan.return_value=self.data
        read.side_effect=lambda c,s:{'slot':s,'profile':'PLA White','color':'#FFFFFFFF'}
        self.state.start({'action':'refresh','confirmed':True}); result=self.wait()
        self.assertEqual(result['job']['state'],'done')
        self.assertEqual([s['slot'] for s in result['slots']],['A1','A2','A3','A4'])
        self.assertEqual(read.call_count,4)
