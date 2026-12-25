"""Regression tests for internal12's optional fast paths."""
import unittest
from unittest.mock import Mock,patch
from ams_touch.assign import direct_hex_entry,select_color,assign_slot,UnverifiedWrite
from ams_touch.activity import inspect

class DirectHex(unittest.TestCase):
    @patch('ams_touch.assign.require_focus')
    def test_guarded_command(self,focus):
        c=Mock()
        c.tool.return_value={'text':'exit code 0\nstdout:\nAMS_DIRECT_HEX_OK\n'}
        direct_hex_entry(c,7,'12345','#123ABC')
        cmd=c.tool.call_args.kwargs['command']
        self.assertIn('[ "$target" = "12345" ]',cmd)
        self.assertIn("Choose colour",cmd)
        self.assertIn("xdotool type --clearmodifiers --delay 0 '#123ABC'",cmd)
        self.assertEqual(cmd.count('xdotool getwindowfocus'),5)
        self.assertEqual(focus.call_count,2)
    @patch('ams_touch.assign.require_focus')
    def test_reject_unsafe_or_failed_command(self,focus):
        c=Mock()
        for xid,color in [('1; false','#123ABC'),('1','#123;xx')]:
            with self.assertRaises(ValueError): direct_hex_entry(c,7,xid,color)
        c.tool.assert_not_called()
        c.tool.return_value={'text':'exit code 1\nstdout:\n'}
        with self.assertRaisesRegex(RuntimeError,'NOT committed'):
            direct_hex_entry(c,7,'12345','#123ABC')
        c.tool.assert_called_once()
    @patch.dict('os.environ',{'AMS_FAST_COLOR':'true','AMS_ALT_HEX':'true','AMS_ALT_SELECT':'true','AMS_DIRECT_HEX_ENTRY':'true'})
    @patch('ams_touch.assign.refclick')
    @patch('ams_touch.assign.wait_dialog',side_effect=[7,3])
    @patch('ams_touch.assign.hex_shortcut',return_value='12345')
    @patch('ams_touch.assign.select_shortcut')
    @patch('ams_touch.assign.direct_hex_entry')
    def test_opt_in(self,direct,select,hexkey,wait,click):
        c=Mock()
        select_color(c,2,3,'#123ABC','label "Color"\nlabel "(#F0F0F0FF)"\n[e9] icon')
        direct.assert_called_once_with(c,7,'12345','#123ABC')
        select.assert_called_once_with(c,7,'12345')
        c.tool.assert_not_called()

class Reuse(unittest.TestCase):
    def test_reuse_or_redetect(self):
        before={'outputs':[{'rect':[0,0,2048,1091]}]}
        slots={'A1':{'x':1580,'y':544}}
        detection=(before,2,slots)
        for stale in (False,True):
            with self.subTest(stale=stale):
                c=Mock(); c.desktop.side_effect=[{'changed':True} if stale else before,before]
                c.tool.return_value={'image':'AA=='}
                with patch('ams_touch.vision.detect',return_value=detection) as detect, \
                    patch('ams_touch.activity.cv2.imdecode',return_value=Mock(),create=True), \
                    patch('ams_touch.activity.cv2.IMREAD_COLOR',1,create=True), \
                    patch('ams_touch.activity.classify',return_value={'state':'running','reason':'controls'}), \
                    patch('ams_touch.activity.read_nozzle',return_value=(229,230)):
                    self.assertEqual(inspect(c,detection)['state'],'running')
                self.assertEqual(detect.call_count,int(stale))
                c.tool.assert_called_once_with('screenshot')

class AssignmentShortcut(unittest.TestCase):
    def test_mqtt_only_after_single_commit_and_close(self):
        current={'profile':'White','color':'#FFFFFFFF'}
        desired={'profile':'White','color':'#123ABCFF'}
        for outcome in ('exact','missing','mismatch','timeout','clear-fails','dialog'):
            with self.subTest(outcome=outcome):
                c=Mock(); events=[]
                with patch('ams_touch.assign.open_slot',return_value=(2,3,.98)), \
                    patch('ams_touch.assign.settings',side_effect=[(current,''),(current,''),(desired,''),(desired,'')]), \
                    patch('ams_touch.assign.select_color'), \
                    patch('ams_touch.assign.buttons',return_value=[{'bounds':{'x':10,'y':20,'w':90,'h':24}}]*3), \
                    patch('ams_touch.assign.require_material_only'), \
                    patch('ams_touch.assign.click',side_effect=lambda *a,**k:events.append('click')) as click, \
                    patch('ams_touch.assign.wait_closed',side_effect=RuntimeError('timeout') if outcome=='timeout' else lambda *a:events.append('closed')), \
                    patch('ams_touch.assign.layout',return_value=({'id':2,'focused':True},[{}] if outcome=='dialog' else [])), \
                    patch('ams_touch.assign.verify_after_commit',return_value=(2,4,.98)) as gui, \
                    patch('ams_touch.assign.close_readback'):
                    def clear():
                        events.append('clear')
                        if outcome=='clear-fails': raise RuntimeError('clear failed')
                    def verify(slot,requested):
                        events.append('verify')
                        self.assertEqual((slot,requested),('A1',desired))
                        return desired if outcome=='exact' else current if outcome=='mismatch' else None
                    args=(c,'A1','INLAND','White','#123ABC',lambda:True)
                    if outcome=='timeout':
                        with self.assertRaises(UnverifiedWrite):
                            assign_slot(*args,after_commit_click=clear,verify_committed=verify)
                        self.assertEqual(events,['click','clear'])
                        gui.assert_not_called()
                    else:
                        result=assign_slot(*args,after_commit_click=clear,verify_committed=verify)
                        self.assertEqual(events[:3],['click','clear','closed'])
                        self.assertEqual(result.get('verification_source'),'mqtt' if outcome=='exact' else None)
                        self.assertEqual(gui.call_count,int(outcome!='exact'))
                        self.assertEqual('verify' in events,outcome not in ('clear-fails','dialog'))
                    click.assert_called_once()

class LateMQTT(unittest.TestCase):
    def test_late_match_before_open_skips_gui_readback(self):
        from ams_touch.assign import verify_after_commit
        client=Mock()
        result={'slot':'A1','profile':'Target','color':'#123ABCFF','status':'verified-readback','verification_source':'mqtt'}
        with patch('ams_touch.assign.wait_for_ready',return_value=('desktop',2,{})) as ready,patch('ams_touch.assign.open_verification_slot') as op:
            self.assertEqual(verify_after_commit(client,2,'A1',mqtt_check=lambda:result),result)
            ready.assert_called_once(); op.assert_not_called()
    def test_late_missing_preserves_gui(self):
        from ams_touch.assign import verify_after_commit
        client=Mock()
        with patch('ams_touch.assign.wait_for_ready',return_value=('desktop',2,{})),patch('ams_touch.assign.open_verification_slot',return_value=(2,3,{})) as op:
            self.assertEqual(verify_after_commit(client,2,'A1',mqtt_check=lambda:None),(2,3,{}))
            op.assert_called_once()

    @patch.dict('os.environ',{'AMS_MQTT_VERIFY_DURING_READBACK':'true'})
    def test_assignment_late_mqtt_match_single_commit(self):
        from ams_touch.assign import assign_slot
        current={'profile':'White','color':'#FFFFFFFF'}
        desired={'profile':'White','color':'#123ABCFF'}
        c=Mock(); clear=Mock(); verify=Mock(side_effect=[None,desired])
        with patch('ams_touch.assign.open_slot',return_value=(2,3,.98)), \
            patch('ams_touch.assign.settings',side_effect=[(current,''),(current,''),(desired,'')]), \
            patch('ams_touch.assign.select_color'), \
            patch('ams_touch.assign.buttons',return_value=[{'bounds':{'x':10,'y':20,'w':90,'h':24}}]*3), \
            patch('ams_touch.assign.require_material_only'), \
            patch('ams_touch.assign.click') as click, \
            patch('ams_touch.assign.wait_closed'), \
            patch('ams_touch.assign.layout',return_value=({'id':2,'focused':True},[])), \
            patch('ams_touch.assign.wait_for_ready',return_value=('desktop',2,{})), \
            patch('ams_touch.assign.open_verification_slot') as op, \
            patch('ams_touch.assign.close_readback') as close:
            result=assign_slot(c,'A1','INLAND','White','#123ABC',lambda:True,
                               after_commit_click=clear,verify_committed=verify)
        self.assertEqual(result['verification_source'],'mqtt')
        self.assertEqual(verify.call_count,2)
        clear.assert_called_once(); click.assert_called_once()
        op.assert_not_called(); close.assert_not_called()
