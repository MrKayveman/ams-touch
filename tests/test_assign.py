import unittest
from unittest.mock import Mock, patch
from ams_touch.assign import assign_slot, UnverifiedWrite

class Assign(unittest.TestCase):
    def setUp(self):
        guard=patch('ams_touch.assign.require_material_only'); self.guard_mock=guard.start(); self.addCleanup(guard.stop)
        ready=patch('ams_touch.assign.wait_for_ready'); self.ready_mock=ready.start(); self.addCleanup(ready.stop)
        self.client=Mock()
        self.white={'profile':'INLAND PLA White','color':'#FFFFFFFF'}
        self.offwhite={'profile':'INLAND PLA White','color':'#F0F0F0FF'}
        self.confirm=Mock(return_value=True)
        self.button={'bounds':{'x':10,'y':20,'w':90,'h':24}}

    @patch('ams_touch.assign.close_readback')
    @patch('ams_touch.assign.settings')
    @patch('ams_touch.assign.open_slot',return_value=(2,3,.98))
    def test_noop(self,op,settings,close):
        settings.return_value=(self.white,'')
        result=assign_slot(self.client,'A1','INLAND','INLAND PLA White','#FFFFFF',self.confirm)
        self.assertEqual(result['status'],'no-change')
        self.confirm.assert_not_called(); self.client.tool.assert_not_called()
        close.assert_called_once_with(self.client,3)

    @patch('ams_touch.assign.close_readback')
    @patch('ams_touch.assign.settings')
    @patch('ams_touch.assign.open_slot',return_value=(2,3,.98))
    def test_cancel(self,op,settings,close):
        settings.return_value=(self.white,''); self.confirm.return_value=False
        result=assign_slot(self.client,'A1','INLAND','INLAND PLA White','#F0F0F0',self.confirm)
        self.assertEqual(result['status'],'cancelled'); self.client.tool.assert_not_called()

    @patch('ams_touch.assign.select_color')
    @patch('ams_touch.assign.click')
    @patch('ams_touch.assign.buttons')
    @patch('ams_touch.assign.wait_closed')
    @patch('ams_touch.assign.close_readback')
    @patch('ams_touch.assign.settings')
    @patch('ams_touch.assign.open_slot')
    def test_verified_write(self,op,settings,close,wait,buttons,click,color):
        op.side_effect=[(2,3,.98),(2,4,.98)]
        settings.side_effect=[(self.white,''),(self.white,''),(self.offwhite,''),(self.offwhite,'')]
        buttons.return_value=[self.button]*3
        result=assign_slot(self.client,'A1','INLAND','INLAND PLA White','#F0F0F0',self.confirm)
        self.assertEqual(result['status'],'verified-readback'); click.assert_called_once(); close.assert_called_once_with(self.client,4)

    @patch('ams_touch.assign.select_color')
    @patch('ams_touch.assign.click')
    @patch('ams_touch.assign.buttons')
    @patch('ams_touch.assign.wait_closed',side_effect=RuntimeError('timeout'))
    @patch('ams_touch.assign.settings')
    @patch('ams_touch.assign.open_slot',return_value=(2,3,.98))
    def test_uncertain_write_no_retry(self,op,settings,wait,buttons,click,color):
        settings.side_effect=[(self.white,''),(self.white,''),(self.offwhite,'')]
        buttons.return_value=[self.button]*3
        with self.assertRaises(UnverifiedWrite): assign_slot(self.client,'A1','INLAND','INLAND PLA White','#F0F0F0',self.confirm)
        click.assert_called_once(); op.assert_called_once()

    @patch('ams_touch.assign.select_color')
    @patch('ams_touch.assign.click')
    @patch('ams_touch.assign.settings')
    @patch('ams_touch.assign.open_slot',return_value=(2,3,.98))
    def test_pending_mismatch_does_not_commit(self,op,settings,click,color):
        settings.return_value=(self.white,'')
        with self.assertRaisesRegex(RuntimeError,'NOT committed'): assign_slot(self.client,'A1','INLAND','INLAND PLA White','#F0F0F0',self.confirm)
        click.assert_not_called()

    @patch('ams_touch.assign.time.sleep')
    @patch('ams_touch.assign.select_color')
    @patch('ams_touch.assign.click')
    @patch('ams_touch.assign.buttons')
    @patch('ams_touch.assign.wait_closed')
    @patch('ams_touch.assign.close_readback')
    @patch('ams_touch.assign.settings')
    @patch('ams_touch.assign.open_slot')
    def test_preclick_retry_single_commit(self,op,settings,close,wait,buttons,click,color,sleep):
        from ams_touch.slots import SlotDetectionUncertain
        op.side_effect=[(2,3,.98),SlotDetectionUncertain('desktop changed'),SlotDetectionUncertain('desktop changed'),(2,4,.98)]
        settings.side_effect=[(self.white,''),(self.white,''),(self.offwhite,''),(self.offwhite,'')]
        buttons.return_value=[self.button]*3
        result=assign_slot(self.client,'A1','INLAND','INLAND PLA White','#F0F0F0',self.confirm)
        self.assertEqual(result['status'],'verified-readback')
        click.assert_called_once(); self.assertEqual(op.call_count,4)
        close.assert_called_once_with(self.client,4)

    @patch('ams_touch.assign.time.sleep')
    @patch('ams_touch.assign.open_slot')
    def test_preclick_retry_exhausted(self,op,sleep):
        from ams_touch.slots import SlotDetectionUncertain
        from ams_touch.assign import open_verification_slot
        op.side_effect=SlotDetectionUncertain('desktop changed')
        with self.assertRaises(SlotDetectionUncertain): open_verification_slot(self.client,'A4')
        self.assertEqual(op.call_count,5)
        self.assertEqual(sleep.call_count,4)

    @patch('ams_touch.assign.open_slot')
    def test_no_retry_after_ambiguous_click(self,op):
        from ams_touch.assign import open_verification_slot
        op.side_effect=RuntimeError('Expected Materials Setting dialog not found')
        with self.assertRaises(RuntimeError): open_verification_slot(self.client,'A4')
        op.assert_called_once()

    @patch('ams_touch.assign.dismiss_retrieval')
    @patch('ams_touch.assign.select_color')
    @patch('ams_touch.assign.click')
    @patch('ams_touch.assign.buttons')
    @patch('ams_touch.assign.wait_closed')
    @patch('ams_touch.assign.close_readback')
    @patch('ams_touch.assign.settings')
    @patch('ams_touch.assign.open_slot')
    def test_retrieval_retry_single_commit(self,op,settings,close,wait,buttons,click,color,dismiss):
        from ams_touch.gui import PrinterInfoPending
        op.side_effect=[(2,3,.98),PrinterInfoPending(),(2,4,.98)]
        settings.side_effect=[(self.white,''),(self.white,''),(self.offwhite,''),(self.offwhite,'')]
        buttons.return_value=[self.button]*3
        result=assign_slot(self.client,'A1','INLAND','INLAND PLA White','#F0F0F0',self.confirm)
        self.assertEqual(result['status'],'verified-readback'); click.assert_called_once(); dismiss.assert_called_once_with(self.client,2)
        self.assertEqual(self.ready_mock.call_count,2); self.assertEqual(op.call_count,3)

    @patch('ams_touch.assign.dismiss_retrieval')
    @patch('ams_touch.assign.open_verification_slot')
    def test_retrieval_retry_bounded(self,op,dismiss):
        from ams_touch.gui import PrinterInfoPending
        from ams_touch.assign import verify_after_commit
        op.side_effect=PrinterInfoPending()
        with self.assertRaises(PrinterInfoPending): verify_after_commit(self.client,2,'A1')
        self.assertEqual(op.call_count,2); dismiss.assert_called_once()

    @patch('ams_touch.assign.open_verification_slot')
    def test_readiness_timeout_no_readback(self,op):
        from ams_touch.gui import GUIBlocked
        from ams_touch.assign import verify_after_commit
        self.ready_mock.side_effect=GUIBlocked('timeout')
        with self.assertRaises(GUIBlocked): verify_after_commit(self.client,2,'A1')
        op.assert_not_called()

    @patch('ams_touch.assign.open_verification_slot')
    def test_fast_readback_and_compatibility(self,op):
        from ams_touch.assign import verify_after_commit
        from unittest.mock import call
        import os
        detection=({'windows':[]},2,{'A1':{'similarity':.98}})
        self.ready_mock.return_value=detection
        for fast in (True,False):
            with self.subTest(fast=fast), patch.dict(os.environ,{'AMS_FAST_READBACK':str(fast).lower(),'AMS_READBACK_SETTLE_SECONDS':'1.5'}):
                verify_after_commit(self.client,2,'A1')
                self.assertEqual(self.ready_mock.call_args,call(self.client,2,stable_seconds=1.5 if fast else 3.0))
                self.assertEqual(op.call_args,call(self.client,'A1',detection=detection if fast else None,expected_main=2))

    @patch('ams_touch.assign.time.sleep')
    @patch('ams_touch.assign.open_slot')
    def test_snapshot_discarded_on_preclick_retry(self,op,sleep):
        from ams_touch.slots import SlotDetectionUncertain
        from ams_touch.assign import open_verification_slot
        from unittest.mock import call
        detection=({'windows':[]},2,{})
        op.side_effect=[SlotDetectionUncertain('Changed'),(2,4,.98)]
        self.assertEqual(open_verification_slot(self.client,'A1',detection=detection,expected_main=2),(2,4,.98))
        self.assertEqual(op.call_args_list,[call(self.client,'A1',detection=detection,expected_main=2),call(self.client,'A1',detection=None,expected_main=2)])

    def test_readback_settle_range_defaults_and_compatibility(self):
        from ams_touch.assign import readback_settle_seconds
        self.assertEqual(readback_settle_seconds({}),1.5)
        for value in ('0.5','1','1.5','2.25','3.0'):
            self.assertEqual(readback_settle_seconds({'AMS_READBACK_SETTLE_SECONDS':value}),float(value))
        for value in ('0','-1','0.49','3.01','nan','inf','bad',''):
            self.assertEqual(readback_settle_seconds({'AMS_READBACK_SETTLE_SECONDS':value}),1.5)
        self.assertEqual(readback_settle_seconds({'AMS_FAST_READBACK':'false','AMS_READBACK_SETTLE_SECONDS':'0.5'}),3.0)

    @patch('ams_touch.assign.dismiss_retrieval')
    @patch('ams_touch.assign.open_verification_slot')
    def test_half_second_then_conservative_retrieval_retry(self,op,dismiss):
        from ams_touch.assign import verify_after_commit
        from ams_touch.gui import PrinterInfoPending
        from unittest.mock import call
        import os
        first=({'windows':[]},2,{})
        second=({'windows':[]},2,{'A1':{'similarity':.98}})
        self.ready_mock.side_effect=[first,second]
        op.side_effect=[PrinterInfoPending(),(2,4,.98)]
        with patch.dict(os.environ,{'AMS_FAST_READBACK':'true','AMS_READBACK_SETTLE_SECONDS':'0.5'}):
            self.assertEqual(verify_after_commit(self.client,2,'A1'),(2,4,.98))
        self.assertEqual(self.ready_mock.call_args_list,[call(self.client,2,stable_seconds=.5),call(self.client,2,stable_seconds=3.0)])
        dismiss.assert_called_once_with(self.client,2)
