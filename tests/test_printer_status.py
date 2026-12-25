import json
import unittest
from ams_touch.telemetry import Config, Telemetry

class PrinterTests(unittest.TestCase):
    def setUp(self):
        self.now=0
        self.t=Telemetry(Config('192.168.1.20','TESTSERIAL01','secret'),clock=lambda:self.now)
        self.t.transition('listening')

    def ingest(self, report, retained=False):
        self.t.ingest(self.t.topic,json.dumps({'print':report}).encode(),retained)

    def snapshot(self): return self.t.printer_snapshot()

    def idle(self):
        self.ingest({'gcode_state':'IDLE','mc_print_stage':'1','ams_status':0,'ams':{'tray_now':'0'}})

    def test_lifecycle_and_mapping(self):
        self.idle()
        self.assertEqual(self.snapshot()['admission'],'auto')
        self.ingest({'ams_mapping':[0,-1,2,-1,-1],'ams_mapping2':[{'ams_id':0,'slot_id':0},{'ams_id':255,'slot_id':255},{'ams_id':0,'slot_id':2},{'ams_id':255,'slot_id':255},{'ams_id':255,'slot_id':255}]})
        self.ingest({'gcode_state':'PREPARE'})
        self.assertEqual(self.snapshot()['reserved_slots'],['A1','A3'])
        self.assertEqual(self.snapshot()['admission'],'blocked')
        self.assertIsNone(self.snapshot()['percent'])
        self.ingest({'gcode_state':'RUNNING','stg_cur':0,'mc_percent':86,'layer_num':6,'total_layer_num':10,'ams_status':261,'ams':{'tray_now':'2'}})
        s=self.snapshot()
        self.assertEqual((s['active_slot'],s['changing'],s['percent'],s['layer']),('A3',True,86,6))
        self.ingest({'mc_percent':90})
        self.assertEqual(self.snapshot()['layer'],6)
        self.ingest({'gcode_state':'PAUSE'})
        self.assertEqual(self.snapshot()['admission'],'blocked')
        self.ingest({'gcode_state':'FINISH','mc_percent':100,'mc_print_stage':'1','ams_status':0,'ams':{'tray_now':'255'}})
        self.assertIsNone(self.snapshot()['reserved_slots'])
        self.assertEqual(self.snapshot()['admission'],'auto')
        self.ingest({'gcode_state':'PREPARE'})
        self.assertIsNone(self.snapshot()['reserved_slots'])
        self.assertIsNone(self.snapshot()['percent'])

    def test_midprint_and_disconnect(self):
        self.ingest({'gcode_state':'RUNNING','stg_cur':0,'ams':{'tray_now':'2'}})
        self.assertIsNone(self.snapshot()['reserved_slots'])
        self.t.transition('disconnected')
        self.assertEqual(self.snapshot()['admission'],'manual')
        self.assertIsNone(self.snapshot()['active_slot'])
        self.t.transition('listening')
        self.ingest({'mc_percent':23})
        self.assertEqual(self.snapshot()['status'],'waiting')
        self.assertIsNone(self.snapshot()['last_known_state'])
        self.assertIsNone(self.snapshot()['last_known_label'])
        self.assertIsNone(self.snapshot()['percent'])

    def test_independent_expiry(self):
        self.idle()
        self.now=91
        self.ingest({'ams':{'ams':[{'id':'0','humidity_raw':32}]}})
        self.assertEqual(self.snapshot()['admission'],'manual')
        self.assertEqual(self.snapshot()['status'],'stale')
        self.assertIsNone(self.snapshot()['state'])
        self.assertEqual(self.snapshot()['last_known_state'],'IDLE')
        self.assertEqual(self.snapshot()['last_known_label'],'Idle')
        self.assertEqual(self.t.snapshot()['humidity_percent'],32)

    def test_stale_running_is_historical_not_fresh(self):
        self.ingest({'gcode_state':'RUNNING','stg_cur':0,'mc_percent':42})
        original=self.snapshot()['last_read_at']
        self.now=91
        self.ingest({'mc_percent':43})
        snapshot=self.snapshot()
        self.assertEqual(snapshot['status'],'stale')
        self.assertIsNone(snapshot['state'])
        self.assertIsNone(snapshot['percent'])
        self.assertEqual(snapshot['last_known_state'],'RUNNING')
        self.assertEqual(snapshot['last_known_label'],'Running')
        self.assertEqual(snapshot['last_read_at'],original)
        self.assertNotEqual(snapshot['admission'],'auto')
        self.idle()
        self.assertEqual(self.snapshot()['last_known_state'],'IDLE')
        self.assertEqual(self.snapshot()['admission'],'auto')

    def test_invalid_or_retained(self):
        self.ingest({'gcode_state':'IDLE','ams_status':0},True)
        self.assertEqual(self.snapshot()['admission'],'manual')
        self.idle()
        self.ingest({'gcode_state':'new-unsupported-state'})
        self.assertEqual(self.snapshot()['admission'],'manual')
        self.idle()
        self.ingest({'ams_mapping':[0,2],'ams_mapping2':[{'ams_id':0,'slot_id':1}]})
        self.ingest({'gcode_state':'PREPARE'})
        self.assertIsNone(self.snapshot()['reserved_slots'])

    def test_failed_requires_quiescence(self):
        self.ingest({'gcode_state':'FAILED','mc_print_stage':'1','ams_status':768,'ams':{'tray_now':'0'}})
        self.assertEqual(self.snapshot()['admission'],'manual')
        self.ingest({'ams_status':260})
        self.assertEqual(self.snapshot()['admission'],'blocked')
        self.ingest({'ams_status':0,'ams':{'tray_now':'255'}})
        self.assertEqual(self.snapshot()['admission'],'auto')

if __name__=='__main__': unittest.main()
