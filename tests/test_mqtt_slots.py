import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
from ams_touch.telemetry import Telemetry,Config
from ams_touch.web import WebState
from ams_touch.catalog import save_catalog
from ams_touch.scheduler import utcnow

PRESETS=[
    ('P7a3df44','INLAND','INLAND PLA Sand','PLA','C2B280FF',205,225),
    ('P8634fe6','JAYO','JAYO PETG Orange','PETG','FFA500FF',240,260),
    ('P158c473','INLAND','INLAND PLA rED','PLA','F72323FF',190,230),
    ('P842d27d','INLAND','INLAND PETG Black','PETG','000000FF',210,250)
]


def report():
    return {'gcode_state':'IDLE','mc_print_stage':'1','ams_status':0,
            'ams':{'ams_exist_bits':'1','tray_exist_bits':'f','tray_reading_bits':'0','ams':[
            {'id':'0','tray':[{'id':str(i),'tray_info_idx':fid,'tray_type':typ,'tray_color':rgb,
              'nozzle_temp_min':str(low),'nozzle_temp_max':str(high)}
              for i,(fid,vendor,name,typ,rgb,low,high) in enumerate(PRESETS)]}]}}


class FastRead(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.presets=self.root/'filament'; self.presets.mkdir()
        (self.presets/'base').mkdir()
        self.clock=0
        self.telemetry=Telemetry(Config('192.168.1.20','TESTSERIAL01','secret'),clock=lambda:self.clock)
        self.telemetry.transition('listening')
        self.factory=Mock()
        (self.root/'data').mkdir()
        with patch.dict(os.environ,{'AMS_MQTT_PRESET_DIR':str(self.presets)}):
            self.state=WebState(self.root/'data',self.factory,telemetry=self.telemetry)
        brands={}
        self.expected=[]
        for i,(fid,vendor,name,typ,rgb,low,high) in enumerate(PRESETS):
            brands.setdefault(vendor,[]).append(name)
            preset={'name':name+' @Bambu Lab P1S 0.4 nozzle','filament_id':fid,'filament_vendor':[vendor],
                    'filament_type':[typ],'nozzle_temperature_range_low':[str(low)],'nozzle_temperature_range_high':[str(high)]}
            (self.presets/'base'/f'{name}.json').write_text(json.dumps(preset))
            self.expected.append({'slot':'A'+str(i+1),'profile':name,'color':'#'+rgb})
        save_catalog(self.state.catalog,{'last_sync':utcnow().isoformat(),'manufacturers':brands})
        for target,kwargs in [('preflight',{}),('inspect_activity',{'return_value':{'state':'unknown'}}),
                              ('read_slot',{'side_effect':lambda c,s:next(r for r in self.expected if r['slot']==s)})]:
            p=patch('ams_touch.web.'+target,**kwargs); setattr(self,target,p.start()); self.addCleanup(p.stop)

    def ingest(self,r,retained=False):
        self.telemetry.ingest(self.telemetry.topic,json.dumps({'print':r}).encode(),retained=retained)

    def run_read(self,mode='auto'):
        self.state.run({'action':'read','confirmed':True,'idle_mode':mode},None)
        return self.state.snapshot()

    def test_four_exact_ids_read_without_gui(self):
        self.ingest(report())
        result=self.run_read()
        self.assertEqual(result['slots'],self.expected)
        self.assertIn('MQTT',result['job']['message'])
        self.factory.assert_not_called()
        self.preflight.assert_not_called()
        self.assertTrue(self.state.slot_cache.exists())

    def test_startup_uses_fast_read(self):
        self.ingest(report())
        with patch.dict(os.environ,{'AMS_AUTO_READ_ON_START':'true'}):
            worker=self.state.begin_startup_read()
        worker.join(2)
        from test_web import Web
        result=Web.wait(self)
        self.assertEqual(result['slots'],self.expected)
        self.factory.assert_not_called()

    def test_partial_tray_report_invalidates_not_merges(self):
        self.ingest(report())
        self.ingest({'ams':{'ams':[{'id':'0','tray':[{'id':'1','tray_color':'ABCDEFff'}]}]}})
        self.assertIsNone(self.telemetry.slot_snapshot())
        self.assertEqual(self.run_read()['slots'],self.expected)
        self.factory.assert_called_once()

    def test_missing_unit_duplicate_tray_wrong_color_and_empty_clear(self):
        for mutate in (
            lambda r:r['ams']['ams'].append({'id':'1'}),
            lambda r:r['ams']['ams'][0]['tray'][1].update(id='0'),
            lambda r:r['ams']['ams'][0]['tray'][1].update(tray_color='00000000'),
            lambda r:r['ams'].update(tray_exist_bits='e'),
            lambda r:r['ams'].update(tray_reading_bits='2')):
            self.ingest(report())
            self.assertIsNotNone(self.telemetry.slot_snapshot())
            r=report();mutate(r);self.ingest(r)
            self.assertIsNone(self.telemetry.slot_snapshot())

    def test_humidity_delta_does_not_refresh_or_clear_slot_age(self):
        self.ingest(report())
        self.clock=89
        self.ingest({'ams':{'ams':[{'id':'0','humidity_raw':'30'}]}})
        self.assertIsNotNone(self.telemetry.slot_snapshot())
        self.clock=90
        self.assertIsNone(self.telemetry.slot_snapshot())

    def test_disconnect_retained_and_unverified_never_authorize(self):
        self.ingest(report(),retained=True)
        self.assertIsNone(self.telemetry.slot_snapshot())
        self.ingest(report())
        self.telemetry.transition('disconnected')
        self.assertIsNone(self.telemetry.slot_snapshot())
        self.telemetry.transition('listening')
        self.assertIsNone(self.telemetry.slot_snapshot())
        self.telemetry.config=Config('192.168.1.20','TESTSERIAL01','secret',verify=False)
        self.ingest(report())
        self.assertIsNone(self.telemetry.slot_snapshot())

    def test_duplicate_id_or_unknown_preset_uses_gui(self):
        self.ingest(report())
        p=next((self.presets/'base').glob('*.json'))
        (self.presets/'duplicate.json').write_bytes(p.read_bytes())
        self.assertEqual(self.run_read()['slots'],self.expected)
        self.factory.assert_called_once()

    def test_temperature_mismatch_uses_gui(self):
        r=report();r['ams']['ams'][0]['tray'][0]['nozzle_temp_min']='200'
        self.ingest(r)
        self.assertEqual(self.run_read()['slots'],self.expected)
        self.factory.assert_called_once()

    def test_manual_mode_and_busy_not_fast(self):
        self.ingest(report())
        self.run_read('manual')
        self.factory.assert_called_once()
        self.factory.reset_mock()
        self.ingest({'gcode_state':'RUNNING','mc_print_stage':'2'})
        self.assertEqual(self.run_read()['job']['state'],'error')
        self.factory.assert_not_called()

    def test_catalog_alias_missing_no_guess(self):
        self.ingest(report())
        save_catalog(self.state.catalog,{'last_sync':utcnow().isoformat(),'manufacturers':{'INLAND':['Other']}})
        self.assertEqual(self.run_read()['slots'],self.expected)
        self.factory.assert_called_once()

    def test_report_changes_during_lookup_falls_back(self):
        self.ingest(report())
        from ams_touch.preset_lookup import resolve
        def lookup(*args):
            result=resolve(*args)
            r=report();r['ams']['ams'][0]['tray'][0]['tray_color']='FF0000FF';self.ingest(r)
            return result
        with patch('ams_touch.web.resolve_presets',side_effect=lookup):
            self.assertEqual(self.run_read()['slots'],self.expected)
        self.factory.assert_called_once()

    def test_gui_assignment_invalidates_precommit_and_during_commit_reports(self):
        self.ingest(report())
        self.state.slots=list(self.expected)
        def assignment(*args,**kwargs):
            self.assertIsNone(self.telemetry.slot_snapshot())
            self.ingest(report()) # A report arriving during a commit may still be old.
            return {'status':'verified-readback','profile':self.expected[0]['profile'],'color':'#ABCDEFff'}
        with patch('ams_touch.web.assign_slot',side_effect=assignment) as assign:
            self.state.run({'action':'assign','slot':'A1','manufacturer':'INLAND',
                            'profile':self.expected[0]['profile'],'color':'#ABCDEF',
                            'idle_mode':'auto','confirmed':True},
                           {'profile':self.expected[0]['profile'],'color':self.expected[0]['color']})
        assign.assert_called_once()
        self.assertEqual(self.state.snapshot()['job']['state'],'done')
        self.assertIsNone(self.telemetry.slot_snapshot())
        self.ingest(report())
        self.assertIsNotNone(self.telemetry.slot_snapshot())

    def test_assignment_mqtt_requires_new_complete_matching_report(self):
        desired={k:self.expected[0][k] for k in ('profile','color')}
        self.ingest(report())
        self.telemetry.invalidate_slot_snapshot()
        self.assertIsNone(self.state.mqtt_verify_assignment('A1',desired))
        self.ingest(report(),retained=True)
        self.assertIsNone(self.state.mqtt_verify_assignment('A1',desired))
        self.ingest(report())
        self.assertEqual(self.state.mqtt_verify_assignment('A1',desired),desired)
        self.assertIsNone(self.state.mqtt_verify_assignment('A2',desired))
        self.assertIsNone(self.state.mqtt_verify_assignment('A1',dict(desired,color='#123ABCFF')))
        self.clock=91
        self.assertIsNone(self.state.mqtt_verify_assignment('A1',desired))

    @patch.dict(os.environ,{'AMS_MQTT_VERIFY_ASSIGNMENT':'true'})
    def test_assignment_web_callback_invalidates_again_after_commit(self):
        self.ingest(report()); self.state.slots=list(self.expected)
        desired={k:self.expected[0][k] for k in ('profile','color')}
        def assignment(*args,**kwargs):
            self.ingest(report())
            kwargs['after_commit_click']()
            self.assertIsNone(kwargs['verify_committed']('A1',desired))
            self.ingest(report())
            self.assertEqual(kwargs['verify_committed']('A1',desired),desired)
            return {'status':'verified-readback',**desired,'verification_source':'mqtt'}
        with patch('ams_touch.web.assign_slot',side_effect=assignment):
            self.state.run({'action':'assign','slot':'A1','manufacturer':'INLAND',
                            'profile':desired['profile'],'color':desired['color'][:7],
                            'idle_mode':'auto','confirmed':True},desired)
        self.assertEqual(self.state.snapshot()['job']['message'],'Verified Slot 1 via MQTT.')
        self.assertIsNone(self.telemetry.slot_snapshot())

    def test_assignment_can_verify_target_despite_unmapped_other_slot(self):
        r=report(); r['ams']['ams'][0]['tray'][2]['tray_info_idx']='unknownPreset'
        self.ingest(r)
        desired={k:self.expected[0][k] for k in ('profile','color')}
        self.assertEqual(self.state.mqtt_verify_assignment('A1',desired),desired)
        self.assertIsNone(self.state.mqtt_verify_assignment('A3',{k:self.expected[2][k] for k in ('profile','color')}))
        self.assertIsNone(self.state.fast_read({'idle_mode':'auto'}))
    def test_mqtt_diagnostics_explain_missing_report_and_partial_and_expiry(self):
        self.telemetry.invalidate_slot_snapshot()
        self.assertIn('invalidation',self.telemetry.slot_snapshot_diagnostic())
        self.ingest({'ams':{'ams':[{'id':'0','tray':[{'id':'1','tray_color':'ABCDEFff'}]}]}})
        self.assertIn('partial tray',self.telemetry.slot_snapshot_diagnostic())
        self.ingest(report()); self.clock=91
        self.assertIn('expired',self.telemetry.slot_snapshot_diagnostic())
        self.telemetry.transition('disconnected')
        self.assertIn('not listening',self.telemetry.slot_snapshot_diagnostic())
    def test_fingerprint_is_unique_and_contains_exact_target(self):
        self.assertEqual(self.state.profile_fingerprint('INLAND',self.expected[0]['profile']),frozenset(r['profile'] for r in self.expected if r['profile'].startswith('INLAND')))
        self.assertIsNone(self.state.profile_fingerprint('INLAND','wrong'))
        save_catalog(self.state.catalog,{'last_sync':utcnow().isoformat(),'manufacturers':{'INLAND':['Same'],'Other':['Same']}})
        self.assertIsNone(self.state.profile_fingerprint('INLAND','Same'))
    @patch.dict(os.environ,{'AMS_TIMING':'true'})
    def test_diagnostic_no_raw_id(self):
        r=report();r['ams']['ams'][0]['tray'][0]['tray_info_idx']='PRIVATE_ID'
        self.ingest(r)
        with patch('builtins.print') as log:
            self.assertIsNone(self.state.mqtt_verify_assignment('A1',{'profile':'X','color':'#000000FF'}))
        printed=str(log.call_args_list)
        self.assertIn('Slot 1: preset ID absent',printed)
        self.assertNotIn('PRIVATE_ID',printed)

    def test_target_vendor_must_match_requested_brand(self):
        self.ingest(report())
        desired={k:self.expected[0][k] for k in ('profile','color')}
        self.assertEqual(self.state.mqtt_verify_assignment('A1',desired,'INLAND'),desired)
        self.assertIsNone(self.state.mqtt_verify_assignment('A1',desired,'JAYO'))
