import unittest
from unittest.mock import Mock,patch
import numpy as np
import cv2
from ams_touch.activity import classify,inspect

class Activity(unittest.TestCase):
    def screen(self,scale=1):
        return np.full((600*scale,1000*scale,3),45,dtype=np.uint8)
    def controls(self,kind,scale=1):
        im=self.screen(scale); x,y,h=470*scale,520*scale,20*scale
        if kind=='pause':
            im[y:y+h,x:x+4*scale]=(0,111,255); im[y:y+h,x+16*scale:x+h]=(0,111,255)
        elif kind=='resume':
            cv2.fillConvexPoly(im,np.array([[x,y],[x+h,y+h//2],[x,y+h-1]]),(66,174,0))
        else:
            im[y:y+h,x:x+4*scale]=206; im[y:y+h,x+16*scale:x+h]=206
        im[y:y+h,x+40*scale:x+60*scale]=(27,27,208) if kind!='disabled' else 206
        return im
    def test_running_scaled(self):
        for scale in (1,2): self.assertEqual(classify(self.controls('pause',scale))['state'],'running')
    def test_paused(self): self.assertEqual(classify(self.controls('resume'))['state'],'paused')
    def test_disabled_and_missing_unknown(self):
        for im in (self.controls('disabled'),self.screen(),None): self.assertEqual(classify(im)['state'],'unknown')
    def test_stop_only_busy(self):
        im=self.controls('pause'); im[:,470:490]=45
        self.assertEqual(classify(im)['state'],'busy')
    def test_unrelated_toolbar_ignored(self):
        im=self.screen(); im[20:40,500:520]=(27,27,208)
        self.assertEqual(classify(im)['state'],'unknown')

    def test_inspect_corroborates_and_never_clicks(self):
        image=self.screen()
        desktop={'outputs':[{'rect':[0,0,2048,1091]}]}
        client=Mock()
        client.desktop.return_value=desktop
        client.tool.return_value={'image':'AA=='}
        with patch('ams_touch.vision.detect',return_value=(desktop,1,{'A1':{'x':1580,'y':544}})), \
             patch('ams_touch.activity.cv2.imdecode',return_value=image,create=True), \
             patch('ams_touch.activity.cv2.IMREAD_COLOR',1,create=True), \
             patch('ams_touch.activity.classify',return_value={'state':'running','reason':'controls'}), \
             patch('ams_touch.activity.read_nozzle',return_value=(229,230)) as ocr:
            result=inspect(client)
        self.assertEqual((result['state'],result['confidence']),('running','high'))
        client.tool.assert_called_once_with('screenshot')
        self.assertAlmostEqual(ocr.call_args.args[1][0],1580/2048)
        self.assertAlmostEqual(ocr.call_args.args[1][1],544/1091)

    def test_inspect_changed_desktop_skips_ocr(self):
        image=self.screen(); before={'outputs':[{'rect':[0,0,2048,1091]}]}
        client=Mock(); client.desktop.return_value={'changed':True}
        client.tool.return_value={'image':'AA=='}
        with patch('ams_touch.vision.detect',return_value=(before,1,{'A1':{'x':1580,'y':544}})), \
             patch('ams_touch.activity.cv2.imdecode',return_value=image,create=True), \
             patch('ams_touch.activity.cv2.IMREAD_COLOR',1,create=True), \
             patch('ams_touch.activity.read_nozzle') as ocr:
            result=inspect(client)
        self.assertEqual(result['state'],'unknown')
        self.assertIsNone(result['nozzle_current_c'])
        ocr.assert_not_called()
