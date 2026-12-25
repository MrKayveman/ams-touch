import json
import tempfile
import unittest
from pathlib import Path
from ams_touch.preset_lookup import resolve


class SystemPresets(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name); self.system=self.root/'system'; self.system.mkdir()
        self.user=self.root/'user'; self.user.mkdir()
        self.catalog=self.root/'catalog.json'
        self.catalog.write_text(json.dumps({'manufacturers':{'Bambu Lab':['Bambu PLA Pure'],'Polymaker':['PolyLite PETG'],'INLAND':['Custom']}}))
        self.model='Bambu Lab P1S 0.4 nozzle'
        self.write('common',dict(name='fdm_filament_common',filament_vendor=['Generic'],filament_type=['PLA'],nozzle_temperature_range_low=['190'],nozzle_temperature_range_high=['240']))
        self.write('pla',dict(name='fdm_filament_pla',inherits='fdm_filament_common'))
        self.write('pet',dict(name='fdm_filament_pet',inherits='fdm_filament_common',filament_type=['PETG'],nozzle_temperature_range_low=['220'],nozzle_temperature_range_high=['260']))
        self.write('pure-base',dict(name='Bambu PLA Pure @base',filament_id='GFA19',inherits='fdm_filament_pla',filament_vendor=['Bambu Lab'],nozzle_temperature_range_high=['220']))
        self.write('pure-x1c',dict(name='Bambu PLA Pure @BBL X1C',inherits='Bambu PLA Pure @base',compatible_printers=[self.model]))
        self.write('pet-base',dict(name='PolyLite PETG @base',filament_id='GFG60',inherits='fdm_filament_pet',filament_vendor=['Polymaker']))
        self.write('pet-x1c',dict(name='PolyLite PETG @BBL X1C',inherits='PolyLite PETG @base',compatible_printers=[self.model],nozzle_temperature_range_high=['270']))
        self.write('pet-a1',dict(name='PolyLite PETG @BBL A1',inherits='PolyLite PETG @base',compatible_printers=['Bambu Lab A1 0.4 nozzle'],nozzle_temperature_range_high=['275']))
        (self.user/'custom.json').write_text(json.dumps(dict(name='Custom @P1S',filament_id='Pcustom',filament_vendor=['INLAND'],filament_type=['PLA'],nozzle_temperature_range_low=['190'],nozzle_temperature_range_high=['230'])))
        self.rows=((0,'GFA19','800080FF','PLA',190,220),(1,'Pcustom','123456FF','PLA',190,230),(3,'GFG60','008000FF','PETG',220,270))

    def write(self,file,data):
        (self.system/(file+'.json')).write_text(json.dumps(data))
    def lookup(self,rows=None,model=None,vendor=None):
        return resolve(self.user,self.catalog,{'rows':self.rows if rows is None else rows},expected_vendor=vendor,system_root=self.system,printer_profile=model or self.model)
    def test_combined_system_and_user_mapping(self):
        self.assertEqual(self.lookup(),[
            {'slot':'A1','profile':'Bambu PLA Pure','color':'#800080FF'},
            {'slot':'A2','profile':'Custom','color':'#123456FF'},
            {'slot':'A4','profile':'PolyLite PETG','color':'#008000FF'}])
    def test_exact_compatible_model_and_override_required(self):
        self.assertIsNone(self.lookup((self.rows[-1],),model='Bambu Lab A1 0.4 nozzle'))
        self.assertIsNone(self.lookup((self.rows[-1][:-1]+(260,),)))
        self.assertIsNone(self.lookup((self.rows[0],),model='unknown'))
    def test_missing_parent_cycle_and_duplicate(self):
        for inherits in ('missing','Bambu PLA Pure @base'):
            self.write('pure-base',dict(name='Bambu PLA Pure @base',filament_id='GFA19',inherits=inherits,filament_vendor=['Bambu Lab']))
            self.assertIsNone(self.lookup((self.rows[0],)))
    def test_ambiguous_variants_rejected(self):
        self.write('pet-second',dict(name='PolyLite PETG @another',inherits='PolyLite PETG @base',compatible_printers=[self.model],nozzle_temperature_range_high=['270']))
        self.assertIsNone(self.lookup())
    def test_cross_source_id_collision_rejected(self):
        (self.user/'collision.json').write_text(json.dumps(dict(name='Bambu PLA Pure',filament_id='GFA19',filament_vendor=['Bambu Lab'],filament_type=['PLA'],nozzle_temperature_range_low=['190'],nozzle_temperature_range_high=['220'])))
        self.assertIsNone(self.lookup())
    def test_expected_vendor_exact(self):
        self.assertIsNone(self.lookup((self.rows[0],),vendor='Polymaker'))
        self.assertEqual(self.lookup((self.rows[0],),vendor='Bambu Lab')[0]['profile'],'Bambu PLA Pure')
