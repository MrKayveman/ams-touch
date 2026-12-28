"""Host helper regression tests: stub Docker and transport, use real OpenSSL verification."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "prepare-mqtt-certificate.sh"
OPENSSL = shutil.which("openssl")
SERIAL = "TESTP1S123456"
IP = "192.168.30.42"


@unittest.skipUnless(OPENSSL, "OpenSSL required")
class CertificateHelper(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixtures = tempfile.TemporaryDirectory()
        cls.root = Path(cls.fixtures.name)

        def run(*args):
            subprocess.run([OPENSSL, *args], cwd=cls.root, check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        for name in ("trusted", "rogue"):
            run("req", "-new", "-x509", "-newkey", "rsa:2048", "-nodes",
                "-days", "2", "-subj", f"/CN=Test {name} CA",
                "-addext", "basicConstraints=critical,CA:TRUE",
                "-addext", "keyUsage=critical,keyCertSign,cRLSign",
                "-addext", "subjectKeyIdentifier=hash",
                "-keyout", name + ".key", "-out", name + ".pem")
        (cls.root / "leaf.ext").write_text(
            "basicConstraints=critical,CA:FALSE\n"
            "keyUsage=critical,digitalSignature,keyEncipherment\n"
            "extendedKeyUsage=serverAuth\nsubjectKeyIdentifier=hash\n"
            "authorityKeyIdentifier=keyid\n", encoding="utf-8")
        for name, issuer, serial in (("valid", "trusted", SERIAL),
                                     ("wrong_serial", "trusted", "OTHERP1S123456"),
                                     ("untrusted", "rogue", SERIAL),
                                     ("rotated", "trusted", SERIAL)):
            run("req", "-new", "-newkey", "rsa:2048", "-nodes", "-subj", f"/CN={serial}",
                "-keyout", name + ".key", "-out", name + ".csr")
            run("x509", "-req", "-in", name + ".csr", "-CA", issuer + ".pem",
                "-CAkey", issuer + ".key", "-CAcreateserial", "-days", "2",
                "-extfile", "leaf.ext", "-out", name + ".pem")

        cls.bin = cls.root / "bin"
        cls.bin.mkdir()
        (cls.bin / "docker").write_text(
            '#!/usr/bin/env bash\nset -e\n'
            '[[ "$1" == cp && "$2" == bambustudio:/opt/bambustudio/resources/cert/printer.cer ]]\n'
            'cp "$TEST_CA" "$3"\n', encoding="utf-8")
        (cls.bin / "openssl").write_text(
            '#!/usr/bin/env bash\nset -e\n'
            'if [[ "$1" == s_client ]]; then\n'
            '  printf "%s\\n" "$@" > "$TEST_ARGS"\n'
            '  [[ "${TEST_TRANSPORT_FAIL:-0}" != 1 ]] || exit 1\n'
            '  cat "$TEST_PEER"\n'
            'else\n  exec "$REAL_OPENSSL" "$@"\nfi\n', encoding="utf-8")
        for executable in cls.bin.iterdir():
            executable.chmod(0o755)

    @classmethod
    def tearDownClass(cls):
        cls.fixtures.cleanup()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.data = Path(self.temp.name)
        self.dest = self.data / "printer-leaf.pem"
        self.args = self.data / "args.txt"
        self.env = {**os.environ, "PATH": str(self.bin) + os.pathsep + os.environ["PATH"],
                    "TEST_CA": str(self.root / "trusted.pem"), "REAL_OPENSSL": OPENSSL,
                    "TEST_ARGS": str(self.args)}

    def call(self, peer="valid", ip=IP, **env):
        return subprocess.run(
            ["bash", str(SCRIPT), "bambustudio", ip, SERIAL, str(self.data)],
            env={**self.env, "TEST_PEER": str(self.root / f"{peer}.pem"), **env},
            text=True, capture_output=True, timeout=25)

    def test_verified_leaf_and_compatibility(self):
        r = self.call()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.dest.read_bytes(), (self.root / "valid.pem").read_bytes())
        self.assertEqual(self.dest.stat().st_mode & 0o777, 0o644)
        self.assertIn("AMS_MQTT_TLS_VERIFY=true", r.stdout)
        self.assertIn("AMS_MQTT_TLS_CHECK_HOSTNAME=false", r.stdout)
        self.assertIn("AMS_MQTT_TLS_LEGACY_CERT=auto", r.stdout)
        self.assertIn("informational only", r.stdout)
        self.assertIn("-verify_return_error", self.args.read_text())
        self.assertIn(SERIAL, self.args.read_text())
        self.assertIn("-no-CAstore", self.args.read_text())

    def test_untrusted_leaf_fails_even_if_transport_claims_success(self):
        self.assertNotEqual(self.call(peer="untrusted").returncode, 0)
        self.assertFalse(self.dest.exists())

    def test_wrong_serial_fails_even_if_transport_claims_success(self):
        self.assertNotEqual(self.call(peer="wrong_serial").returncode, 0)
        self.assertFalse(self.dest.exists())

    def test_transport_failure_saves_nothing(self):
        self.assertNotEqual(self.call(TEST_TRANSPORT_FAIL="1").returncode, 0)
        self.assertFalse(self.dest.exists())

    def test_refuses_non_private_ip(self):
        self.assertNotEqual(self.call(ip="8.8.8.8").returncode, 0)
        self.assertFalse(self.args.exists())

    def test_idempotent_and_refuses_rotation(self):
        self.assertEqual(self.call().returncode, 0)
        self.assertEqual(self.call().returncode, 0)
        old = self.dest.read_bytes()
        self.assertNotEqual(self.call(peer="rotated").returncode, 0)
        self.assertEqual(self.dest.read_bytes(), old)

    def test_refuses_symlink(self):
        other = self.data / "other"
        other.write_text("do not touch")
        self.dest.symlink_to(other)
        self.assertNotEqual(self.call().returncode, 0)
        self.assertEqual(other.read_text(), "do not touch")

if __name__ == "__main__":
    unittest.main()
