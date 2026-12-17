import json, os, subprocess, tempfile, unittest
from pathlib import Path
from unittest.mock import Mock, patch
from ams_touch.web import WebState, SLOTS
from ams_touch.catalog import save_catalog
from ams_touch.scheduler import utcnow
import test_web

class Startup(unittest.TestCase):
    def setUp(self):
        guard=patch('ams_touch.web.preflight'); self.guard_mock=guard.start(); self.addCleanup(guard.stop)
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name); self.factory=Mock(); self.state=WebState(self.root,self.factory)
        save_catalog(self.state.catalog,{'last_sync':utcnow().isoformat(),'manufacturers':{'INLAND':['PLA']}})
        self.rows=[{'slot':s,'profile':'PLA','color':'#FFFFFFFF'} for s in SLOTS]
    def wait(self): return test_web.Web.wait(self)
    @patch('ams_touch.web.read_slot')
    def test_restart_cache_read_only_then_live(self,read):
        read.side_effect=lambda c,s:next(x for x in self.rows if x['slot']==s)
        self.state.start({'action':'read','confirmed':True}); self.assertEqual(self.wait()['job']['state'],'done')
        self.factory.reset_mock(); self.state=WebState(self.root,self.factory)
        snap=self.state.snapshot(); self.assertEqual(snap['slots'],[]); self.assertEqual(snap['cached_slots']['slots'],self.rows)
        with self.assertRaisesRegex(ValueError,'stale'):
            self.state.start({'action':'assign','confirmed':True,'slot':'A1','manufacturer':'INLAND','profile':'PLA','color':'#FFFFFF','expected':{'profile':'PLA','color':'#FFFFFFFF'}})
        with self.assertRaises(ValueError): self.state.start({'action':'read','confirmed':False})
        self.factory.assert_not_called()
        self.state.start({'action':'read','confirmed':True}); snap=self.wait()
        self.assertEqual(snap['slots'],self.rows); self.assertIsNone(snap['cached_slots'])
    @patch('ams_touch.web.read_slot',side_effect=RuntimeError('unavailable'))
    def test_failed_read_retains_old_cache(self,read):
        save_catalog(self.state.slot_cache,{'saved_at':utcnow().isoformat(),'slots':self.rows})
        self.state=WebState(self.root,self.factory); old=self.state.slot_cache.read_bytes()
        self.state.start({'action':'read','confirmed':True}); snap=self.wait()
        self.assertEqual(snap['job']['state'],'error'); self.assertEqual(snap['slots'],[])
        self.assertEqual(snap['cached_slots']['slots'],self.rows); self.assertEqual(self.state.slot_cache.read_bytes(),old)
    def test_corrupt_or_partial_snapshot_ignored(self):
        for data in ('broken',json.dumps({'saved_at':utcnow().isoformat(),'slots':self.rows[:3]})):
            self.state.slot_cache.write_text(data); self.assertIsNone(WebState(self.root,self.factory).snapshot()['cached_slots'])
        self.factory.assert_not_called()
    def test_missing_catalog_still_requires_setup(self):
        save_catalog(self.state.slot_cache,{'saved_at':utcnow().isoformat(),'slots':self.rows})
        self.state.catalog.unlink(); self.state=WebState(self.root,self.factory)
        with self.assertRaisesRegex(ValueError,'Initial catalog'): self.state.start({'action':'read','confirmed':True})
        self.factory.assert_not_called()

class AutoStart(unittest.TestCase):
    def test_policy_selection(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); docker=root/'docker'; listing=root/'autostart'; listing.write_text('other 5\n')
            docker.write_text('#!/bin/sh\ncase "$1" in\ninspect) case "$5" in *RestartPolicy*) echo "$MOCK_POLICY";; *) echo /bambustudio;; esac;;\ncompose) printf "compose-policy=%s\\n" "$AMS_RESTART_POLICY";;\n*) exit 1;; esac\n'); docker.chmod(0o755)
            env={**os.environ,'PATH':str(root)+':'+os.environ['PATH'],'AMS_UNRAID_AUTOSTART_FILE':str(listing)}
            for policy,expected,autostart in [('always','always',False),('unless-stopped','unless-stopped',False),('no','no',False),('on-failure','no',False),('no','unless-stopped',True)]:
                listing.write_text('bambustudio 10\n' if autostart else 'other 5\n')
                result=subprocess.run(['sh','scripts/compose-up.sh','bambustudio'],env={**env,'MOCK_POLICY':policy},capture_output=True,text=True,check=True)
                self.assertIn('compose-policy='+expected+'\n',result.stdout)
            result=subprocess.run(['sh','scripts/compose-up.sh','bambustudio'],env={**env,'MOCK_POLICY':'unknown'},capture_output=True,text=True)
            self.assertNotEqual(result.returncode,0); self.assertNotIn('compose-policy=',result.stdout)
