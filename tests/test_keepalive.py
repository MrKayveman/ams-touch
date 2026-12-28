import ssl
import unittest
from unittest.mock import Mock, patch
from ams_touch.pelorus import Pelorus
from ams_touch.diagnostics import SetupError
from ams_touch.assign import click

@patch.dict('os.environ', {'PELORUS_URL':'https://example.test:3001/api/pelorus','PELORUS_USERNAME':'test','PELORUS_PASSWORD':'example','PELORUS_TLS_VERIFY':'false','AMS_KEEPALIVE':'true'})
class Keepalive(unittest.TestCase):
    def response(self, close=False, status=200):
        r=Mock(will_close=close,status=status); r.read.return_value=b'{"failed":false,"windows":[]}'; return r
    @patch('ams_touch.pelorus.http.client.HTTPSConnection')
    def test_reuse(self, factory):
        c=factory.return_value; c.getresponse.side_effect=[self.response(),self.response()]
        p=Pelorus(); p.desktop(); p.tool('click',at=[1,2]); p.close()
        factory.assert_called_once(); self.assertEqual(c.request.call_count,2)
        self.assertEqual(c.request.call_args_list[0].args,('GET','/api/pelorus/desktop'))
        self.assertEqual(c.request.call_args_list[1].args,('POST','/api/pelorus/tool'))
        c.close.assert_called_once()
    @patch('ams_touch.pelorus.http.client.HTTPSConnection')
    def test_server_close(self,factory):
        c=factory.return_value; c.getresponse.side_effect=[self.response(True),self.response()]
        p=Pelorus(); p.desktop(); p.desktop(); p.close()
        self.assertEqual(factory.call_count,2)
    @patch('ams_touch.pelorus.http.client.HTTPSConnection')
    def test_no_replay_after_ambiguous_post(self,factory):
        c=factory.return_value; c.getresponse.side_effect=ConnectionResetError('lost response')
        p=Pelorus()
        with self.assertRaises(SetupError) as failure: p.tool('click',at=[1,2])
        self.assertEqual(failure.exception.code,'pelorus_connection')
        self.assertNotIn('lost response',str(failure.exception))
        c.request.assert_called_once(); c.close.assert_called_once(); self.assertIsNone(p.connection)
    @patch('ams_touch.pelorus.http.client.HTTPSConnection')
    def test_no_replay_after_tls_error_on_post(self,factory):
        c=factory.return_value; c.getresponse.side_effect=ssl.SSLEOFError('private response')
        p=Pelorus()
        with self.assertRaises(SetupError) as failure: p.tool('click',at=[1,2])
        self.assertEqual(failure.exception.code,'pelorus_tls_handshake')
        c.request.assert_called_once(); c.close.assert_called_once(); self.assertIsNone(p.connection)
    @patch('ams_touch.pelorus.http.client.HTTPSConnection')
    def test_non_success(self,factory):
        factory.return_value.getresponse.return_value=self.response(status=302)
        p=Pelorus()
        with self.assertRaises(SetupError) as failure: p.desktop()
        self.assertEqual(failure.exception.code,'pelorus_connection')
        factory.return_value.request.assert_called_once()
        factory.return_value.close.assert_called_once(); self.assertIsNone(p.connection)
    @patch.dict('os.environ', {'AMS_KEEPALIVE':'false'})
    @patch('ams_touch.pelorus.Pelorus._one_shot_api',return_value={'windows':[]})
    def test_compatibility_mode(self,api):
        self.assertEqual(Pelorus().desktop(),{'windows':[]}); api.assert_called_once_with('/desktop',None)

class Click(unittest.TestCase):
    @patch('ams_touch.assign.time.sleep')
    @patch('ams_touch.assign.require_focus')
    def test_commit_poll_without_fixed_delay(self,focus,sleep):
        c=Mock(); c.tree.return_value={'rect':{'x':0,'y':0,'w':100,'h':100}}
        click(c,7,[20,20],settle=False)
        focus.assert_called_once_with(c,7); c.tool.assert_called_once_with('click',at=[20,20]); sleep.assert_not_called()
    @patch('ams_touch.assign.require_focus',side_effect=RuntimeError('lost focus'))
    def test_focus_failure_no_click(self,focus):
        c=Mock(); c.tree.return_value={'rect':{'x':0,'y':0,'w':100,'h':100}}
        with self.assertRaises(RuntimeError): click(c,7,[20,20],settle=False)
        c.tool.assert_not_called()
