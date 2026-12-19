import unittest
from unittest.mock import Mock,patch
from ams_touch.navigation import accessible_tab, parse_toolbar, locate_device_tab, ocr_tab

HEADER=(0,0,1024,90)
NAMES=('Prepare','Preview','Device','Project')

def nodes():
    return [{'name':name,'role':'page tab',
             'states':{'showing':True,'enabled':True},
             'bounds':{'x':70+i*132,'y':30,'w':100,'h':32}}
            for i,name in enumerate(NAMES)]

def tsv(words=NAMES, confidences=(96,96,96,96), y=128):
    lines=['level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext']
    for i,(name,c) in enumerate(zip(words,confidences)):
        lines.append(f'5\t1\t1\t1\t2\t{i+1}\t{300+400*i}\t{y}\t120\t33\t{c}\t{name}')
    return '\n'.join(lines)

class NavigationDetection(unittest.TestCase):
    def test_ordered_accessible_tab(self):
        self.assertEqual(accessible_tab({'children':nodes()},HEADER),([384,46],True))

    def test_disabled_selected_and_ambiguous(self):
        for state in ('enabled','selected','checked'):
            n=nodes()
            n[2]['states'][state]=state!='enabled'
            self.assertEqual(accessible_tab({'children':n},HEADER),(None,True))
        n=nodes()
        self.assertEqual(accessible_tab({'children':n+[n[2]]},HEADER),(None,True))

    def test_outside_toolbar_is_not_target(self):
        n=nodes(); n[2]['bounds']['y']=250
        self.assertEqual(accessible_tab({'children':n},HEADER),(None,False))

    def test_ocr_exact_order(self):
        self.assertEqual(parse_toolbar(tsv(),3072,270),(1100,128,1220,161))

    def test_ocr_reject_weak_or_wrong_target(self):
        for words,conf in [(('Prepare','Device','Preview','Project'),(96,96,96,96)),
                           (('Prepare','Preview','Device','Device'),(96,96,96,96)),
                           (NAMES,(96,96,20,96)), (NAMES,(96,96,96,5))]:
            self.assertIsNone(parse_toolbar(tsv(words,conf),3072,270))

    def test_ambiguous_rows_no_target(self):
        text=tsv()
        second='\n'.join(line.replace('\t1\t1\t1\t2\t','\t1\t1\t1\t3\t',1) for line in text.splitlines()[1:])
        self.assertIsNone(parse_toolbar(text+'\n'+second,3072,270))

    def test_accessible_tab_no_screen_capture(self):
        client=Mock()
        client.tree.return_value={'rect':{'x':0,'y':0,'w':1024,'h':600},
                                  'tree':{'children':nodes()}}
        self.assertEqual(locate_device_tab(client,{'outputs':[{'rect':[0,0,1024,600]}]},1),[384,46])
        client.tool.assert_not_called()

    def test_bad_tree_refuses(self):
        client=Mock()
        client.tree.return_value={'rect':{'x':-10,'y':0,'w':1024,'h':600}}
        self.assertIsNone(locate_device_tab(client,{'outputs':[{'rect':[0,0,1024,600]}]},1))
        client.tool.assert_not_called()

    def test_screenshot_coordinates_respect_window_and_display_offsets(self):
        import sys
        import types
        import numpy as np
        client=Mock()
        client.tree.return_value={'rect':{'x':150,'y':250,'w':1000,'h':600},
                                  'tree':{'children':[]}}
        client.tool.return_value={'image':'AA=='}
        cv=types.SimpleNamespace(IMREAD_COLOR=1,imdecode=Mock(return_value=np.zeros((1600,2400,3),dtype=np.uint8)))
        with patch.dict(sys.modules,{'cv2':cv}), patch('ams_touch.navigation.ocr_tab',return_value=(780,96)) as ocr:
            self.assertEqual(locate_device_tab(client,{'outputs':[{'rect':[100,200,1200,800]}]},1),[540,298])
        self.assertEqual(ocr.call_args.args[0].shape,(180,2000,3))
        client.tool.assert_called_once_with('screenshot')

    def test_all_selected_non_device_tabs(self):
        # The last two are after Device/Project, so they don't need to be
        # parsed at all. Filament Manager may be abbreviated by Studio.
        names=(*NAMES,'Calibration','Filament Manag...')
        for active in ('Prepare','Preview','Project','Calibration','Filament Manag...'):
            with self.subTest(active=active):
                conf=tuple(20 if name==active else 96 for name in names)
                selected_index=names.index(active)
                selected_box=(300+400*selected_index,128,420+400*selected_index,161)
                self.assertEqual(parse_toolbar(tsv(names,conf),3072,270,
                    highlighted=lambda b:b==selected_box),(1100,128,1220,161))

    def test_low_confidence_requires_independent_highlight(self):
        for i in (0,1,3):
            conf=tuple(20 if j==i else 96 for j in range(4))
            self.assertIsNone(parse_toolbar(tsv(NAMES,conf),3072,270))
            self.assertIsNone(parse_toolbar(tsv(NAMES,conf),3072,270, highlighted=lambda b:False))
        self.assertIsNone(parse_toolbar(tsv(NAMES,(20,20,96,96)),3072,270,
                                       highlighted=lambda b:True))
        self.assertIsNone(parse_toolbar(tsv(NAMES,(96,96,20,96)),3072,270,
                                       highlighted=lambda b:True))

    def test_ocr_selected_device_no_click(self):
        import numpy as np
        image=np.full((90,1024,3),35,dtype=np.uint8)
        image[30:65,345:425]=(40,170,40)
        with patch('ams_touch.navigation.subprocess.run',
                   return_value=Mock(returncode=0,stdout=tsv().encode())) as run:
            self.assertIsNone(ocr_tab(image))
        run.assert_called_once()

    def test_contrast_fallback_recovers_selected_preview(self):
        import numpy as np
        image=np.full((90,1024,3),35,dtype=np.uint8)
        image[30:65,215:295]=(40,170,40)
        image[40:55,255:280]=240
        # Provide a bright reference label for contrast normalization.
        image[40:55,360:395]=240
        with patch('ams_touch.navigation.subprocess.run',side_effect=[
            Mock(returncode=0,stdout=tsv(('Prepare','Device','Project'),(96,96,96)).encode()),
            Mock(returncode=0,stdout=tsv(NAMES,(96,20,96,96)).encode())
        ]) as run:
            self.assertEqual(ocr_tab(image),(387,48))
        self.assertEqual(run.call_count,2)

    def test_calibration_and_filament_manager_selected_no_weak_anchor(self):
        import numpy as np
        for x in (650,790):
            with self.subTest(active_x=x):
                image=np.full((90,1024,3),35,dtype=np.uint8)
                image[30:65,x-40:x+40]=(40,170,40)
                with patch('ams_touch.navigation.subprocess.run',
                           return_value=Mock(returncode=0,stdout=tsv().encode())) as run:
                    self.assertEqual(ocr_tab(image),(387,48))
                run.assert_called_once()
