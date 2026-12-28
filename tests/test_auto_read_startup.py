"""One-shot startup read uses real passive admission, never manual fallback."""
import json
import os
import tempfile
import unittest
from unittest.mock import Mock, patch
from ams_touch.catalog import save_catalog
from ams_touch.scheduler import utcnow
from ams_touch.telemetry import Config, Telemetry
from ams_touch.web import WebState, SLOTS
import test_web


class AutoReadStartup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.factory = Mock()
        self.desktop={"windows":[{"mapped":True,"app_id":"BambuStudio","parent":None,"title":"Bambu Studio","id":1}],"outputs":[{}]}
        self.factory.return_value.desktop.return_value=self.desktop
        self.telemetry = Telemetry(Config('192.168.1.20', 'TESTSERIAL01', 'secret'))
        self.telemetry.transition('listening')
        self.state = WebState(tmp.name, self.factory, telemetry=self.telemetry)
        save_catalog(self.state.catalog, {'last_sync':utcnow().isoformat(),
                                          'manufacturers':{'INLAND':['PLA']}})
        self.rows = [{'slot':s,'profile':'PLA','color':'#FFFFFFFF'} for s in SLOTS]
        for target, kwargs in [('preflight', {}), ('inspect_activity', {'return_value':{'state':'unknown'}}),
                               ('read_slot', {'side_effect':lambda c,s:next(r for r in self.rows if r['slot']==s)}),
                               ('scan', {}), ('assign_slot', {})]:
            p = patch('ams_touch.web.'+target, **kwargs)
            setattr(self, target, p.start())
            self.addCleanup(p.stop)
        self.addCleanup(self.state.startup_cancel.set)

    def wait(self):
        return test_web.Web.wait(self)

    def ingest(self, report):
        self.telemetry.ingest(self.telemetry.topic, json.dumps({'print':report}).encode())

    def idle(self):
        self.ingest({'gcode_state':'IDLE','mc_print_stage':'1','ams_status':0})

    def enable(self):
        with patch.dict(os.environ, {'AMS_AUTO_READ_ON_START':'true'}):
            return self.state.begin_startup_read()

    def test_disabled_and_invalid_setting(self):
        self.idle()
        for value in ('false','yes',''):
            with patch.dict(os.environ, {'AMS_AUTO_READ_ON_START':value}):
                self.assertIsNone(self.state.begin_startup_read())
        self.factory.assert_not_called()

    def test_default_enabled_if_variable_missing(self):
        self.idle()
        with patch.dict(os.environ):
            os.environ.pop('AMS_AUTO_READ_ON_START', None)
            worker = self.state.begin_startup_read()
        self.assertIsNotNone(worker)
        worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(self.wait()['slots'], self.rows)
        self.assertEqual(self.read_slot.call_count, 4)
        self.scan.assert_not_called()
        self.assign_slot.assert_not_called()

    def test_verified_idle_reads_once_and_persists(self):
        self.idle()
        worker = self.enable()
        worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(self.wait()['slots'], self.rows)
        self.assertEqual(self.read_slot.call_count, 4)
        self.assertTrue(self.state.slot_cache.exists())
        self.assertIsNone(self.enable())
        self.scan.assert_not_called()
        self.assign_slot.assert_not_called()

    def test_waits_for_idle(self):
        self.ingest({'gcode_state':'RUNNING','mc_print_stage':'2','ams_status':0})
        worker = self.enable()
        self.assertEqual(self.state.snapshot()['job']['startup'], 'waiting')
        self.factory.assert_not_called()
        self.idle()
        worker.join(4)
        self.assertFalse(worker.is_alive())
        self.assertEqual(self.wait()['job']['state'], 'done')
        self.assertNotIn('startup', self.state.snapshot()['job'])

    def test_waits_for_studio_without_gui_actions(self):
        from ams_touch.diagnostics import SetupError
        self.idle()
        self.factory.return_value.desktop.side_effect=[SetupError('pelorus_connection'), self.desktop]
        self.state.wait_for_startup_read(timeout=2,interval=.01)
        self.assertEqual(self.wait()['slots'],self.rows)
        self.assertEqual(self.factory.return_value.desktop.call_count,2)
        self.read_slot.assert_called()
        self.assign_slot.assert_not_called()
        self.scan.assert_not_called()
    def test_studio_not_ready_never_starts_gui_read(self):
        self.idle()
        self.factory.return_value.desktop.return_value={'windows':[],'outputs':[]}
        self.state.wait_for_startup_read(timeout=.04,interval=.005)
        self.read_slot.assert_not_called()
        self.preflight.assert_not_called()
        self.assertIn('Bambu Studio desktop',self.state.snapshot()['job']['message'])

    def test_startup_waits_through_https_handshake_failure(self):
        from ams_touch.diagnostics import SetupError
        self.idle()
        self.factory.return_value.desktop.side_effect=[SetupError('pelorus_tls_handshake'),self.desktop]
        self.state.wait_for_startup_read(timeout=2,interval=.01)
        self.assertEqual(self.factory.return_value.desktop.call_count,2)
        self.assertEqual(self.wait()['slots'],self.rows)
        self.assertEqual(self.read_slot.call_count,4)
        self.assign_slot.assert_not_called()

    def test_startup_stops_on_genuine_certificate_failure(self):
        from ams_touch.diagnostics import SetupError
        self.idle()
        self.factory.return_value.desktop.side_effect=SetupError('pelorus_tls')
        self.state.wait_for_startup_read(timeout=2,interval=.01)
        self.factory.return_value.desktop.assert_called_once()
        self.preflight.assert_not_called()
        self.read_slot.assert_not_called()
        self.assertIn('certificate verification failed',self.wait()['job']['message'])

    def test_startup_preflight_handshake_failure_retries_before_action(self):
        from ams_touch.diagnostics import SetupError
        self.idle()
        self.preflight.side_effect=[SetupError('pelorus_tls_handshake'),None]
        self.state.wait_for_startup_read(timeout=2,interval=.01)
        self.assertEqual(self.preflight.call_count,2)
        self.assertEqual(self.wait()['slots'],self.rows)
        self.assertEqual(self.read_slot.call_count,4)

    def test_startup_preflight_handshake_failure_after_action_never_replays(self):
        from ams_touch.diagnostics import SetupError
        self.idle()
        def after_action(*args,**kwargs):
            kwargs['before_action']()
            raise SetupError('pelorus_tls_handshake')
        self.preflight.side_effect=after_action
        self.state.wait_for_startup_read(timeout=2,interval=.01)
        self.preflight.assert_called_once()
        self.read_slot.assert_not_called()
        self.assertEqual(self.wait()['job']['state'],'error')

    def test_main_window_exists_before_ams_ready_retries_preflight(self):
        from ams_touch.gui import GUIBlocked
        self.idle()
        self.preflight.side_effect=[GUIBlocked('Device tab or AMS not ready'),None]
        self.state.wait_for_startup_read(timeout=2,interval=.01)
        self.assertEqual(self.wait()['slots'],self.rows)
        self.assertEqual(self.preflight.call_count,2)
        self.assertEqual(self.read_slot.call_count,4)
        self.scan.assert_not_called()
        self.assign_slot.assert_not_called()

    def test_preflight_persistent_block_waits_then_preserves_snapshot(self):
        from ams_touch.gui import GUIBlocked
        self.idle()
        save_catalog(self.state.slot_cache, {'saved_at':utcnow().isoformat(),'slots':self.rows})
        old=self.state.slot_cache.read_bytes()
        self.preflight.side_effect=GUIBlocked('Unknown blocking dialog')
        self.state.wait_for_startup_read(timeout=.08,interval=.01)
        self.assertGreaterEqual(self.preflight.call_count,2)
        self.assertEqual(self.state.slot_cache.read_bytes(),old)
        self.assertIn('Startup AMS read skipped',self.state.snapshot()['job']['message'])
        self.assertNotIn('startup',self.state.snapshot()['job'])
        self.read_slot.assert_not_called()
        self.assign_slot.assert_not_called()

    def test_preflight_does_not_retry_after_gui_action_attempted(self):
        from ams_touch.gui import GUIBlocked
        self.idle()
        def after_action(*args,**kwargs):
            kwargs['before_action']()
            raise GUIBlocked('Desktop changed after navigation')
        self.preflight.side_effect=after_action
        self.state.wait_for_startup_read(timeout=2,interval=.01)
        self.assertEqual(self.preflight.call_count,1)
        self.assertEqual(self.wait()['job']['state'],'error')
        self.read_slot.assert_not_called()

    def test_preflight_transport_error_after_action_is_not_replayed(self):
        from ams_touch.diagnostics import SetupError
        self.idle()
        def after_action(*args,**kwargs):
            kwargs['before_action']()
            raise SetupError('pelorus_connection')
        self.preflight.side_effect=after_action
        self.state.wait_for_startup_read(timeout=2,interval=.01)
        self.assertEqual(self.preflight.call_count,1)
        self.assertEqual(self.wait()['job']['state'],'error')
        self.read_slot.assert_not_called()

    def test_preflight_retry_checks_fresh_idle_again(self):
        from ams_touch.gui import GUIBlocked
        self.idle()
        def block(*args,**kwargs):
            self.ingest({'gcode_state':'RUNNING'})
            raise GUIBlocked('Device not ready')
        self.preflight.side_effect=block
        self.state.wait_for_startup_read(timeout=.08,interval=.01)
        self.assertEqual(self.preflight.call_count,1)
        self.read_slot.assert_not_called()

    def test_startup_failed_slot_read_is_not_retried(self):
        from ams_touch.gui import GUIBlocked
        self.idle()
        self.read_slot.side_effect=GUIBlocked('Slot dialog not ready')
        self.state.wait_for_startup_read(timeout=2,interval=.01)
        self.assertEqual(self.preflight.call_count,1)
        self.assertEqual(self.read_slot.call_count,1)
        self.assertEqual(self.wait()['job']['state'],'error')
        self.assign_slot.assert_not_called()

    def test_manual_read_can_supersede_deferred_preflight(self):
        import threading
        from ams_touch.gui import GUIBlocked
        self.idle()
        self.preflight.side_effect=[GUIBlocked('Device tab or AMS not ready'),None]
        worker=threading.Thread(target=self.state.wait_for_startup_read,kwargs={'timeout':3,'interval':1})
        worker.start()
        try:
            for _ in range(200):
                job=self.state.snapshot()['job']
                if job.get('startup')=='waiting' and self.preflight.call_count==1: break
                threading.Event().wait(.005)
            else: self.fail('startup did not return to waiting')
            self.state.start({'action':'read','confirmed':True,'idle_mode':'manual'})
            self.assertEqual(self.wait()['slots'],self.rows)
        finally:
            self.state.startup_cancel.set()
            worker.join(3)
        self.assertEqual(self.preflight.call_count,2)
        self.assertEqual(self.read_slot.call_count,4)

    def test_navigation_callback_precedes_single_click(self):
        from ams_touch.gui import ensure_device, GUIBlocked
        client=Mock()
        desktop={'windows':[{'mapped':True,'app_id':'BambuStudio','parent':None,'title':'Studio','id':1,'focused':True}],'outputs':[{}]}
        client.desktop.return_value=desktop
        ready=(desktop,1,{})
        events=[]
        client.tool.side_effect=lambda *args,**kwargs:events.append('click')
        before=lambda:events.append('guard')
        with patch('ams_touch.gui.verify_device',side_effect=[GUIBlocked('loading'),ready]), patch('ams_touch.gui.locate_device_tab',return_value=[50,50]):
            self.assertEqual(ensure_device(client,desktop,1,timeout=.5,before_action=before),ready)
        self.assertEqual(events,['guard','click'])

    def test_timeout_without_fresh_idle(self):
        self.state.job['startup']='waiting'
        self.state.wait_for_startup_read(timeout=.03, interval=.005)
        self.assertNotIn('startup', self.state.snapshot()['job'])
        self.factory.assert_not_called()
        self.assertTrue(self.state.startup_cancel.is_set())
        self.assertIn('skipped', self.state.snapshot()['job']['message'])

    def test_reading_state_remains_until_read_finishes(self):
        import threading
        entered, release = threading.Event(), threading.Event()
        def paused_read(client, slot):
            entered.set()
            self.assertTrue(release.wait(3))
            return next(row for row in self.rows if row['slot']==slot)
        self.read_slot.side_effect = paused_read
        self.idle()
        worker = self.enable()
        try:
            self.assertTrue(entered.wait(2))
            job = self.state.snapshot()['job']
            self.assertEqual(job['state'], 'running')
            self.assertEqual(job['startup'], 'reading')
            self.assertEqual(job['step'], 1)
        finally:
            release.set()
        worker.join(2)
        self.assertNotIn('startup', self.wait()['job'])

    def test_no_catalog_never_scans(self):
        self.state.catalog.unlink()
        self.idle()
        self.assertIsNone(self.enable())
        self.factory.assert_not_called()
        self.scan.assert_not_called()

    def test_mqtt_unavailable_skips(self):
        self.state.telemetry = Telemetry()
        self.assertIsNone(self.enable())
        self.factory.assert_not_called()

    def test_unverified_tls_skips(self):
        self.state.telemetry = Telemetry(Config('192.168.1.20','TESTSERIAL01','secret',verify=False))
        self.state.telemetry.transition('listening')
        self.state.telemetry.ingest(self.state.telemetry.topic, json.dumps({'print':{'gcode_state':'IDLE','mc_print_stage':'1','ams_status':0}}).encode())
        self.assertIsNone(self.enable())
        self.factory.assert_not_called()

    def test_stale_idle_never_authorizes_startup(self):
        now = [0]
        self.telemetry.clock = lambda: now[0]
        self.idle()
        now[0] = 91
        self.state.wait_for_startup_read(timeout=.03, interval=.005)
        self.factory.assert_not_called()

    def test_manual_read_cancels_pending_startup(self):
        worker = self.enable()
        self.state.start({'action':'read','confirmed':True,'idle_mode':'manual'})
        worker.join(2)
        self.assertEqual(self.wait()['slots'], self.rows)
        self.idle()
        self.assertIsNone(self.enable())
        self.assertEqual(self.read_slot.call_count, 4)

    def test_gui_busy_veto_does_not_retry(self):
        self.idle()
        self.inspect_activity.return_value = {'state':'busy'}
        worker = self.enable()
        worker.join(2)
        self.assertEqual(self.wait()['job']['state'], 'error')
        self.read_slot.assert_not_called()
        self.assertIsNone(self.enable())

    def test_idle_lost_during_read_preserves_old_snapshot(self):
        save_catalog(self.state.slot_cache, {'saved_at':utcnow().isoformat(),'slots':self.rows})
        old = self.state.slot_cache.read_bytes()
        def first(client, slot):
            self.ingest({'gcode_state':'PREPARE'})
            return self.rows[0]
        self.read_slot.side_effect = first
        self.idle()
        worker = self.enable()
        worker.join(2)
        result = self.wait()
        self.assertEqual(result['job']['state'],'error')
        self.assertEqual(result['slots'],[])
        self.assertEqual(self.state.slot_cache.read_bytes(),old)
        self.assertEqual(self.read_slot.call_count,1)
