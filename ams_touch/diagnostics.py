"""Fixed, actionable diagnostics. Never expose exception text, paths or secrets."""
import os
import stat
import tempfile
from pathlib import Path

MESSAGES = {
    'mqtt_certificate_missing': 'Printer MQTT certificate missing. Open Settings and save to automatically verify the printer and restore its local pin. For the advanced helper fallback, prepare the independently verified printer leaf in appdata at /data/printer-leaf.pem. For environment-only installs, mount the host file read-only at /certs/printer-ca.pem and set AMS_MQTT_CA_FILE. Do not use PELORUS_CA_FILE.',
    'mqtt_certificate_unreadable': 'Printer MQTT certificate unreadable or not a file. Check appdata or its read-only mount and ensure UID 10001 can read the verified file. A host path alone is not a container mount.',
    'mqtt_secret_missing': 'MQTT access-code file missing. Mount the private file read-only and set AMS_MQTT_ACCESS_CODE_FILE to its container path, or clear that variable and supply the LAN access code directly.',
    'mqtt_secret_unreadable': 'MQTT access-code file unreadable or not a file. Check the read-only mount and UID 10001 permissions, or use the direct LAN access-code setting instead.',
    'mqtt_certificate_invalid': 'Printer MQTT TLS verification failed. Verify the dedicated printer certificate, serial and TLS settings; rerun the certificate helper if needed. Keep printer TLS verification enabled.',
    'mqtt_legacy_required': 'Printer certificate lacks a required strict X.509 extension. With the independently verified dedicated printer leaf mounted, set AMS_MQTT_TLS_LEGACY_CERT=auto. Keep TLS verification enabled.',
    'mqtt_configuration': 'MQTT configuration invalid. Check the printer IP, serial, LAN access code and certificate settings in WebUI Settings or your environment configuration.',
    'mqtt_connection': 'MQTT connection unavailable. Check printer power, network access to port 8883 and verified TLS settings. AMS-Touch is retrying; inspect container logs if this persists.',
    'mqtt_authentication': 'Printer rejected MQTT authentication or connection. Confirm the printer WLAN LAN access code, not the Bambu account or container password.',
    'mqtt_subscription': 'Printer rejected MQTT report subscription. Confirm the exact printer serial and LAN access configuration.',
    'data_unwritable': 'Appdata is not writable by AMS-Touch. Mount a dedicated host directory read/write at /data, owned by UID:GID 10001:10001 (mode 0700). Prepare the directory on the host; do not recursively change existing data.',
    'data_storage': 'Appdata write failed. Check /data mount, permissions and available disk space before retrying.',
    'pelorus_tls': 'Bambu Studio HTTPS certificate verification failed. Configure trusted Pelorus CA and matching URL, or explicitly disable Pelorus TLS verification only on a trusted isolated LAN. This is separate from printer MQTT TLS.',
    'pelorus_tls_handshake': 'Bambu Studio HTTPS handshake did not complete. Wait for its HTTPS/Pelorus service to start, or check the mapped HTTPS port and network if this persists. TLS verification settings have not changed.',
    'pelorus_authentication': 'Bambu Studio rejected the WebUI credentials. Use the LinuxServer Bambu Studio CONTAINER CUSTOM_USER and PASSWORD, not the Bambu Lab account credentials.',
    'pelorus_configuration': 'Pelorus configuration invalid. Check the Bambu Studio container HTTPS URL ending in /api/pelorus, its WebUI credentials, and optional trusted Pelorus CA file.',
    'pelorus_connection': 'Cannot reach the Bambu Studio Pelorus API. Confirm Studio is running, Pelorus is enabled, and its mapped HTTPS address and /api/pelorus path are correct.',
    'pelorus_response': 'Bambu Studio Pelorus returned an unexpected response. Confirm Pelorus is enabled and the supported Bambu Studio desktop is available.',
}

class SetupError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(MESSAGES[code])

def regular_file(path, missing, unreadable):
    try:
        if not stat.S_ISREG(Path(path).stat().st_mode):
            raise SetupError(unreadable)
        with open(path, 'rb'):
            pass
    except (FileNotFoundError, NotADirectoryError):
        raise SetupError(missing) from None
    except OSError:
        raise SetupError(unreadable) from None

def data_problem(directory):
    """Prove the runtime user can create and unlink a file; never change ownership."""
    try:
        with tempfile.NamedTemporaryFile(prefix='.ams-touch-write-test-', dir=directory) as probe:
            probe.write(b'check')
            probe.flush()
    except (PermissionError, FileNotFoundError, NotADirectoryError, IsADirectoryError):
        return 'data_unwritable'
    except OSError as exc:
        # EROFS is another configuration/permissions problem, not just a full disk.
        import errno
        return 'data_unwritable' if exc.errno == errno.EROFS else 'data_storage'
    return None
