import json
import ssl
import sys
import types
import unittest
from datetime import datetime, timezone, timedelta
from unittest.mock import Mock, patch
from ams_touch.telemetry import Config, Telemetry, parse_report, start_from_env, temperature_unit_from_env

ENV = {'AMS_MQTT_ENABLED':'true','AMS_MQTT_HOST':'192.168.1.20',
       'AMS_MQTT_SERIAL':'TESTSERIAL01','AMS_MQTT_ACCESS_CODE':'private-code',
       'AMS_AUTO_READ_ON_START':'false'}
def report(*units):
    return json.dumps({'print':{'ams':{'ams':list(units)}}}).encode()

class Parsing(unittest.TestCase):
    def test_actual_percent_not_index(self):
        self.assertEqual(parse_report(report({'id':'0','humidity':'2','humidity_raw':'27','temp':'34.3'})),
                         {'humidity_percent':27,'temperature_c':34.3,'humidity_grade':'D'})
        self.assertEqual(parse_report(report({'id':'0','humidity':'2'})),{'humidity_grade':'D'})
    def test_original_ams_grade_mapping(self):
        for level, grade in enumerate('EDCBA',1):
            self.assertEqual(parse_report(report({'id':0,'humidity':str(level)})),{'humidity_grade':grade})
        for invalid in (0,6,1.5,True,'NaN',None):
            self.assertEqual(parse_report(report({'id':0,'humidity':invalid})),{'humidity_grade':None})
        self.assertNotIn('humidity_grade',parse_report(report({'id':0,'humidity_raw':32})))
    def test_target_unit_and_invalid_values(self):
        self.assertEqual(parse_report(report({'id':1,'humidity_raw':4},{'id':0,'humidity_raw':0,'temp':'NaN'})),
                         {'humidity_percent':0,'temperature_c':None})
        for val in (255,-1,101,True,'Infinity',[],None):
            self.assertIsNone(parse_report(report({'id':0,'humidity_raw':val}))['humidity_percent'])
        self.assertEqual(parse_report(report({'id':0},{'id':'0','humidity_raw':20})),{})
        for payload in (b'{',b'null',b'[]',b'1',b' '*1048577):
            self.assertEqual(parse_report(payload),{})

class Configuration(unittest.TestCase):
    def test_temperature_unit_display_preference(self):
        self.assertEqual(temperature_unit_from_env({}), 'C')
        for value, expected in [('C','C'), ('F','F'), ('f','F'), (' c ','C')]:
            self.assertEqual(temperature_unit_from_env({'AMS_TEMPERATURE_UNIT':value}), expected)
        with patch('builtins.print') as log:
            self.assertEqual(temperature_unit_from_env({'AMS_TEMPERATURE_UNIT':'invalid'}), 'C')
            log.assert_called_once()
        with patch.dict('os.environ', {'AMS_TEMPERATURE_UNIT':'F'}):
            self.assertEqual(temperature_unit_from_env(), 'F')
            self.assertEqual(parse_report(report({'id':0,'temp':27.6}))['temperature_c'], 27.6)

    def test_opt_in(self):
        self.assertIsNone(Config.from_env({}))
        c=Config.from_env(ENV)
        self.assertTrue(c.verify)
        self.assertNotIn(ENV['AMS_MQTT_ACCESS_CODE'],repr(c))
        for update in ({'AMS_MQTT_HOST':'8.8.8.8'}, {'AMS_MQTT_SERIAL':'#'},
                       {'AMS_MQTT_TLS_VERIFY':'maybe'}, {'AMS_MQTT_STALE_SECONDS':'0'},
                       {'AMS_MQTT_ACCESS_CODE':''}):
            with self.assertRaises(ValueError): Config.from_env({**ENV,**update})
    def test_tls_hostname_exception_requires_ca(self):
        with self.assertRaises(ValueError):
            Config.from_env({**ENV,'AMS_MQTT_TLS_CHECK_HOSTNAME':'false'})
        self.assertFalse(Config.from_env({**ENV,'AMS_MQTT_CA_FILE':'/certs/printer.pem',
                         'AMS_MQTT_TLS_CHECK_HOSTNAME':'false'}).check_hostname)
        self.assertFalse(Config.from_env({**ENV,'AMS_MQTT_TLS_VERIFY':'false'}).verify)
        with self.assertRaises(ValueError):
            Config.from_env({**ENV,'AMS_MQTT_CA_FILE':'/certs/printer.pem','AMS_MQTT_TLS_VERIFY':'false'})
    def test_legacy_cert_requires_explicit_verified_trust(self):
        self.assertFalse(Config.from_env(ENV).legacy_cert)
        with self.assertRaises(ValueError): Config.from_env({**ENV,'AMS_MQTT_TLS_LEGACY_CERT':'true'})
        with self.assertRaises(ValueError): Config.from_env({**ENV,'AMS_MQTT_TLS_LEGACY_CERT':'maybe'})
        self.assertTrue(Config.from_env({**ENV,'AMS_MQTT_TLS_LEGACY_CERT':'true','AMS_MQTT_CA_FILE':'/certs/printer.pem'}).legacy_cert)
    def test_initial_status_request_defaults_and_override(self):
        default_env={k:v for k,v in ENV.items() if k!='AMS_AUTO_READ_ON_START'}
        self.assertTrue(Config.from_env(default_env).request_status_on_start)
        self.assertTrue(Config.from_env({**ENV,'AMS_AUTO_READ_ON_START':'true'}).request_status_on_start)
        self.assertFalse(Config.from_env(ENV).request_status_on_start)
        self.assertFalse(Config.from_env({**default_env,'AMS_MQTT_REQUEST_STATUS_ON_START':'false'}).request_status_on_start)
        self.assertTrue(Config.from_env({**ENV,'AMS_MQTT_REQUEST_STATUS_ON_START':'true'}).request_status_on_start)
        with self.assertRaises(ValueError):
            Config.from_env({**ENV,'AMS_MQTT_REQUEST_STATUS_ON_START':'invalid'})

    def test_bad_config_is_optional(self):
        with patch.dict('os.environ',{'AMS_MQTT_ENABLED':'true'},clear=True):
            self.assertEqual(start_from_env().snapshot()['status'],'configuration_error')

class Passive(unittest.TestCase):
    def setUp(self):
        self.now=0
        self.base=datetime(2026,12,23,18,43,20,tzinfo=timezone.utc)
        self.t=Telemetry(Config.from_env(ENV),clock=lambda:self.now,wall_clock=lambda:self.base+timedelta(seconds=self.now))
        self.t.transition('listening')
    def ingest(self,unit):
        self.t.ingest(self.t.topic,report(unit))
    def test_deltas_and_per_field_expiry(self):
        self.ingest({'id':0,'humidity_raw':'27','temp':'34.3'})
        self.now=250
        self.ingest({'id':0,'temp':'35'})
        self.now=301
        self.assertEqual({k:self.t.snapshot()[k] for k in ('status','humidity_percent','temperature_c')},{'status':'live','humidity_percent':None,'temperature_c':35})
        self.now=551
        self.assertEqual(self.t.snapshot()['status'],'stale')
    def test_retain_wrong_topic_and_disconnect(self):
        self.t.ingest(self.t.topic,report({'id':0,'humidity_raw':30}),True)
        self.t.ingest('device/WRONG/report',report({'id':0,'humidity_raw':30}))
        self.assertEqual(self.t.snapshot()['status'],'waiting')
        self.ingest({'id':0,'humidity_raw':30})
        self.t.transition('disconnected')
        self.assertIsNone(self.t.snapshot()['humidity_percent'])
        self.ingest({'id':0,'humidity_raw':35})
        self.t.transition('listening')
        self.assertEqual(self.t.snapshot()['status'],'waiting')
    def test_invalid_explicit_field_clears(self):
        self.ingest({'id':0,'humidity_raw':20,'temp':30})
        self.ingest({'id':0,'humidity_raw':255})
        self.assertEqual({k:self.t.snapshot()[k] for k in ('status','humidity_percent','temperature_c')},{'status':'live','humidity_percent':None,'temperature_c':30})
    def test_receipt_times_and_grade_expiry(self):
        self.assertIsNone(self.t.snapshot()['last_read_at'])
        self.ingest({'id':0,'humidity_raw':32,'humidity':3,'temp':27.4})
        first=self.base.isoformat()
        self.assertEqual(self.t.snapshot()['humidity_grade'],'C')
        self.assertEqual(self.t.snapshot()['last_read_at'],first)
        self.now=50
        self.ingest({'id':0,'temp':28})
        second=(self.base+timedelta(seconds=50)).isoformat()
        s=self.t.snapshot()
        self.assertEqual(s['field_read_at'],{'humidity_percent':first,'humidity_grade':first,'temperature_c':second})
        self.assertEqual(s['last_read_at'],second)
        self.now=60
        self.ingest({'id':0,'humidity_raw':255})
        self.assertEqual(self.t.snapshot()['last_read_at'],second)
        self.now=301
        self.assertIsNone(self.t.snapshot()['humidity_grade'])
        self.assertEqual(self.t.snapshot()['temperature_c'],28)
        self.t.transition('disconnected')
        self.assertEqual(self.t.snapshot()['last_read_at'],second)
        self.assertIsNone(self.t.snapshot()['temperature_c'])
        self.t.transition('listening')
        self.assertEqual(self.t.snapshot()['status'],'waiting')
    def test_client_only_subscribes(self):
        mqtt=types.ModuleType('paho.mqtt.client')
        mqtt.Client=Mock()
        mqtt.CallbackAPIVersion=types.SimpleNamespace(VERSION2=2)
        mqtt.MQTTv311=4
        parent=types.ModuleType('paho'); sub=types.ModuleType('paho.mqtt')
        parent.mqtt=sub; sub.client=mqtt
        client=mqtt.Client.return_value
        client.subscribe.return_value=(0,1)
        with patch.dict(sys.modules,{'paho':parent,'paho.mqtt':sub,'paho.mqtt.client':mqtt}):
            self.t.start()
        context=client.tls_set_context.call_args.args[0]
        self.assertEqual(context.verify_mode,ssl.CERT_REQUIRED)
        client.connect_async.assert_called_once_with('192.168.1.20',8883,keepalive=60)
        good=types.SimpleNamespace(is_failure=False)
        self.t._on_connect(client,None,None,good,None)
        client.subscribe.assert_called_once_with('device/TESTSERIAL01/report',qos=0)
        self.t._on_subscribe(client,None,1,[good],None)
        self.ingest({'id':0,'humidity_raw':27})
        self.assertEqual(self.t.snapshot()['humidity_percent'],27)
        client.publish.assert_not_called()
        failed=types.SimpleNamespace(is_failure=True)
        self.t._on_disconnect(client,None,None,good,None)
        self.assertEqual(self.t.snapshot()['status'],'disconnected')
        self.t._on_connect(client,None,None,failed,None)
        self.assertEqual(self.t.snapshot()['status'],'connection_rejected')
        self.t._on_connect(client,None,None,good,None)
        self.t._on_subscribe(client,None,1,[failed],None)
        self.assertEqual(self.t.snapshot()['status'],'subscription_rejected')
        client.publish.assert_not_called()
        self.t.stop()
        client.disconnect.assert_called_once()
        client.loop_stop.assert_called_once()
        self.assertEqual(self.t.snapshot()['status'],'disconnected')

class InitialStatusRequest(unittest.TestCase):
    def setUp(self):
        self.good=types.SimpleNamespace(is_failure=False)
        self.bad=types.SimpleNamespace(is_failure=True)
        self.client=Mock()
        self.client.subscribe.return_value=(0,1)
        self.client.publish.return_value=types.SimpleNamespace(rc=0)
        self.t=Telemetry(Config.from_env({**ENV,'AMS_AUTO_READ_ON_START':'true'}))

    def subscribed(self):
        self.t._on_connect(self.client,None,None,self.good,None)
        self.t._on_subscribe(self.client,None,1,[self.good],None)

    def test_only_one_fixed_request_after_successful_subscription(self):
        self.t._on_connect(self.client,None,None,self.bad,None)
        self.client.publish.assert_not_called()
        self.t._on_connect(self.client,None,None,self.good,None)
        self.client.publish.assert_not_called()
        self.t._on_subscribe(self.client,None,1,[self.bad],None)
        self.client.publish.assert_not_called()
        self.subscribed()
        args, kwargs=self.client.publish.call_args
        self.assertEqual(args[0],'device/TESTSERIAL01/request')
        self.assertEqual(json.loads(args[1]),{'pushing':{'sequence_id':'0','command':'pushall'}})
        self.assertEqual(kwargs,{'qos':0,'retain':False})
        self.assertEqual(self.t.printer_snapshot()['admission'],'manual')
        self.t._on_disconnect(self.client,None,None,self.good,None)
        self.subscribed()
        self.client.publish.assert_called_once()
        self.assertEqual(self.t.snapshot()['status'],'waiting')

    def test_request_never_authorizes_until_fresh_quiescent_report(self):
        self.now=100
        self.t=Telemetry(self.t.config,clock=lambda:self.now)
        self.subscribed()
        self.t.ingest(self.t.topic,report({'id':0,'humidity_raw':30}))
        self.assertEqual(self.t.printer_snapshot()['admission'],'manual')
        state={'gcode_state':'IDLE','mc_print_stage':1,'ams_status':0}
        self.t.ingest(self.t.topic,json.dumps({'print':state}).encode(),retained=True)
        self.assertEqual(self.t.printer_snapshot()['admission'],'manual')
        self.t.ingest(self.t.topic,json.dumps({'print':{**state,'gcode_state':'RUNNING'}}).encode())
        self.assertEqual(self.t.printer_snapshot()['admission'],'blocked')
        self.t.ingest(self.t.topic,json.dumps({'print':state}).encode())
        self.assertEqual(self.t.printer_snapshot()['admission'],'auto')
        self.now+=91
        self.assertEqual(self.t.printer_snapshot()['admission'],'manual')
        self.client.publish.assert_called_once()

    def test_unverified_or_explicitly_passive_never_publishes(self):
        for settings in ({'AMS_MQTT_TLS_VERIFY':'false'}, {'AMS_MQTT_REQUEST_STATUS_ON_START':'false'}):
            with self.subTest(settings=settings):
                self.t=Telemetry(Config.from_env({**ENV,'AMS_AUTO_READ_ON_START':'true',**settings}))
                self.subscribed()
                self.client.publish.assert_not_called()
                self.assertEqual(self.t.printer_snapshot()['admission'],'manual')

    def test_status_query_failure_leaves_passive_monitoring_and_no_retry(self):
        for failure in ('return_code','exception'):
            with self.subTest(failure=failure):
                self.t=Telemetry(Config.from_env({**ENV,'AMS_AUTO_READ_ON_START':'true'}))
                self.client.reset_mock()
                self.client.publish.return_value=types.SimpleNamespace(rc=4)
                self.client.publish.side_effect=OSError('private remote error') if failure=='exception' else None
                self.subscribed()
                self.t._on_disconnect(self.client,None,None,self.good,None)
                self.subscribed()
                self.client.publish.assert_called_once()
                self.assertEqual(self.t.snapshot()['status'],'waiting')

if __name__=='__main__': unittest.main()
