import json
import tempfile
import unittest
from pathlib import Path
from ams_touch import usage


class Usage(unittest.TestCase):
    def test_counts_and_exact_identity(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'usage.json'
            self.assertEqual(usage.load(p),[])
            usage.record(p,'INLAND','INLAND PLA Black','#000000FF')
            usage.record(p,'INLAND','INLAND PLA Black','#000000')
            usage.record(p,'INLAND','INLAND PLA Black','#FFFFFF')
            usage.record(p,'Another','INLAND PLA Black','#000000')
            rows=usage.ranked(usage.load(p))
            self.assertEqual(len(rows),3)
            self.assertEqual((rows[0]['manufacturer'],rows[0]['profile'],rows[0]['color'],rows[0]['count']),('INLAND','INLAND PLA Black','#000000',2))
            usage.reset(p)
            self.assertEqual(usage.load(p),[])

    def test_corrupt_rows(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'usage.json'
            p.write_text('not json')
            self.assertEqual(usage.load(p),[])
            usage.record(p,'A','PLA Blue','#123456')
            data=json.loads(p.read_text())
            good=data['entries'][0]
            data['entries'] += [None,{},dict(good,count=True),dict(good,color='#BAD'),dict(good,last_used='not-a-date'),good]
            p.write_text(json.dumps(data))
            self.assertEqual(usage.load(p),[good])
            with self.assertRaises(ValueError): usage.record(p,'A','B','not a color')
