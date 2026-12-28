import base64,json,os,tempfile,threading,time,unittest,urllib.request,urllib.error
from pathlib import Path
from unittest.mock import Mock,patch
from http.server import ThreadingHTTPServer
from ams_touch.web import WebState,handler_for
from ams_touch.operations import operation_lock
from ams_touch.catalog import save_catalog
from ams_touch.assign import UnverifiedWrite,PendingSettingsError,assign_slot

class Web(unittest.TestCase):
    def setUp(self):
        guard=patch('ams_touch.web.preflight'); self.guard_mock=guard.start(); self.addCleanup(guard.stop)
        activity=patch('ams_touch.web.inspect_activity',return_value={'state':'unknown'}); activity.start(); self.addCleanup(activity.stop)
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.factory=Mock(); self.state=WebState(self.tmp.name,self.factory)
        save_catalog(self.state.catalog,{'last_sync':'2026-01-01T00:00:00+00:00','manufacturers':{'INLAND':['INLAND PLA White']}})
        self.slot={'slot':'A1','profile':'INLAND PLA White','color':'#FFFFFFFF','similarity':.99}
        self.state.slots=[self.slot]
        self.payload={'action':'assign','confirmed':True,'slot':'A1','manufacturer':'INLAND','profile':'INLAND PLA White','color':'#F0F0F0','expected':{'profile':self.slot['profile'],'color':self.slot['color']},'remember':True}
    def wait(self):
        for _ in range(200):
            s=self.state.snapshot()
            if s['job']['state']!='running':return s
            time.sleep(.01)
        self.fail('job did not finish')
    def test_viewport_error_preflight_is_specific_and_never_assigns(self):
        from ams_touch.vision import AMSViewportError
        self.guard_mock.side_effect=AMSViewportError('remote diagnostic')
        with patch('ams_touch.web.assign_slot') as assign:
            self.state.start(dict(self.payload))
            result=self.wait()
            assign.assert_not_called()
        self.assertEqual(result['job']['state'],'error')
        self.assertIn('AMS viewport',result['job']['message'])
        self.assertNotIn('remote diagnostic',result['job']['message'])
        self.assertEqual(result['slots'],[])
    def test_temperature_unit_snapshot(self):
        telemetry=Mock()
        telemetry.snapshot.return_value={'temperature_c':27.6,'status':'live'}
        for unit in ('C','F'):
            with patch.dict(os.environ,{'AMS_TEMPERATURE_UNIT':unit}):
                state=WebState(self.tmp.name,self.factory,telemetry=telemetry)
                self.assertEqual(state.snapshot()['temperature_unit'],unit)
                self.assertEqual(state.snapshot()['telemetry']['temperature_c'],27.6)
    def test_unwritable_data_blocks_operations_before_gui(self):
        with patch('ams_touch.web.data_problem',return_value='data_unwritable'):
            state=WebState(self.tmp.name,self.factory)
            self.assertIn('10001:10001',state.snapshot()['data_diagnostic'])
            self.assertIsNone(state.begin_startup_read())
            with self.assertRaisesRegex(ValueError,'Appdata is not writable'):
                state.start({'action':'refresh','confirmed':True})
            self.factory.assert_not_called()
    def test_pelorus_diagnostic_not_generic_catalog_failure(self):
        from ams_touch.diagnostics import SetupError
        self.factory.side_effect=SetupError('pelorus_authentication')
        self.state.start({'action':'refresh','confirmed':True})
        result=self.wait()
        self.assertEqual(result['job']['state'],'error')
        self.assertIn('CONTAINER CUSTOM_USER',result['job']['message'])
        self.assertNotIn('Catalog refresh failed',result['job']['message'])
    def test_reject_missing_confirm(self):
        with self.assertRaises(ValueError): self.state.start({'action':'read'})
        self.factory.assert_not_called()
    def test_auto_and_manual_admission(self):
        from ams_touch.telemetry import Config,Telemetry
        t=Telemetry(Config('192.168.1.20','TESTSERIAL01','secret'))
        t.transition('listening');self.state.telemetry=t
        def ingest(report):
            t.ingest(t.topic,json.dumps({'print':report}).encode())
        with self.assertRaises(ValueError): self.state.require_available({'idle_mode':'auto'})
        ingest({'gcode_state':'IDLE','mc_print_stage':'1','ams_status':0})
        self.state.require_available({'idle_mode':'auto'})
        ingest({'gcode_state':'PREPARE'})
        for mode in ('auto','manual'):
            with self.assertRaises(ValueError): self.state.start({'action':'read','confirmed':True,'idle_mode':mode})
        self.factory.assert_not_called()
        t.transition('disconnected')
        with self.assertRaises(ValueError): self.state.require_available({'idle_mode':'auto'})
        self.state.require_available({'idle_mode':'manual'})

    @patch('ams_touch.web.assign_slot')
    def test_commit_recheck_rejects_new_print(self,assign):
        from ams_touch.telemetry import Config,Telemetry
        t=Telemetry(Config('192.168.1.20','TESTSERIAL01','secret'))
        t.transition('listening');self.state.telemetry=t
        t.ingest(t.topic,b'{"print":{"gcode_state":"IDLE","mc_print_stage":"1","ams_status":0}}')
        def before_commit(*args,**kwargs):
            t.ingest(t.topic,b'{"print":{"gcode_state":"RUNNING"}}')
            kwargs['before_commit']()
            self.fail('commit permitted during print')
        assign.side_effect=before_commit
        self.state.start(dict(self.payload,idle_mode='auto'))
        result=self.wait()
        self.assertEqual(result['job']['state'],'error')
        self.assertIn('busy',result['job']['message'])
        self.assertFalse(self.state.overrides.exists())

    def test_reject_stale(self):
        self.payload['expected']['color']='#000000FF'
        with self.assertRaises(ValueError): self.state.start(self.payload)
        self.factory.assert_not_called()
    def test_reject_unknown_profile(self):
        self.payload['profile']='not in catalog'
        with self.assertRaises(ValueError): self.state.start(self.payload)
    @patch('ams_touch.web.assign_slot')
    def test_verified_assign(self,assign):
        assign.return_value={'slot':'A1','profile':'INLAND PLA White','color':'#F0F0F0FF','status':'verified-readback'}
        self.state.start(self.payload); s=self.wait()
        self.assertEqual(s['job']['state'],'done'); self.assertEqual(s['slots'][0]['color'],'#F0F0F0FF')
        self.assertEqual(assign.call_args.kwargs['expected'],self.payload['expected'])
        self.assertEqual(self.state.profiles()[0]['source'],'remembered')
        history=self.state.profiles()[0]['usage']
        self.assertEqual([(r['color'],r['count']) for r in history],[('#F0F0F0',1)])
        self.state.reset_usage()
        self.assertEqual(self.state.profiles()[0]['usage'],[])
        self.assertEqual(self.state.profiles()[0]['source'],'remembered')
        self.assertEqual(self.state.slots[0]['color'],'#F0F0F0FF')

    @patch('ams_touch.web.assign_slot')
    def test_no_change_not_counted(self,assign):
        self.payload['color']='#FFFFFF'
        assign.return_value={'slot':'A1','profile':'INLAND PLA White','color':'#FFFFFFFF','status':'no-change'}
        self.state.start(self.payload)
        self.assertEqual(self.wait()['job']['state'],'done')
        self.assertEqual(self.state.profiles()[0]['usage'],[])

    @patch('ams_touch.web.assign_slot',side_effect=UnverifiedWrite('sensitive remote error'))
    def test_uncertain(self,assign):
        self.state.start(self.payload); s=self.wait()
        self.assertEqual(s['job']['state'],'error'); self.assertEqual(s['slots'],[])
        self.assertNotIn('sensitive',s['job']['message']); self.assertFalse(self.state.overrides.exists()); self.assertFalse(self.state.usage_file.exists()); assign.assert_called_once()
    @patch('ams_touch.web.assign_slot',side_effect=PendingSettingsError('sensitive remote error'))
    def test_pending_mismatch_is_explicitly_not_committed(self,assign):
        self.state.start(self.payload); s=self.wait()
        self.assertEqual(s['job']['state'],'error')
        self.assertIn('NOT committed',s['job']['message'])
        self.assertNotIn('sensitive',s['job']['message'])
        self.assertEqual(s['slots'],[])
        self.assertFalse(self.state.overrides.exists())
        assign.assert_called_once()
    def test_lock_exclusion(self):
        with operation_lock(self.tmp.name):
            self.state.start({'action':'read','confirmed':True}); s=self.wait()
            self.assertEqual(s['job']['state'],'error'); self.factory.assert_not_called()
    @patch('ams_touch.web.read_slot')
    def test_read_all(self,read):
        read.side_effect=lambda c,s:{**self.slot,'slot':s}
        self.state.start({'action':'read','confirmed':True}); s=self.wait()
        self.assertEqual([x['slot'] for x in s['slots']],['A1','A2','A3','A4'])
        self.assertEqual(s['job']['state'],'done')
    def test_http_auth_csrf_static(self):
        server=ThreadingHTTPServer(('127.0.0.1',0),handler_for(self.state,'admin','testpassword123'))
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        url='http://127.0.0.1:'+str(server.server_port)
        auth='Basic '+base64.b64encode(b'admin:testpassword123').decode()
        def get(path,headers={},data=None):
            return urllib.request.urlopen(urllib.request.Request(url+path,headers=headers,data=data),timeout=3)
        with self.assertRaises(urllib.error.HTTPError) as exc:get('/api/state')
        self.assertEqual(exc.exception.code,401)
        with get('/',{'Authorization':auth}) as r:self.assertIn(b'AMS-Touch',r.read())
        with get('/api/state',{'Authorization':auth}) as r:
            result=json.load(r)
            self.assertEqual(result['csrf'],self.state.token)
            self.assertEqual(result['telemetry'],{'status':'disabled','humidity_percent':None,'temperature_c':None,'humidity_grade':None,'last_read_at':None,'field_read_at':{}})
        for asset,marker in [('/mode.js',b'AMSChooseMode'),('/enhanced.css',b'.view-enhanced')]:
            with get(asset,{'Authorization':auth}) as r:self.assertIn(marker,r.read())
            with self.assertRaises(urllib.error.HTTPError) as exc:get(asset)
            self.assertEqual(exc.exception.code,401)
        with self.assertRaises(urllib.error.HTTPError) as exc:get('/api/operation',{'Authorization':auth,'Content-Type':'application/json'},b'{}')
        self.assertEqual(exc.exception.code,403)
        with self.assertRaises(urllib.error.HTTPError) as exc:get('/api/operation',{'Authorization':auth,'Content-Type':'application/json','X-AMS-CSRF':self.state.token},b'{}')
        self.assertEqual(exc.exception.code,400)
        headers={'Authorization':auth,'Content-Type':'application/json'}
        with self.assertRaises(urllib.error.HTTPError) as exc:get('/api/usage/reset',headers,b'{"confirmed":true}')
        self.assertEqual(exc.exception.code,403)
        headers['X-AMS-CSRF']=self.state.token
        with self.assertRaises(urllib.error.HTTPError) as exc:get('/api/usage/reset',headers,b'{}')
        self.assertEqual(exc.exception.code,400)
        with get('/api/usage/reset',headers,b'{"confirmed":true}') as r:self.assertEqual(json.load(r),{'reset':True})
        self.factory.assert_not_called()

class StaleLive(unittest.TestCase):
    @patch('ams_touch.assign.close_readback')
    @patch('ams_touch.assign.settings',return_value=({'profile':'PLA','color':'#FFFFFFFF'},''))
    @patch('ams_touch.assign.open_slot',return_value=(2,3,.98))
    def test_stale_even_if_noop(self,op,settings,close):
        client=Mock(); confirm=Mock()
        with self.assertRaisesRegex(RuntimeError,'changed since preview'):
            assign_slot(client,'A1','Generic','PLA','#FFFFFF',confirm,expected={'profile':'PLA','color':'#000000FF'})
        confirm.assert_not_called(); client.tool.assert_not_called();close.assert_called_once_with(client,3)

class Progress(unittest.TestCase):
    def test_progress_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            state=WebState(directory)
            state.job={'state':'running','message':'Starting','action':'assign'}
            state.progress('Verifying',4,6)
            self.assertEqual(state.snapshot()['job'],{'state':'running','message':'Verifying','action':'assign','step':4,'total':6})
