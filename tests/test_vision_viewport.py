import unittest
from unittest.mock import Mock, patch
import numpy as np
from ams_touch.vision import visible_viewport, detect, AMSViewportError
from ams_touch.gui import preflight

def roi(x,y,w,h):
    return dict(x=x,y=y,w=w,h=h)

class ViewportGeometry(unittest.TestCase):
    def test_captured_overflow(self):
        self.assertEqual(visible_viewport(roi(984,444,586,287),(0,0,1554,1968),(1968,1554,3)),
                         ((984,444,1554,731),1,1,True))

    def test_landscape_portrait_4k_and_scaled(self):
        for w,h,scale in [(1024,600,1),(1920,1080,1),(3840,2160,1),(2160,3840,1),(1920,1080,2),(2560,1440,1.5)]:
            with self.subTest(w=w,h=h,scale=scale):
                r=roi(w-600,h-300,620,320)
                self.assertEqual(visible_viewport(r,(0,0,w,h),(int(h*scale),int(w*scale),3)),
                                 ((round((w-600)*scale),round((h-300)*scale),int(w*scale),int(h*scale)),scale,scale,True))

    def test_offset_and_negative_edges(self):
        self.assertEqual(visible_viewport(roi(-110,15,600,300),(-100,25,1000,600),(1200,2000,3)),
                         ((0,0,1180,580),2,2,True))

    def test_unclipped(self):
        self.assertEqual(visible_viewport(roi(10,20,100,200),(0,0,800,600),(600,800,3)),
                         ((10,20,110,220),1,1,False))

    def test_invalid_or_no_overlap(self):
        for rectangle in [roi(1000,0,20,20),roi(-21,0,20,20),roi(0,600,20,20),roi(0,0,0,10),roi(1,1,10,-1)]:
            with self.subTest(rectangle=rectangle), self.assertRaises(AMSViewportError):
                visible_viewport(rectangle,(0,0,1000,600),(600,1000,3))
        with self.assertRaises(AMSViewportError):
            visible_viewport(roi(10,10,20,20),(0,0,1000,600),(600,2000,3))

class Detection(unittest.TestCase):
    def setUp(self):
        self.client=Mock()
        self.client.desktop.return_value={'windows':[{'id':2,'app_id':'BambuStudio','parent':None,'focused':True,'mapped':True,'title':'Untitled'}],
                                           'outputs':[{'rect':[-100,25,1000,600]}]}
        self.client.tree.return_value={'tree':{'children':[
            {'role':'viewport','states':{'showing':True},'bounds':roi(-100,25,200,10)},
            {'role':'viewport','states':{'showing':True},'bounds':roi(-110,40,800,300)}], 'role':'frame'}}
        self.client.tool.return_value={'image':'AA=='}
        self.hits=[(.95,x,100,1) for x in (60,160,260,360,560)]
    @patch('ams_touch.vision.cv2')
    @patch('ams_touch.vision.match_icons')
    def test_clipped_origin_to_desktop_coordinates(self,match,cv):
        cv.imdecode.return_value=np.zeros((1200,2000,3),dtype=np.uint8)
        cv.cvtColor.side_effect=lambda image,*args:image[:,:,0]
        match.return_value=self.hits
        _,wid,slots=detect(self.client)
        self.assertEqual(wid,2)
        self.assertEqual(match.call_args.args[0].shape,(600,1580))
        self.assertEqual(slots['A1'],{'x':-70,'y':90,'similarity':.95})
        self.assertEqual(slots['External']['x'],180)
        self.client.tool.assert_called_once_with('screenshot')

    @patch('ams_touch.vision.cv2')
    @patch('ams_touch.vision.match_icons')
    def test_clipped_missing_weak_and_out_of_bounds(self,match,cv):
        cv.imdecode.return_value=np.zeros((1200,2000,3),dtype=np.uint8)
        cv.cvtColor.side_effect=lambda image,*args:image[:,:,0]
        for hits in [self.hits[:-1],[(.89,60,100,1),*self.hits[1:]], [*self.hits[:-1],(.95,1580,100,1)]]:
            match.return_value=hits
            with self.assertRaises(AMSViewportError):
                detect(self.client)
        match.side_effect=RuntimeError('Expected five edit icons; found 4')
        with self.assertRaisesRegex(AMSViewportError,'all five'):
            detect(self.client)

    @patch('ams_touch.gui.detect',side_effect=AMSViewportError('no visible area'))
    def test_preflight_does_not_try_navigation_for_viewport_error(self, mock_detect):
        with self.assertRaises(AMSViewportError):
            preflight(self.client)
        self.client.tool.assert_not_called()

if __name__=='__main__':
    unittest.main()
