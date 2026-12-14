import unittest
import cv2
import numpy as np
from ams_touch.vision import pencil_mask, match_icons
from ams_touch.slots import parse_settings

class Core(unittest.TestCase):
    def test_settings(self):
        self.assertEqual(parse_settings('label "Filament"\nlabel "INLAND PLA White"\n[e1] icon\nlabel "Color"\nlabel "(#ffffffff)"'),{'profile':'INLAND PLA White','color':'#FFFFFFFF'})
    def test_invalid_settings(self):
        with self.assertRaises(RuntimeError): parse_settings('label "Color"')
    def test_layouts(self):
        icon=cv2.resize(pencil_mask(),(19,21),interpolation=cv2.INTER_AREA)
        for offset in (10,90):
            gray=np.full((120,650),35,np.uint8)
            for x in [offset+i for i in (0,63,126,189,381)]:
                gray[40:61,x:x+19]=35+(icon.astype(np.float32)*.8).astype(np.uint8)
            hits=match_icons(gray)
            self.assertEqual(len(hits),5)
            self.assertTrue(all(abs(h[1]-(offset+d+9.5))<=2 for h,d in zip(hits,(0,63,126,189,381))))
    def test_reject_missing_icons(self):
        with self.assertRaises(RuntimeError): match_icons(np.zeros((120,650),np.uint8))

if __name__=='__main__': unittest.main()
