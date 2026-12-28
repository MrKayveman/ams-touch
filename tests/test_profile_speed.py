import unittest
from unittest.mock import Mock, patch
from ams_touch.assign import profile_scroll_amount, profile_target, wait_profile_target

class ProfileSpeed(unittest.TestCase):
    def test_original_scroll(self):
        self.assertEqual(profile_scroll_amount([0,999],{'y':0,'h':100},False),('down',3))
    def test_distant_scroll(self):
        b={'y':100,'h':100}
        self.assertEqual(profile_scroll_amount([0,450],b,True),('down',9))
        self.assertEqual(profile_scroll_amount([0,-10],b,True),('up',6))
    def test_near_and_reversal(self):
        b={'y':100,'h':100}
        self.assertEqual(profile_scroll_amount([0,210],b,True),('down',3))
        self.assertEqual(profile_scroll_amount([0,450],b,True,'up'),('down',3))
    def test_exact_target(self):
        label={'role':'label','name':'PLA Gold','children':[]}
        pane={'role':'scroll pane','children':[label]}
        self.assertEqual(profile_target({'tree':pane},'PLA Gold'),(label,pane))
        self.assertIsNone(profile_target({'tree':pane},'PLA'))
        with self.assertRaisesRegex(RuntimeError,'ambiguous'):
            profile_target({'tree':{'role':'scroll pane','children':[label,dict(label)]}},'PLA Gold')
    @patch('ams_touch.assign.require_focus')
    @patch('ams_touch.assign.time.sleep')
    def test_wait_for_label(self,sleep,focus):
        client=Mock(); label={'role':'label','name':'PLA Gold','children':[]}
        pane={'role':'scroll pane','children':[label]}; tree={'tree':pane}
        client.tree.side_effect=[{'tree':{'role':'scroll pane','children':[]}},tree]
        self.assertEqual(wait_profile_target(client,1,'PLA Gold',True),(tree,label,pane))
        self.assertEqual(client.tree.call_count,2)
    @patch('ams_touch.assign.require_focus')
    def test_standard_missing_aborts(self,focus):
        client=Mock(); client.tree.return_value={'tree':{'role':'scroll pane','children':[]}}
        with self.assertRaisesRegex(RuntimeError,'missing'):
            wait_profile_target(client,1,'PLA Gold',False)
        client.tool.assert_not_called()

class AdaptiveProfileSpeed(unittest.TestCase):
    def test_distance_learned(self):
        from ams_touch.assign import adaptive_scroll
        b={'y':100,'h':100}
        self.assertEqual(adaptive_scroll([0,950],b,40,'down'),('down',20))
        self.assertEqual(adaptive_scroll([0,4000],b,40,'down'),('down',30))
        self.assertEqual(adaptive_scroll([0,210],b,40,'down'),('down',2))
    def test_reverse_and_initial(self):
        from ams_touch.assign import adaptive_scroll
        b={'y':100,'h':100}
        self.assertEqual(adaptive_scroll([0,40],b,40,'down'),('up',1))
        self.assertEqual(adaptive_scroll([0,450],b),('down',9))
    def test_integrated_scroll(self):
        from ams_touch.assign import select_profile
        import os
        def snapshot(y):
            target={'bounds':{'x':30,'y':y-5,'w':20,'h':10}}
            pane={'bounds':{'x':0,'y':100,'w':100,'h':100}}
            return {'rect':{'x':0,'y':0,'w':300,'h':400}},target,pane
        client=Mock(); client.look.return_value='label "INLAND"\n[e2] icon'
        text='label "Filament"\nlabel "Old"\n[e1] icon'
        btn={'bounds':{'x':0,'y':300,'w':20,'h':10}}
        with patch.dict(os.environ,{'AMS_FAST_PROFILE':'true','AMS_ADAPTIVE_SCROLL':'true','AMS_DIRECT_SCROLL':'false','AMS_PROFILE_READY_POLL':'false'}),patch('ams_touch.assign.refclick'),patch('ams_touch.assign.wait_dialog',side_effect=[3,2]),patch('ams_touch.assign.wait_profile_target',side_effect=[snapshot(1700),snapshot(1340),snapshot(140)]),patch('ams_touch.assign.require_focus'),patch('ams_touch.assign.click') as click,patch('ams_touch.assign.buttons',return_value=[btn,btn]),patch('ams_touch.assign.settings',return_value=({'profile':'Target'},'')),patch('ams_touch.assign.time.sleep'):
            select_profile(client,1,2,'INLAND','Target',text)
        self.assertEqual([c.kwargs['amount'] for c in client.tool.call_args_list],[9,30])
        self.assertEqual(click.call_args_list[0].args[2],[40,140])
    def test_stalled_scroll_aborts_without_click(self):
        from ams_touch.assign import select_profile
        import os
        t={'rect':{'x':0,'y':0,'w':300,'h':400}}
        target={'bounds':{'x':30,'y':995,'w':20,'h':10}}
        pane={'bounds':{'x':0,'y':100,'w':100,'h':100}}
        client=Mock(); client.look.return_value='label "INLAND"\n[e2] icon'
        text='label "Filament"\nlabel "Old"\n[e1] icon'
        with patch.dict(os.environ,{'AMS_FAST_PROFILE':'true','AMS_ADAPTIVE_SCROLL':'true','AMS_DIRECT_SCROLL':'false','AMS_PROFILE_READY_POLL':'false'}),patch('ams_touch.assign.refclick'),patch('ams_touch.assign.wait_dialog',return_value=3),patch('ams_touch.assign.wait_profile_target',return_value=(t,target,pane)),patch('ams_touch.assign.require_focus'),patch('ams_touch.assign.click') as click,patch('ams_touch.assign.time.sleep'):
            with self.assertRaisesRegex(RuntimeError,'no progress'):
                select_profile(client,1,2,'INLAND','Target',text)
        self.assertEqual(client.tool.call_count,3)
        click.assert_not_called()

class ReadyPolling(unittest.TestCase):
    def tree(self,names):
        pane={'role':'scroll pane','children':[{'role':'label','name':n,'children':[]} for n in names]}
        return {'tree':pane}
    @patch('ams_touch.assign.require_focus')
    @patch('ams_touch.assign.time.sleep')
    def test_stale_same_named_target_is_not_ready(self,sleep,focus):
        c=Mock(); new=self.tree(['Target','Right other'])
        c.tree.side_effect=[self.tree(['Target','Wrong other']),new]
        t,label,pane=wait_profile_target(c,3,'Target',True,frozenset(['Target','Right other']))
        self.assertIs(t,new); self.assertEqual(c.tree.call_count,2)
    @patch('ams_touch.assign.require_focus')
    @patch('ams_touch.assign.time.sleep')
    @patch('ams_touch.assign.time.monotonic',side_effect=[0,4])
    def test_changed_fingerprint_aborts(self,clock,sleep,focus):
        c=Mock(); c.tree.return_value=self.tree(['Target','Wrong other'])
        with self.assertRaisesRegex(RuntimeError,'NOT committed'):
            wait_profile_target(c,3,'Target',True,frozenset(['Target','Right other']))
        c.tool.assert_not_called()
    @patch('ams_touch.assign.require_focus')
    @patch('ams_touch.assign.time.sleep')
    def test_wait_manufacturer_reads_until_exact(self,sleep,focus):
        from ams_touch.assign import wait_manufacturer
        c=Mock(); c.look.side_effect=['label "Other"\n[e1] icon','label "INLAND"\n[e2] icon']
        self.assertEqual(wait_manufacturer(c,3,r'label "INLAND"\n\[(e\d+)\] icon'),'label "INLAND"\n[e2] icon')
        self.assertEqual(c.look.call_count,2); c.tool.assert_not_called()
    @patch('ams_touch.assign.require_focus')
    def test_duplicate_manufacturer_aborts(self,focus):
        from ams_touch.assign import wait_manufacturer
        c=Mock(); c.look.return_value='label "INLAND"\n[e2] icon\nlabel "INLAND"\n[e3] icon'
        with self.assertRaisesRegex(RuntimeError,'ambiguous'):
            wait_manufacturer(c,3,r'label "INLAND"\n\[(e\d+)\] icon')
        c.tool.assert_not_called()
    @patch.dict('os.environ',{'AMS_PROFILE_READY_POLL':'true','AMS_FAST_PROFILE':'true'})
    def test_both_fixed_sleeps_skipped(self):
        from ams_touch.assign import select_profile
        from unittest.mock import call
        c=Mock()
        c.look.return_value='label "Other"\n[e1] icon'
        tab=lambda x:{'role':'panel','children':[],'bounds':{'x':x,'y':0,'w':130,'h':35},'states':{'enabled':True}}
        c.tree.return_value={'rect':{'x':0,'y':0,'w':300,'h':400},'tree':{'role':'frame','children':[tab(0),tab(130)]}}
        pane={'bounds':{'x':0,'y':100,'w':100,'h':100}}
        target={'bounds':{'x':30,'y':135,'w':20,'h':10}}
        t={'rect':{'x':0,'y':0,'w':300,'h':400}}
        btn={'bounds':{'x':0,'y':300,'w':20,'h':10}}
        names=frozenset(['Target','Another'])
        with patch('ams_touch.assign.refclick') as ref,patch('ams_touch.assign.click') as click,patch('ams_touch.assign.wait_dialog',side_effect=[3,2]),patch('ams_touch.assign.wait_manufacturer',return_value='label "INLAND"\n[e2] icon') as wait,patch('ams_touch.assign.wait_profile_target',return_value=(t,target,pane)) as profiles,patch('ams_touch.assign.buttons',return_value=[btn,btn]),patch('ams_touch.assign.settings',return_value=({'profile':'Target'},'')):
            select_profile(c,1,2,'INLAND','Target','label "Filament"\nlabel "Old"\n[e1] icon',names)
        self.assertEqual(ref.call_args_list,[call(c,2,'e1',settle=False),call(c,3,'e2',settle=False)])
        self.assertEqual(click.call_args_list[0],call(c,3,[195,17],settle=False))
        profiles.assert_called_once_with(c,3,'Target',True,names)
        wait.assert_called_once()
