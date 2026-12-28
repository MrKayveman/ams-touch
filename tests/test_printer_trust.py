import hashlib
import ssl
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch
from ams_touch import printer_trust as trust

CERT=b'example-leaf-der'
HOST='192.168.1.77'
SERIAL='TESTSERIAL01'

def certificate_error(message):
    error=ssl.SSLCertVerificationError(1,message)
    error.verify_message=message
    return error

class PrinterTrust(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.data=Path(tmp.name)
    def test_pinned_upstream_ca_bytes_and_context(self):
        self.assertEqual(hashlib.sha256(trust.CA_BUNDLE.read_bytes()).hexdigest(),trust.CA_SHA256)
        ctx=trust.vendor_context()
        self.assertEqual(ctx.verify_mode,ssl.CERT_REQUIRED)
        self.assertTrue(ctx.check_hostname)
        self.assertTrue(ctx.verify_flags & ssl.VERIFY_X509_STRICT)
        self.assertEqual(ctx.minimum_version,ssl.TLSVersion.TLSv1_2)
        self.assertEqual(ctx.cert_store_stats()['x509_ca'],5)
    def test_extra_runtime_ca_rejected(self):
        # Mock context reporting an additional unrelated anchor, even if its
        # implementation would otherwise validate that certificate.
        mocked=MagicMock()
        mocked.get_ca_certs.return_value=[b'unrelated-ca']
        with patch.object(trust.ssl,'SSLContext',return_value=mocked):
            with self.assertRaisesRegex(ValueError,'Unexpected printer trust anchors'):
                trust.vendor_context()
    def test_changed_public_bundle_rejected(self):
        bad=self.data/'changed-ca.pem';bad.write_text('not trusted')
        with patch.object(trust,'CA_BUNDLE',bad):
            with self.assertRaisesRegex(ValueError,'integrity'):
                trust.vendor_context()
    def test_enrollment_pins_exact_verified_leaf(self):
        observed=[]
        def handshake(ctx,host,serial):
            self.assertTrue(ctx.check_hostname)
            self.assertEqual(ctx.verify_mode,ssl.CERT_REQUIRED)
            self.assertEqual((host,serial),(HOST,SERIAL))
            self.assertTrue(ctx.verify_flags & ssl.VERIFY_X509_STRICT)
            observed.append(ctx);return CERT
        with patch.object(trust,'peer_certificate',side_effect=handshake):
            path=Path(trust.enroll_printer(HOST,SERIAL,self.data))
            self.assertEqual(path,Path(trust.enroll_printer(HOST,SERIAL,self.data)))
        self.assertEqual(len(observed),2)
        self.assertEqual(path.name,'mqtt-printer-'+hashlib.sha256(CERT).hexdigest()+'.pem')
        self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o600)
        self.assertEqual(ssl.PEM_cert_to_DER_cert(path.read_text()),CERT)
    def test_legacy_retry_keeps_chain_and_serial_verification(self):
        attempts=[]
        def handshake(ctx,host,serial):
            attempts.append(bool(ctx.verify_flags & ssl.VERIFY_X509_STRICT))
            self.assertTrue(ctx.check_hostname)
            self.assertEqual(ctx.verify_mode,ssl.CERT_REQUIRED)
            self.assertEqual(ctx.cert_store_stats()['x509_ca'],5)
            self.assertEqual(serial,SERIAL)
            if attempts[-1]: raise certificate_error('CA cert does not include key usage extension')
            return CERT
        with patch.object(trust,'peer_certificate',side_effect=handshake):
            trust.enroll_printer(HOST,SERIAL,self.data)
        self.assertEqual(attempts,[True,False])
    def test_untrusted_expired_wrong_serial_never_retry_or_pin(self):
        for message in ('certificate has expired','Hostname mismatch','unable to get local issuer certificate'):
            with patch.object(trust,'peer_certificate',side_effect=certificate_error(message)) as handshake:
                with self.assertRaisesRegex(ValueError,'did not verify'):
                    trust.enroll_printer(HOST,SERIAL,self.data)
                handshake.assert_called_once()
            self.assertEqual(list(self.data.iterdir()),[])
    def test_legacy_retry_wrong_serial_rejected(self):
        with patch.object(trust,'peer_certificate',side_effect=[certificate_error('CA cert does not include key usage extension'),certificate_error('Hostname mismatch')]) as handshake:
            with self.assertRaisesRegex(ValueError,'did not verify'):
                trust.enroll_printer(HOST,SERIAL,self.data)
        self.assertEqual(handshake.call_count,2)
        self.assertEqual(list(self.data.iterdir()),[])
    def test_no_public_ip_or_invalid_serial(self):
        with patch.object(trust,'peer_certificate') as handshake:
            for host,serial in [('8.8.8.8',SERIAL),(HOST,'bad')]:
                with self.assertRaises(ValueError): trust.enroll_printer(host,serial,self.data)
            handshake.assert_not_called()
    def test_handshake_uses_serial_not_ip(self):
        ctx=MagicMock(); peer=ctx.wrap_socket.return_value.__enter__.return_value
        peer.getpeercert.return_value=CERT
        with patch.object(trust.socket,'create_connection') as connect:
            self.assertEqual(trust.peer_certificate(ctx,HOST,SERIAL),CERT)
            connect.assert_called_once_with((HOST,8883),timeout=5)
        self.assertEqual(ctx.wrap_socket.call_args.kwargs,{'server_hostname':SERIAL})
        peer.getpeercert.assert_called_once_with(binary_form=True)
    def test_existing_different_pin_is_never_overwritten(self):
        path=Path(trust.store_leaf(self.data,CERT))
        path.write_text('wrong')
        with self.assertRaisesRegex(ValueError,'fingerprint'):
            trust.store_leaf(self.data,CERT)
        self.assertEqual(path.read_text(),'wrong')
