import unittest
from unittest.mock import Mock, patch, call
from ams_touch.assign import batch_tabs, select_color

class FastColor(unittest.TestCase):
    @patch('ams_touch.assign.require_focus')
    def test_batch_success(self, focus):
        c=Mock(); c.tool.return_value={'failed':False,'text':'exit code 0\nstdout:\nAMS_TABS_OK 12345\n'}
        self.assertEqual(batch_tabs(c,7,9),'12345')
        self.assertEqual(c.tool.call_count,1)
        self.assertEqual(focus.call_args_list,[call(c,7),call(c,7)])
        cmd=c.tool.call_args.kwargs['command']; self.assertIn('Choose colour',cmd); self.assertIn('-lt 9',cmd); self.assertIn('getwindowfocus',cmd)
    @patch('ams_touch.assign.require_focus')
    def test_failed_shell_no_retry(self,focus):
        c=Mock(); c.tool.return_value={'failed':False,'text':'exit code 1\nstdout:\n'}
        with self.assertRaisesRegex(RuntimeError,'NOT committed'): batch_tabs(c,7,22,'12345')
        c.tool.assert_called_once()
    @patch('ams_touch.assign.require_focus')
    def test_xid_mismatch(self,focus):
        c=Mock(); c.tool.return_value={'failed':False,'text':'exit code 0\nstdout:\nAMS_TABS_OK 67890\n'}
        with self.assertRaises(RuntimeError): batch_tabs(c,7,22,'12345')
        self.assertIn('[ "$target" = "12345" ]',c.tool.call_args.kwargs['command'])
    def test_reject_bad_arguments(self):
        c=Mock()
        for count,xid in [(8,None),(9,'1; echo bad')]:
            with self.assertRaises(ValueError): batch_tabs(c,7,count,xid)
        c.tool.assert_not_called()
    @patch.dict('os.environ',{'AMS_FAST_COLOR':'true','AMS_ALT_HEX':'false','AMS_ALT_SELECT':'false','AMS_DIRECT_HEX_ENTRY':'false'})
    @patch('ams_touch.assign.require_focus')
    @patch('ams_touch.assign.refclick')
    @patch('ams_touch.assign.wait_dialog',side_effect=[7,3])
    @patch('ams_touch.assign.batch_tabs',return_value='12345')
    def test_fast_sequence(self,batch,wait,click,focus):
        c=Mock(); select_color(c,2,3,'#FFFFFF','label "Color"\nlabel "(#F0F0F0FF)"\n[e9] icon')
        self.assertEqual(batch.call_args_list,[call(c,7,9),call(c,7,22,'12345')])
        self.assertEqual(c.tool.call_args_list,[call('type',text='#FFFFFF',replace=True,enter=True),call('key',keys='space')])
    @patch.dict('os.environ',{'AMS_FAST_COLOR':'true','AMS_ALT_HEX':'false','AMS_ALT_SELECT':'false','AMS_DIRECT_HEX_ENTRY':'false'})
    @patch('ams_touch.assign.require_focus')
    @patch('ams_touch.assign.refclick')
    @patch('ams_touch.assign.wait_dialog',return_value=7)
    @patch('ams_touch.assign.batch_tabs',side_effect=RuntimeError('lost focus'))
    def test_no_fallback_after_failure(self,batch,wait,click,focus):
        c=Mock()
        with self.assertRaises(RuntimeError): select_color(c,2,3,'#FFFFFF','label "Color"\nlabel "(#F0F0F0FF)"\n[e9] icon')
        c.tool.assert_not_called(); batch.assert_called_once()
    @patch.dict('os.environ',{'AMS_FAST_COLOR':'false'})
    @patch('ams_touch.assign.require_focus')
    @patch('ams_touch.assign.refclick')
    @patch('ams_touch.assign.wait_dialog',side_effect=[7,3])
    @patch('ams_touch.assign.batch_tabs')
    def test_standard_sequence(self,batch,wait,click,focus):
        c=Mock(); select_color(c,2,3,'#FFFFFF','label "Color"\nlabel "(#F0F0F0FF)"\n[e9] icon')
        batch.assert_not_called()
        self.assertEqual(c.tool.call_args_list.count(call('key',keys='Tab')),31)

    @patch.dict('os.environ',{'AMS_QUICK_TABS':'true'})
    @patch('ams_touch.assign.require_focus')
    def test_quick_pacing_preserves_focus_checks(self,focus):
        c=Mock(); c.tool.return_value={'failed':False,'text':'exit code 0\nstdout:\nAMS_TABS_OK 12345\n'}
        self.assertEqual(batch_tabs(c,7,22,'12345'),'12345')
        cmd=c.tool.call_args.kwargs['command']
        self.assertIn('xdotool key --delay 10 Tab; sleep 0.02',cmd)
        self.assertIn('[ "$target" = "12345" ]',cmd)
        self.assertIn('[ "$(xdotool getwindowfocus)" = "$target" ]',cmd)
        self.assertEqual(focus.call_args_list,[call(c,7),call(c,7)])

    @patch.dict('os.environ',{'AMS_QUICK_TABS':'false'})
    @patch('ams_touch.assign.require_focus')
    def test_default_pacing_unchanged(self,focus):
        c=Mock(); c.tool.return_value={'failed':False,'text':'exit code 0\nstdout:\nAMS_TABS_OK 12345\n'}
        batch_tabs(c,7,9)
        self.assertIn('xdotool key --delay 30 Tab; sleep 0.05',c.tool.call_args.kwargs['command'])

    @patch.dict('os.environ',{'AMS_FAST_COLOR':'true','AMS_ALT_SELECT':'true','AMS_ALT_HEX':'false','AMS_DIRECT_HEX_ENTRY':'false'})
    @patch('ams_touch.assign.require_focus')
    @patch('ams_touch.assign.refclick')
    @patch('ams_touch.assign.wait_dialog',side_effect=[7,3])
    @patch('ams_touch.assign.batch_tabs',return_value='12345')
    @patch('ams_touch.assign.select_shortcut')
    def test_alt_sequence(self,shortcut,batch,wait,click,focus):
        c=Mock(); select_color(c,2,3,'#FFFFFF','label "Color"\nlabel "(#F0F0F0FF)"\n[e9] icon')
        batch.assert_called_once_with(c,7,9)
        shortcut.assert_called_once_with(c,7,'12345')
        c.tool.assert_called_once_with('type',text='#FFFFFF',replace=True,enter=True)
        self.assertEqual(wait.call_args_list,[call(c,'Choose colour',3),call(c,'Materials Setting',2)])

    @patch('ams_touch.assign.require_focus')
    def test_alt_shell_guard(self,focus):
        from ams_touch.assign import select_shortcut
        c=Mock(); c.tool.return_value={'failed':False,'text':'exit code 0\nstdout:\nAMS_SELECT_OK\n'}
        select_shortcut(c,7,'12345')
        cmd=c.tool.call_args.kwargs['command']
        self.assertIn('[ "$target" = "12345" ]',cmd)
        self.assertIn('Choose colour',cmd)
        self.assertIn('xdotool key --delay 10 alt+s',cmd)
        focus.assert_called_once_with(c,7)

    @patch('ams_touch.assign.require_focus')
    def test_alt_shell_failure(self,focus):
        from ams_touch.assign import select_shortcut
        c=Mock(); c.tool.return_value={'failed':False,'text':'exit code 1\nstdout:\n'}
        with self.assertRaisesRegex(RuntimeError,'NOT committed'): select_shortcut(c,7,'12345')
        c.tool.assert_called_once()
        with self.assertRaises(ValueError): select_shortcut(c,7,'1; echo bad')
        c.tool.assert_called_once()

    @patch.dict('os.environ',{'AMS_FAST_COLOR':'true','AMS_ALT_SELECT':'true','AMS_ALT_HEX':'false','AMS_DIRECT_HEX_ENTRY':'false'})
    @patch('ams_touch.assign.require_focus')
    @patch('ams_touch.assign.refclick')
    @patch('ams_touch.assign.wait_dialog',side_effect=[7,RuntimeError('Expected dialog')])
    @patch('ams_touch.assign.batch_tabs',return_value='12345')
    @patch('ams_touch.assign.select_shortcut')
    def test_alt_no_fallback_on_dialog_timeout(self,shortcut,batch,wait,click,focus):
        c=Mock()
        with self.assertRaises(RuntimeError): select_color(c,2,3,'#FFFFFF','label "Color"\nlabel "(#F0F0F0FF)"\n[e9] icon')
        batch.assert_called_once_with(c,7,9)
        shortcut.assert_called_once()
        c.tool.assert_called_once_with('type',text='#FFFFFF',replace=True,enter=True)

    @patch.dict('os.environ',{'AMS_FAST_COLOR':'true','AMS_ALT_SELECT':'true','AMS_ALT_HEX':'true','AMS_DIRECT_HEX_ENTRY':'false'})
    @patch('ams_touch.assign.require_focus')
    @patch('ams_touch.assign.refclick')
    @patch('ams_touch.assign.wait_dialog',side_effect=[7,3])
    @patch('ams_touch.assign.batch_tabs')
    @patch('ams_touch.assign.hex_shortcut',return_value='12345')
    @patch('ams_touch.assign.select_shortcut')
    def test_both_shortcuts(self,select,hexkey,batch,wait,click,focus):
        c=Mock(); select_color(c,2,3,'#FFFFFF','label "Color"\nlabel "(#F0F0F0FF)"\n[e9] icon')
        batch.assert_not_called(); hexkey.assert_called_once_with(c,7); select.assert_called_once_with(c,7,'12345')
        c.tool.assert_called_once_with('type',text='#FFFFFF',replace=True,enter=True)

    @patch('ams_touch.assign.require_focus')
    def test_hex_shortcut_guard(self,focus):
        from ams_touch.assign import hex_shortcut
        c=Mock(); c.tool.return_value={'failed':False,'text':'exit code 0\nstdout:\nAMS_HEX_OK 12345\n'}
        self.assertEqual(hex_shortcut(c,7),'12345')
        cmd=c.tool.call_args.kwargs['command']; self.assertIn('alt+n',cmd); self.assertIn('Choose colour',cmd)
        self.assertEqual(focus.call_args_list,[call(c,7),call(c,7)])

    @patch('ams_touch.assign.require_focus')
    def test_hex_shortcut_failure(self,focus):
        from ams_touch.assign import hex_shortcut
        c=Mock(); c.tool.return_value={'failed':False,'text':'exit code 1\nstdout:\n'}
        with self.assertRaisesRegex(RuntimeError,'NOT committed'): hex_shortcut(c,7)
        c.tool.assert_called_once()

    @patch.dict('os.environ',{'AMS_FAST_COLOR':'true','AMS_ALT_SELECT':'false','AMS_ALT_HEX':'true'})
    def test_hex_requires_select(self):
        c=Mock()
        with self.assertRaises(ValueError): select_color(c,2,3,'#FFFFFF','')
        c.tool.assert_not_called()
