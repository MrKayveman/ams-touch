import json
import os
import shlex
import unittest
from unittest.mock import Mock,patch
from ams_touch._atspi_jump import jump
from ams_touch.assign import direct_scroll,select_profile

class DirectJump(unittest.TestCase):
    def simulated(self,scale=10,y=1531,hi=70,accepted=True):
        state={'value':0,'calls':[]}
        def read(): return state['value']
        def write(v):
            state['calls'].append(v)
            if accepted: state['value']=v
            return accepted
        with patch('ams_touch._atspi_jump.time.sleep'):
            result=jump(lambda:(1161,y-state['value']*scale,247,19),lambda:(1153,893,263,424),read,write,lambda:None,0,hi)
        return result,state
    def test_live_geometry(self):
        result,state=self.simulated()
        self.assertEqual(result,('visible',1)); self.assertEqual(state['calls'],[44])
    def test_learns_other_scale(self):
        result,state=self.simulated(scale=5,hi=150)
        self.assertEqual(result,('visible',2)); self.assertEqual(len(state['calls']),2)
    def test_reverse(self):
        state=[70]
        with patch('ams_touch._atspi_jump.time.sleep'):
            result=jump(lambda:(1161,1531-state[0]*10,247,19),lambda:(1153,893,263,424),lambda:state[0],lambda v:(state.__setitem__(0,v) or True),lambda:None,0,70)
        self.assertEqual(result,('visible',1))
    def test_refused(self):
        self.assertEqual(self.simulated(accepted=False)[0],('fallback',1))
    def test_clamped(self):
        result,state=self.simulated(hi=10)
        self.assertEqual(result,('fallback',1)); self.assertEqual(state['calls'],[10])
    def test_wrong_direction_aborts(self):
        with self.assertRaisesRegex(RuntimeError,'displacement'): self.simulated(scale=-10)
    def test_guard_prevents_write(self):
        write=Mock()
        with self.assertRaisesRegex(RuntimeError,'focus'):
            jump(lambda:(1161,1531,247,19),lambda:(1153,893,263,424),lambda:0,write,Mock(side_effect=[None,RuntimeError('focus')]),0,70)
        write.assert_not_called()
    @patch('ams_touch.assign.require_focus')
    def test_shell_result_and_quoting(self,focus):
        client=Mock(); client.tool.return_value={'text':'exit code 0\nstdout:\nAMS_SCROLL_RESULT {"status":"visible","jumps":1}\n'}
        node={'bounds':{'x':1,'y':2,'w':3,'h':4}}
        profile="test'; $(whoami)"
        self.assertEqual(direct_scroll(client,2,profile,node,node)['jumps'],1)
        args=shlex.split(client.tool.call_args.kwargs['command'])
        self.assertEqual(len(args),4); self.assertEqual(json.loads(args[3])[0],profile)
        client.tool.return_value={'text':'exit code 1\nstderr:\nerror'}
        with self.assertRaisesRegex(RuntimeError,'uncertain'): direct_scroll(client,2,profile,node,node)
    def test_integrated_refresh_before_click(self):
        def snap(y):
            return {'rect':{'x':0,'y':0,'w':300,'h':400}},{'bounds':{'x':30,'y':y-5,'w':20,'h':10}},{'bounds':{'x':0,'y':100,'w':100,'h':100}}
        client=Mock(); client.look.return_value='label "INLAND"\n[e2] icon'; text='label "Filament"\nlabel "Old"\n[e1] icon'
        btn={'bounds':{'x':0,'y':300,'w':20,'h':10}}
        with patch.dict(os.environ,{'AMS_FAST_PROFILE':'true','AMS_DIRECT_SCROLL':'true'}),patch('ams_touch.assign.refclick'),patch('ams_touch.assign.wait_dialog',side_effect=[3,2]),patch('ams_touch.assign.wait_profile_target',side_effect=[snap(900),snap(150)]) as read,patch('ams_touch.assign.require_focus'),patch('ams_touch.assign.direct_scroll',return_value={'status':'visible','jumps':1}) as direct,patch('ams_touch.assign.click') as click,patch('ams_touch.assign.buttons',return_value=[btn,btn]),patch('ams_touch.assign.settings',return_value=({'profile':'Target'},'')):
            select_profile(client,1,2,'INLAND','Target',text)
        direct.assert_called_once(); self.assertEqual(read.call_count,2); self.assertEqual(click.call_args_list[0].args[2],[40,150]); client.tool.assert_not_called()
