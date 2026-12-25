"""No stale coordinates or wrong-window clicks in fast readback."""
import unittest
from unittest.mock import Mock,patch
from ams_touch.slots import open_slot,SlotDetectionUncertain

class ReadbackDetection(unittest.TestCase):
    def setUp(self):
        self.client=Mock()
        self.desktop={'outputs':[{'rect':[0,0,1024,600]}],'windows':[{'id':2}]}
        self.snapshot=(self.desktop,2,{'A1':{'x':100,'y':200,'similarity':.99}})
        self.client.desktop.return_value=self.desktop

    @patch('ams_touch.slots.focused',return_value=True)
    @patch('ams_touch.slots.wait_material',return_value=4)
    @patch('ams_touch.slots.detect')
    def test_reuse_only_with_current_layout(self,detect,wait,focus):
        self.assertEqual(open_slot(self.client,'A1',detection=self.snapshot,expected_main=2),(2,4,.99))
        detect.assert_not_called()
        self.client.tool.assert_called_once_with('click',at=[100,200])

    @patch('ams_touch.slots.detect')
    def test_desktop_changed_no_click(self,detect):
        self.client.desktop.return_value={**self.desktop,'windows':[{'id':3}]}
        with self.assertRaises(SlotDetectionUncertain):
            open_slot(self.client,'A1',detection=self.snapshot,expected_main=2)
        detect.assert_not_called()
        self.client.tool.assert_not_called()

    @patch('ams_touch.slots.detect')
    def test_main_changed_no_click(self,detect):
        with self.assertRaisesRegex(RuntimeError,'main window changed'):
            open_slot(self.client,'A1',detection=self.snapshot,expected_main=3)
        self.client.tool.assert_not_called()

    @patch('ams_touch.slots.detect')
    def test_low_confidence_no_click(self,detect):
        self.snapshot[2]['A1']['similarity']=.89
        with self.assertRaises(SlotDetectionUncertain):
            open_slot(self.client,'A1',detection=self.snapshot,expected_main=2)
        self.client.tool.assert_not_called()
