import unittest, tempfile, json
from pathlib import Path
from ams_touch.catalog import brands, profiles, save_catalog
class Catalog(unittest.TestCase):
    def test_brands(self):
        self.assertEqual(brands('label "INLAND"\n[e1] icon\nlabel "Generic"\n[e2] icon'),{'INLAND':'e1','Generic':'e2'})
    def test_profiles(self):
        def pane(*names): return {'role':'scroll pane','children':[{'role':'label','name':n} for n in names]}
        t={'tree':{'role':'panel','children':[pane('INLAND','Generic'),pane('PLA White','PLA Black')]}}
        self.assertEqual(profiles(t,['INLAND','Generic']),['PLA White','PLA Black'])
        t['tree']['children'].append(pane('Other'))
        with self.assertRaises(RuntimeError): profiles(t,['INLAND','Generic'])
    def test_atomic_save(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'filaments.json'; save_catalog(p,{'a':1}); save_catalog(p,{'a':2})
            self.assertEqual(json.loads(p.read_text()),{'a':2})
            self.assertEqual(len(list(Path(d).iterdir())),1)
