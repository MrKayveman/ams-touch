import unittest
from unittest.mock import Mock, patch
from ams_touch.gui import preflight, require_material_only, GUIBlocked, RETRIEVING

def win(id,title,parent=None,focused=True,app='BambuStudio'):
    return dict(id=id,title=title,parent=parent,focused=focused,mapped=True,app_id=app)
def desktop(*windows): return {'windows':list(windows),'outputs':[{'rect':[0,0,1024,600]}]}
def node(name,role='label',children=()):
    return dict(name=name,role=role,children=list(children),states={'enabled':True,'showing':True},bounds={'x':40,'y':40,'w':80,'h':25})
def tree(*nodes): return {'rect':{'x':0,'y':0,'w':200,'h':100},'tree':node('',children=nodes)}

class GUI(unittest.TestCase):
    def setUp(self):
        self.client=Mock(); self.main=win(1,'Bambu Studio'); self.clear=desktop(self.main)
        self.about=win(2,'About Bambu Studio',1)
        self.info=win(3,'Bambu Studio info',1)
        self.blocked=desktop(win(1,'Bambu Studio',focused=False),self.about)
    @patch('ams_touch.gui.verify_device')
    def test_clear(self,verify):
        self.client.desktop.return_value=self.clear; preflight(self.client)
        verify.assert_called_once_with(self.client,1); self.client.tool.assert_not_called()
    @patch('ams_touch.gui.verify_device')
    def test_close_about(self,verify):
        self.client.desktop.side_effect=[self.blocked,self.blocked,self.clear,self.clear]
        self.client.tree.return_value=tree(node('Close','push button'))
        preflight(self.client); self.client.tool.assert_called_once_with('click',at=[80,52]); verify.assert_called_once()
    @patch('ams_touch.gui.verify_device')
    def test_multiple_known(self,verify):
        d=desktop(win(1,'Bambu Studio',focused=False),self.about,win(3,'Bambu Studio info',1,False))
        d2=desktop(win(1,'Bambu Studio',focused=False),self.info)
        self.client.desktop.side_effect=[d,d,d2,d2,d2,self.clear,self.clear]
        self.client.tree.side_effect=lambda wid:tree(node('Close','push button')) if wid==2 else tree(node(RETRIEVING),node('OK','push button'))
        preflight(self.client); self.assertEqual(self.client.tool.call_count,2)
    def test_unknown_or_wrong_info_no_click(self):
        for child in (win(3,'Unsaved changes',1),self.info):
            self.client.desktop.return_value=desktop(win(1,'Bambu Studio',focused=False),self.about,child)
            self.client.tree.return_value=tree(node('Other message'),node('OK','push button'))
            with self.assertRaises(GUIBlocked): preflight(self.client)
        self.client.tool.assert_not_called()
    def test_unrecognized_button_no_click(self):
        self.client.desktop.return_value=desktop(win(1,'Bambu Studio',focused=False),self.info); self.client.tree.return_value=tree(node(RETRIEVING),node('OK'))
        with self.assertRaises(GUIBlocked): preflight(self.client)
        self.client.tool.assert_not_called()
    @patch('ams_touch.gui.verify_device')
    def test_about_without_button_uses_targeted_window_close(self,verify):
        self.client.desktop.side_effect=[self.blocked,self.blocked,self.clear,self.clear]
        self.client.tree.return_value=tree(node('Version 2.9.2'))
        self.client.tool.return_value={'text':'exit code 0\nstdout:\nAMS_ABOUT_CLOSED'}
        preflight(self.client); self.assertEqual(self.client.tool.call_args.args,('shell',))
        self.assertIn('xdotool windowclose',self.client.tool.call_args.kwargs['command'])
        verify.assert_called_once()
    @patch('ams_touch.gui.detect',side_effect=RuntimeError('wrong screen'))
    def test_wrong_screen(self,detect):
        self.client.desktop.return_value=self.clear
        with self.assertRaises(GUIBlocked): preflight(self.client)
        self.client.tool.assert_not_called()
    def test_commit_guard(self):
        m=win(4,'Materials Setting',1); root=win(1,'Bambu Studio',focused=False)
        self.client.desktop.return_value=desktop(root,m); require_material_only(self.client,1,4)
        self.client.desktop.return_value=desktop(root,m,self.about)
        with self.assertRaises(GUIBlocked): require_material_only(self.client,1,4)
        self.client.tool.assert_not_called()

class RetrievalPreflight(unittest.TestCase):
    def setUp(self):
        self.client=Mock()
        self.main=win(2,'Untitled',focused=False)
        self.info=win(85,'Bambu Studio info',2)
        self.blocked=desktop(self.main,self.info)
        self.clear=desktop(win(2,'Untitled'))
        self.client.desktop.return_value=self.blocked

    def actual_tree(self):
        # Reproduce the observed NAS accessibility geometry.
        def actual(name,role,x,y,w,h,children=()):
            n=node(name,role,children)
            n['bounds']={'x':x,'y':y,'w':w,'h':h}
            return n
        label=actual(RETRIEVING,'label',1008,908,354,19)
        text_panel=actual('','panel',1008,908,354,19,[label])
        scroll=actual('','scroll pane',1008,908,354,19,[text_panel])
        ok=actual('','panel',1292,982,58,24)
        icon=actual('','icon',924,908,64,64)
        panel=actual('','panel',889,888,491,128,[icon,ok,scroll])
        filler=actual('','filler',889,888,491,128,[panel])
        return {'rect':{'x':889,'y':888,'w':491,'h':128},
                'tree':actual('Bambu Studio info','frame',885,858,499,162,[filler])}

    @patch('ams_touch.gui.verify_device')
    def test_actual_retrieval_popup_closes(self,verify):
        self.client.tree.return_value=self.actual_tree()
        self.client.desktop.side_effect=[self.blocked,self.blocked,self.clear,self.clear]
        preflight(self.client)
        self.client.tool.assert_called_once_with('click',at=[1321,994])
        verify.assert_called_once_with(self.client,2)

    def test_ambiguous_or_disabled_or_changed_layout_no_click(self):
        for variation in ('ambiguous','disabled','extra_label','named_disabled','out_of_position'):
            with self.subTest(variation=variation):
                t=self.actual_tree()
                children=t['tree']['children'][0]['children'][0]['children']
                ok=children[1]
                if variation=='ambiguous': children.append(dict(ok))
                elif variation=='disabled': ok['states']['enabled']=False
                elif variation=='extra_label': children.append(node('Confirm changes?'))
                elif variation=='named_disabled':
                    b=node('OK','push button')
                    b['states']['enabled']=False
                    children.append(b)
                else: ok['bounds']['x']=900
                self.client.tree.return_value=t
                with self.assertRaises(GUIBlocked): preflight(self.client)
                self.client.tool.assert_not_called()

    def test_other_info_message_no_click(self):
        t=self.actual_tree()
        t['tree']['children'][0]['children'][0]['children'][2]['children'][0]['children'][0]['name']='Other message'
        self.client.tree.return_value=t
        with self.assertRaises(GUIBlocked): preflight(self.client)
        self.client.tool.assert_not_called()

    def test_desktop_changed_no_click(self):
        self.client.tree.return_value=self.actual_tree()
        self.client.desktop.side_effect=[self.blocked,self.clear]
        with self.assertRaisesRegex(GUIBlocked,'Desktop changed'): preflight(self.client)
        self.client.tool.assert_not_called()


class MaterialPreflight(unittest.TestCase):
    def setUp(self):
        self.client=Mock()
        self.material=win(4,'Materials Setting',1)
        self.main=win(1,'Bambu Studio',focused=False)
        self.blocked=desktop(self.main,self.material)
        self.clear=desktop(win(1,'Bambu Studio'))
        self.client.desktop.side_effect=[self.blocked,self.blocked,self.clear,self.clear]

    def material_tree(self, named=False):
        fields=[node('Filament'),node('Color')]
        r={'x':500,'y':200,'w':360,'h':440}
        controls=[]
        for name,x in [('Reset',550),('Confirm',645),('Close',740)]:
            n=node(name if named else '', 'push button' if named else 'panel')
            n['bounds']={'x':x,'y':595,'w':80,'h':25}
            controls.append(n)
        return {'rect':r,'tree':node('',children=fields+controls)}

    @patch('ams_touch.gui.verify_device')
    def test_close_named_material_control(self,verify):
        self.client.tree.return_value=self.material_tree(named=True)
        preflight(self.client)
        self.client.tool.assert_called_once_with('click',at=[780,607])
        verify.assert_called_once_with(self.client,1)

    @patch('ams_touch.gui.verify_device')
    def test_close_custom_material_control(self,verify):
        self.client.tree.return_value=self.material_tree()
        preflight(self.client)
        self.client.tool.assert_called_once_with('click',at=[780,607])
        verify.assert_called_once_with(self.client,1)

    def test_missing_field_refuses_close(self):
        t=self.material_tree(); t['tree']['children']=t['tree']['children'][1:]
        self.client.tree.return_value=t
        with self.assertRaises(GUIBlocked): preflight(self.client)
        self.client.tool.assert_not_called()

    def test_missing_or_disabled_close_no_click(self):
        for named in (False,True):
            with self.subTest(named=named):
                self.client.desktop.side_effect=None; self.client.desktop.return_value=self.blocked
                t=self.material_tree(named); t['tree']['children'][-1]['states']['enabled']=False
                self.client.tree.return_value=t
                with self.assertRaises(GUIBlocked): preflight(self.client)
        self.client.tool.assert_not_called()

    def test_ambiguous_button_layout_no_click(self):
        self.client.desktop.side_effect=None; self.client.desktop.return_value=self.blocked
        t=self.material_tree()
        t['tree']['children'][-1]['bounds']['x']=650 # overlaps Confirm
        self.client.tree.return_value=t
        with self.assertRaises(GUIBlocked): preflight(self.client)
        self.client.tool.assert_not_called()

    def test_nested_unknown_dialog_no_click(self):
        self.client.desktop.side_effect=None
        self.client.desktop.return_value=desktop(self.main,self.material,win(5,'Select Filament',4))
        self.client.tree.return_value=self.material_tree()
        with self.assertRaises(GUIBlocked): preflight(self.client)
        self.client.tool.assert_not_called()

    def test_desktop_change_before_click_no_action(self):
        self.client.desktop.side_effect=[self.blocked,self.clear]
        self.client.tree.return_value=self.material_tree()
        with self.assertRaises(GUIBlocked): preflight(self.client)
        self.client.tool.assert_not_called()

    @patch('ams_touch.gui.verify_device')
    def test_close_must_disappear_before_device_check(self,verify):
        self.client.desktop.side_effect=None; self.client.desktop.return_value=self.blocked
        self.client.tree.return_value=self.material_tree()
        clock=[0]
        with patch('ams_touch.gui.time.monotonic',side_effect=lambda:clock[0]), \
             patch('ams_touch.gui.time.sleep',side_effect=lambda n:clock.__setitem__(0,clock[0]+n)):
            with self.assertRaisesRegex(GUIBlocked,'Dialog did not close'): preflight(self.client)
        self.client.tool.assert_called_once_with('click',at=[780,607])
        verify.assert_not_called()

class Readiness(unittest.TestCase):
    def setUp(self):
        self.client=Mock(); self.clear=desktop(win(1,'Bambu Studio'))
        self.blocked=desktop(win(1,'Bambu Studio',focused=False),win(2,'Confirm',1))
        self.clock=0
        for name,fn in [('monotonic',lambda:self.clock),('sleep',lambda n:setattr(self,'clock',self.clock+n))]:
            p=patch('ams_touch.gui.time.'+name,side_effect=fn); p.start(); self.addCleanup(p.stop)
    @patch('ams_touch.gui.verify_device')
    def test_delayed_close_then_stable(self,verify):
        from ams_touch.gui import wait_for_ready
        self.client.desktop.side_effect=lambda:self.blocked if self.clock<2 else self.clear
        verify.return_value=(self.clear,1,{})
        self.assertEqual(wait_for_ready(self.client,1),verify.return_value)
        self.assertGreaterEqual(self.clock,5); verify.assert_called_once_with(self.client,1)
        self.client.tool.assert_not_called()
    @patch('ams_touch.gui.verify_device')
    def test_fast_settle_returns_fresh_detection(self,verify):
        from ams_touch.gui import wait_for_ready
        self.client.desktop.return_value=self.clear
        verify.return_value=(self.clear,1,{})
        result=wait_for_ready(self.client,1,stable_seconds=1.5)
        self.assertEqual(result,verify.return_value)
        self.assertEqual(self.clock,1.5)
        self.client.tool.assert_not_called()

    @patch('ams_touch.gui.verify_device')
    def test_changed_detection_is_not_returned(self,verify):
        from ams_touch.gui import wait_for_ready
        self.client.desktop.return_value=self.clear
        verify.side_effect=[(self.blocked,1,{}),(self.clear,1,{})]
        self.assertEqual(wait_for_ready(self.client,1,stable_seconds=1.5), (self.clear,1,{}))
        self.assertEqual(verify.call_count,2)
        self.assertGreaterEqual(self.clock,3)
        self.client.tool.assert_not_called()

    @patch('ams_touch.gui.verify_device')
    def test_timeout_no_actions(self,verify):
        from ams_touch.gui import wait_for_ready
        self.client.desktop.return_value=self.blocked
        with self.assertRaises(GUIBlocked): wait_for_ready(self.client,1,timeout=1)
        verify.assert_not_called(); self.client.tool.assert_not_called()
    def test_exact_retrieval_after_open(self):
        from ams_touch.slots import wait_material
        from ams_touch.gui import PrinterInfoPending
        self.client.desktop.return_value=desktop(win(1,'Bambu Studio',focused=False),win(3,'Bambu Studio info'))
        self.client.tree.return_value=tree(node(RETRIEVING),node('OK','push button'))
        with self.assertRaises(PrinterInfoPending): wait_material(self.client,1)
        self.client.tool.assert_not_called()
    def test_unrelated_info_not_retryable(self):
        from ams_touch.slots import wait_material
        self.client.desktop.return_value=desktop(win(1,'Bambu Studio',focused=False),win(3,'Bambu Studio info'))
        self.client.tree.return_value=tree(node('Other message'),node('OK','push button'))
        with self.assertRaisesRegex(RuntimeError,'Expected Materials Setting'): wait_material(self.client,1)
        self.client.tool.assert_not_called()

class DeviceNavigation(unittest.TestCase):
    def setUp(self):
        self.client=Mock()
        self.clear=desktop(win(1,'Bambu Studio'))
        self.blocked=desktop(win(1,'Bambu Studio',focused=False),win(8,'Unsaved changes',1))
        self.client.desktop.return_value=self.clear
        self.clock=0
        for name,fn in [('monotonic',lambda:self.clock),('sleep',lambda n:setattr(self,'clock',self.clock+n))]:
            p=patch('ams_touch.gui.time.'+name,side_effect=fn); p.start(); self.addCleanup(p.stop)

    @patch('ams_touch.gui.locate_device_tab',return_value=[390,48])
    @patch('ams_touch.gui.verify_device',side_effect=[GUIBlocked('Prepare'),GUIBlocked('Loading'),None])
    def test_switch_once_and_wait_until_verified(self,verify,locate):
        preflight(self.client)
        self.client.tool.assert_called_once_with('click',at=[390,48])
        self.assertEqual(verify.call_count,3)
        self.assertGreaterEqual(self.clock,.5)
        locate.assert_called_once_with(self.client,self.clear,1)

    @patch('ams_touch.gui.locate_device_tab',return_value=None)
    @patch('ams_touch.gui.verify_device',side_effect=GUIBlocked('Unknown page'))
    def test_no_recognized_tab(self,verify,locate):
        with self.assertRaises(GUIBlocked): preflight(self.client)
        self.client.tool.assert_not_called()

    @patch('ams_touch.gui.locate_device_tab',return_value=[390,48])
    @patch('ams_touch.gui.verify_device',side_effect=GUIBlocked('Prepare'))
    def test_focus_change_before_click(self,verify,locate):
        self.client.desktop.side_effect=[self.clear,self.clear,self.blocked]
        with self.assertRaises(GUIBlocked): preflight(self.client)
        self.client.tool.assert_not_called()

    @patch('ams_touch.gui.locate_device_tab',return_value=[390,48])
    @patch('ams_touch.gui.verify_device',side_effect=GUIBlocked('Prepare'))
    def test_modal_after_click_blocks(self,verify,locate):
        self.client.desktop.side_effect=[self.clear,self.clear,self.clear,self.blocked]
        with self.assertRaises(GUIBlocked): preflight(self.client)
        self.client.tool.assert_called_once_with('click',at=[390,48])
        verify.assert_called_once()

    @patch('ams_touch.gui.locate_device_tab',return_value=[390,48])
    @patch('ams_touch.gui.verify_device',side_effect=GUIBlocked('Not ready'))
    def test_timeout_never_reclicks(self,verify,locate):
        with self.assertRaisesRegex(GUIBlocked,'did not become ready'): preflight(self.client)
        self.client.tool.assert_called_once_with('click',at=[390,48])
        self.assertGreaterEqual(self.clock,15)

    @patch('ams_touch.gui.locate_device_tab',return_value=[390,48])
    @patch('ams_touch.gui.verify_device',side_effect=GUIBlocked('Prepare'))
    def test_transport_failure_never_reclicks(self,verify,locate):
        self.client.tool.side_effect=RuntimeError('Connection lost')
        with self.assertRaisesRegex(RuntimeError,'Connection lost'): preflight(self.client)
        self.client.tool.assert_called_once_with('click',at=[390,48])

    @patch('ams_touch.gui.locate_device_tab')
    @patch('ams_touch.gui.verify_device')
    def test_ready_does_not_locate_or_click(self,verify,locate):
        preflight(self.client)
        locate.assert_not_called()
        self.client.tool.assert_not_called()
