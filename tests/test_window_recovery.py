import os
import unittest
from unittest.mock import Mock,patch
from ams_touch.window_recovery import growth_target,xrandr_modes,select_mode,recover_viewport,AMSViewportError
from ams_touch.gui import ensure_device

QUERY="""Screen 0: minimum 16 x 16, current 1200 x 1968, maximum 32767 x 32767
HEADLESS-1 connected 1200x1968+0+0 (normal left inverted right x axis y axis) 1920mm x 1080mm
   1200x1968     59.97*+
   1152x864      59.96
   1600x1968     59.97
   1920x2160     59.97
"""
def geometry(maximized=True):
    return {'windows':[{'id':2,'app_id':'BambuStudio','parent':None,'focused':True,'mapped':True,'title':'Untitled','protocol':'x11','pid':436,'maximized':maximized,'frame':[0,0,1200,1968],'rect':[0,30,1200,1938]}],
            'outputs':[{'rect':[0,0,1200,1968],'workarea':[0,0,1200,1968],'scale':1.0}]}

class Recovery(unittest.TestCase):
    def setUp(self):
        self.client=Mock(); self.desktop=geometry()
        self.client.desktop.return_value=self.desktop
        self.client.tree.return_value={'tree':{'children':[
            {'role':'viewport','states':{'showing':True},'bounds':dict(x=700,y=152,w=586,h=286)},
            {'role':'viewport','states':{'showing':True},'bounds':dict(x=700,y=444,w=586,h=287)}]}}
        self.before=Mock()
        self.verify=Mock()
    def test_target_not_fixed(self):
        self.assertEqual(growth_target((1200,1968),(0,0,86,0)),(1318,1968))
        self.assertEqual(growth_target((3840,2160),(0,0,0,18)),(3840,2210))
        self.assertIsNone(growth_target((3840,2160),(1,0,0,0)))
    def test_mode_parsing_and_choice(self):
        name,modes=xrandr_modes(QUERY,(1200,1968))
        self.assertEqual(name,'HEADLESS-1')
        self.assertEqual(select_mode(modes,(1318,1968),(1200,1968)),(1600,1968,'1600x1968'))
        self.assertIsNone(xrandr_modes(QUERY,(1920,1080)))
        self.assertIsNone(xrandr_modes(QUERY+'\nDP-1 connected 1920x1080+0+0 (normal left inverted right x axis y axis)',(1200,1968)))
        self.assertIsNone(select_mode(modes,(2000,2160),(1200,1968)))
    @patch.dict(os.environ,{'AMS_GUI_AUTO_RECOVER_WINDOW':'true','AMS_GUI_AUTO_RESIZE_DISPLAY':'true'})
    @patch('ams_touch.window_recovery.wait_detection')
    def test_one_display_growth_then_fresh_verification(self,wait):
        self.client.tool.side_effect=[{'text':'exit code 0\nstdout:\n'+QUERY},
                                     {'text':'exit code 0\nstdout:\nAMS_DISPLAY_GROWN\n'}]
        wait.return_value=('fresh',2,{})
        self.assertEqual(recover_viewport(self.client,self.desktop,2,self.verify,self.before),wait.return_value)
        self.before.assert_called_once()
        self.assertIn('xrandr --output HEADLESS-1 --mode 1600x1968',self.client.tool.call_args.kwargs['command'])
        self.assertIn('xdotool getwindowpid',self.client.tool.call_args.kwargs['command'])
    @patch.dict(os.environ,{'AMS_GUI_AUTO_RECOVER_WINDOW':'true','AMS_GUI_AUTO_RESIZE_DISPLAY':'true'})
    @patch('ams_touch.window_recovery.wait_detection')
    def test_native_growth_on_headless_without_advertised_mode(self,wait):
        self.client.tool.side_effect=[{'text':'exit code 0\nstdout:\n'+QUERY.split('   1600x1968')[0]},
                                      {'text':'exit code 0\nstdout:\nAMS_DISPLAY_GROWN\n#2 is now resized\n'}]
        wait.return_value=('fresh',2,{})
        self.assertEqual(recover_viewport(self.client,self.desktop,2,self.verify,self.before),wait.return_value)
        self.before.assert_called_once()
        command=self.client.tool.call_args.kwargs['command']
        self.assertIn('selkies resize 1404x1968',command)
        self.assertIn('WAYLAND_DISPLAY',command)
        self.assertEqual(self.client.tool.call_count,2)
    @patch.dict(os.environ,{'AMS_GUI_AUTO_RECOVER_WINDOW':'true','AMS_GUI_AUTO_RESIZE_DISPLAY':'true'})
    def test_physical_output_never_writes(self):
        self.client.tool.return_value={'text':'exit code 0\nstdout:\n'+QUERY.replace('HEADLESS-1','DP-1')}
        with self.assertRaises(AMSViewportError):
            recover_viewport(self.client,self.desktop,2,self.verify,self.before)
        self.client.tool.assert_called_once_with('shell',command='xrandr --query',timeout=5)
        self.before.assert_not_called()
    @patch.dict(os.environ,{'AMS_GUI_AUTO_RECOVER_WINDOW':'true','AMS_GUI_AUTO_RESIZE_DISPLAY':'true'})
    @patch('ams_touch.window_recovery.wait_detection')
    def test_native_failure_does_not_retry(self,wait):
        self.client.tool.side_effect=[{'text':'exit code 0\nstdout:\n'+QUERY.split('   1600x1968')[0]},RuntimeError('unsupported')]
        with self.assertRaises(AMSViewportError):
            recover_viewport(self.client,self.desktop,2,self.verify,self.before)
        self.assertEqual(self.client.tool.call_count,2)
        wait.assert_not_called()
    @patch.dict(os.environ,{'AMS_GUI_AUTO_RECOVER_WINDOW':'true','AMS_GUI_AUTO_RESIZE_DISPLAY':'true'})
    @patch('ams_touch.window_recovery.wait_detection',return_value=None)
    def test_growth_requires_fresh_verification(self,wait):
        self.client.tool.side_effect=[{'text':'exit code 0\nstdout:\n'+QUERY.split('   1600x1968')[0]},
                                      {'text':'exit code 0\nstdout:\nAMS_DISPLAY_GROWN\n'}]
        with self.assertRaises(AMSViewportError):
            recover_viewport(self.client,self.desktop,2,self.verify,self.before)
        self.assertEqual(self.client.tool.call_count,2)
        wait.assert_called_once()
    @patch.dict(os.environ,{'AMS_GUI_AUTO_RECOVER_WINDOW':'true','AMS_GUI_AUTO_RESIZE_DISPLAY':'false'})
    @patch('ams_touch.window_recovery.wait_detection')
    def test_fit_unmaximized_window(self,wait):
        self.desktop=geometry(False); self.client.desktop.return_value=self.desktop
        self.client.tool.return_value={'text':'exit code 0\nstdout:\nAMS_WINDOW_FIT\n'}
        wait.return_value=('fresh',2,{})
        self.assertEqual(recover_viewport(self.client,self.desktop,2,self.verify,self.before),wait.return_value)
        self.before.assert_called_once()
        self.assertIn('windowsize "$target" 1200 1938',self.client.tool.call_args.kwargs['command'])
    @patch.dict(os.environ,{'AMS_GUI_AUTO_RECOVER_WINDOW':'true','AMS_GUI_AUTO_RESIZE_DISPLAY':'true'})
    def test_focus_loss_rejects(self):
        self.desktop['windows'][0]['focused']=False
        with self.assertRaises(AMSViewportError):
            recover_viewport(self.client,self.desktop,2,self.verify,self.before)
        self.client.tool.assert_not_called()
    @patch.dict(os.environ,{'AMS_GUI_AUTO_RECOVER_WINDOW':'true','AMS_GUI_AUTO_RESIZE_DISPLAY':'true'})
    def test_admission_change_refuses_action(self):
        self.client.tool.return_value={'text':'exit code 0\nstdout:\n'+QUERY}
        self.before.side_effect=ValueError('printer started')
        with self.assertRaises(ValueError):
            recover_viewport(self.client,self.desktop,2,self.verify,self.before)
        self.client.tool.assert_called_once_with('shell',command='xrandr --query',timeout=5)
    @patch.dict(os.environ,{'AMS_GUI_AUTO_RECOVER_WINDOW':'false','AMS_GUI_AUTO_RESIZE_DISPLAY':'false'})
    @patch('ams_touch.gui.verify_device',side_effect=AMSViewportError('bad viewport'))
    @patch('ams_touch.gui.recover_viewport')
    def test_preflight_opt_in_only(self,recover,verify):
        with self.assertRaises(AMSViewportError):
            ensure_device(self.client,self.desktop,2,before_recovery=self.before)
        recover.assert_not_called()

if __name__=='__main__':
    unittest.main()
