import unittest, tempfile
from pathlib import Path
from ams_touch.colors import suggest, remember, load_overrides
class Colors(unittest.TestCase):
    def test_specific(self): self.assertEqual(suggest('INLAND','INLAND PLA True Green')['color'],'#057748')
    def test_black(self): self.assertEqual(suggest('INLAND','INLAND PETG Black')['color'],'#000000')
    def test_gray(self): self.assertEqual(suggest('Generic','PLA Light Grey')['color'],'#CCCCCC')
    def test_rainbow(self): self.assertEqual(suggest('INLAND','INLAND PLA Rainbow','#F330F9FF')['color'],'#F330F9')
    def test_conflict(self): self.assertEqual(suggest('Generic','PLA Red Blue')['source'],'needs-color')
    def test_unknown(self): self.assertEqual(suggest('Generic','PLA')['source'],'needs-color')
    def test_override(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'colors.json'; remember(p,'INLAND','PLA Black','#161616'); o=load_overrides(p)
            self.assertEqual(suggest('INLAND','PLA Black',overrides=o),{'color':'#161616','source':'remembered'})
            self.assertEqual(suggest('Generic','PLA Black',overrides=o)['color'],'#000000')
    def test_no_substring(self): self.assertEqual(suggest('Generic','PLA blueberry')['source'],'needs-color')
    def test_new_phrases(self):
        for phrase,expected in [('Olive Green','#556B2F'),('Sand','#C2B280'),('Bright Pink','#FF69B4'),('SuperBright Green','#39FF14')]:
            with self.subTest(phrase=phrase):
                self.assertEqual(suggest('INLAND','INLAND PLA '+phrase)['color'],expected)
