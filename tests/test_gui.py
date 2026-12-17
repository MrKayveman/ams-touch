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
