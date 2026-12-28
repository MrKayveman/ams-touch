"""Optional LAN MQTT telemetry with one read-only startup status request."""
import ipaddress
import json
import math
import os
import re
import secrets
import ssl
import socket
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from .printer_status import PrinterStatus
from .mqtt_slots import SlotReport
from .diagnostics import MESSAGES, SetupError, regular_file


@dataclass(frozen=True)
class Config:
    host: str
    serial: str
    access_code: str = field(repr=False)
    ca_file: str = ''
    verify: bool = True
    stale_seconds: int = 300
    check_hostname: bool = True
    legacy_cert: bool | str = False
    request_status_on_start: bool = False

    @classmethod
    def from_env(cls, env=None):
        env = os.environ if env is None else env
        enabled = env.get('AMS_MQTT_ENABLED', 'false').lower()
        if enabled == 'false':
            return None
        if enabled != 'true':
            raise ValueError('Invalid MQTT enable setting')
        # Require a private/local IPv4 address, not a cloud endpoint or discovery.
        host = ipaddress.IPv4Address(env.get('AMS_MQTT_HOST', ''))
        if not any(host in ipaddress.IPv4Network(n) for n in
                   ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')):
            raise ValueError('MQTT host must be a private IPv4 address')
        serial = env.get('AMS_MQTT_SERIAL', '')
        if not re.fullmatch(r'[A-Za-z0-9]{8,40}', serial):
            raise ValueError('Invalid printer serial')
        code = env.get('AMS_MQTT_ACCESS_CODE', '')
        code_file = env.get('AMS_MQTT_ACCESS_CODE_FILE', '')
        if code_file:
            if code:
                raise ValueError('Use only one access code setting')
            regular_file(code_file, 'mqtt_secret_missing', 'mqtt_secret_unreadable')
            try:
                code = Path(code_file).read_text().strip()
            except (OSError, UnicodeError):
                raise SetupError('mqtt_secret_unreadable') from None
        if not code or len(code) > 128 or any(c.isspace() for c in code):
            raise ValueError('Invalid access code')
        verify = env.get('AMS_MQTT_TLS_VERIFY', 'true').lower()
        if verify not in ('true', 'false'):
            raise ValueError('Invalid MQTT TLS setting')
        ca = env.get('AMS_MQTT_CA_FILE', '')
        if ca and verify == 'false':
            raise ValueError('CA file requires TLS verification')
        hostname = env.get('AMS_MQTT_TLS_CHECK_HOSTNAME', 'true').lower()
        if hostname not in ('true', 'false') or (verify == 'true' and hostname == 'false' and not ca):
            raise ValueError('Disabling hostname validation requires a dedicated trusted CA file')
        legacy = env.get('AMS_MQTT_TLS_LEGACY_CERT', 'auto' if ca and verify == 'true' else 'false').lower()
        if legacy not in ('true', 'false', 'auto') or (legacy == 'true' and (verify != 'true' or not ca)):
            raise ValueError('Legacy certificate compatibility requires verified TLS and a dedicated certificate file')
        stale = int(env.get('AMS_MQTT_STALE_SECONDS', '300'))
        if not 30 <= stale <= 3600:
            raise ValueError('Invalid telemetry expiry')
        # Default to a single snapshot request when automatic startup reading is enabled.
        # Explicit false preserves strictly passive MQTT, even with automatic reads.
        default_request = 'true' if env.get('AMS_AUTO_READ_ON_START', 'true').strip().lower() == 'true' else 'false'
        request = env.get('AMS_MQTT_REQUEST_STATUS_ON_START', default_request).strip().lower()
        if request not in ('true', 'false'):
            raise ValueError('Invalid MQTT startup status request setting')
        return cls(str(host), serial, code, ca, verify == 'true', stale, hostname == 'true',
                   'auto' if legacy == 'auto' and ca and verify == 'true' else legacy == 'true', request == 'true')



def _probe_peer(context, host):
    """TLS handshake only, no access code, no MQTT commands."""
    with socket.create_connection((host, 8883), timeout=4) as sock:
        with context.wrap_socket(sock, server_hostname=host) as peer:
            return peer.getpeercert(binary_form=True)


def _missing_extension(error):
    # A tested OpenSSL strict-extension failure only; never relax trust for
    # hostname, expiry, signature, chain, or unrelated validation failures.
    return getattr(error, 'verify_message', '') == 'CA cert does not include key usage extension'


def _auto_legacy_probe(context, cfg):
    """Return False only for temporarily unavailable transport; retry strictly."""
    context.verify_flags |= ssl.VERIFY_X509_STRICT
    try:
        _probe_peer(context, cfg.host)
    except ssl.SSLCertVerificationError as exc:
        if not _missing_extension(exc):
            raise SetupError('mqtt_certificate_invalid') from None
        try:
            pem = Path(cfg.ca_file).read_text(encoding='ascii')
            if pem.count('-----BEGIN CERTIFICATE-----') != 1 or pem.count('-----END CERTIFICATE-----') != 1:
                raise ValueError('dedicated leaf required')
            expected = ssl.PEM_cert_to_DER_cert(pem.strip())
            context.verify_flags &= ~ssl.VERIFY_X509_STRICT
            if _probe_peer(context, cfg.host) != expected:
                raise ValueError('peer differs from trusted leaf')
        except (OSError, ValueError, UnicodeError):
            # No relaxed context survives a failed pin/handshake check.
            context.verify_flags |= ssl.VERIFY_X509_STRICT
            raise SetupError('mqtt_certificate_invalid') from None
        print('MQTT telemetry: legacy certificate compatibility selected for the verified printer leaf.', flush=True)
    except ssl.SSLError:
        raise SetupError('mqtt_certificate_invalid') from None
    except OSError:
        return False
    return True


def tls_context(cfg):
    if cfg.ca_file:
        regular_file(cfg.ca_file, 'mqtt_certificate_missing', 'mqtt_certificate_unreadable')
    try:
        context = ssl.create_default_context(cafile=cfg.ca_file or None)
    except FileNotFoundError:
        raise SetupError('mqtt_certificate_missing') from None
    except PermissionError:
        raise SetupError('mqtt_certificate_unreadable') from None
    except ssl.SSLError:
        raise SetupError('mqtt_certificate_invalid') from None
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.check_hostname = cfg.check_hostname if cfg.verify else False
    if not cfg.verify:
        context.verify_mode = ssl.CERT_NONE
        return context, False
    if cfg.legacy_cert is True:
        context.verify_flags &= ~ssl.VERIFY_X509_STRICT
        print('MQTT telemetry: legacy certificate compatibility enabled.', flush=True)
    elif cfg.ca_file:
        # Host OpenSSL may disagree with the image's actual Python/OpenSSL.
        context.verify_flags |= ssl.VERIFY_X509_STRICT
        if cfg.legacy_cert == 'auto':
            if not _auto_legacy_probe(context, cfg):
                print('MQTT telemetry: initial TLS probe unavailable; retaining strict verification and retrying when reachable.', flush=True)
                return context, True
        else:
            try:
                _probe_peer(context, cfg.host)
            except ssl.SSLCertVerificationError as exc:
                raise SetupError('mqtt_legacy_required' if _missing_extension(exc) else 'mqtt_certificate_invalid') from None
            except ssl.SSLError:
                raise SetupError('mqtt_certificate_invalid') from None
            except OSError:
                pass # Paho will retry the connection with strict verification.
    return context, False


def temperature_unit_from_env(env=None):
    """Dashboard presentation only; the MQTT parser and API readings stay Celsius."""
    env = os.environ if env is None else env
    unit = env.get('AMS_TEMPERATURE_UNIT', 'C').strip().upper()
    if unit not in ('C', 'F'):
        print('AMS_TEMPERATURE_UNIT must be C or F; using Celsius.', flush=True)
        return 'C'
    return unit


def number(value, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        result = float(value)
    except (ValueError, OverflowError):
        return None
    return result if math.isfinite(result) and low <= result <= high else None


def parse_report(payload):
    """Extract only explicitly present fields for original AMS ID 0.

    Missing fields are deltas, invalid fields invalidate the corresponding value.
    The ordinal humidity grade is independent of actual RH; never estimate either.
    """
    if len(payload) > 1024 * 1024:
        return {}
    try:
        report = json.loads(payload)
        units = report['print']['ams']['ams']
    except (ValueError, TypeError, KeyError, RecursionError):
        return {}
    if not isinstance(units, list):
        return {}
    matches = [u for u in units if isinstance(u, dict) and
               type(u.get('id')) in (int, str) and str(u['id']) == '0']
    if len(matches) != 1:
        return {}
    unit = matches[0]
    values = {}
    if 'humidity_raw' in unit:
        values['humidity_percent'] = number(unit['humidity_raw'], 0, 100)
    if 'humidity' in unit:
        # Bambu Studio v02.09.02.62 AMSItem.cpp uses the original AMS index
        # directly; its hum_level5 icon is A (dry), hum_level1 is E (wet).
        level = number(unit['humidity'], 1, 5)
        values['humidity_grade'] = 'EDCBA'[int(level) - 1] if level is not None and level.is_integer() else None
    if 'temp' in unit:
        values['temperature_c'] = number(unit['temp'], 0, 100)
    return values


class Telemetry:
    def __init__(self, config=None, clock=time.monotonic, wall_clock=None):
        self.config = config
        self.clock = clock
        self.wall_clock = wall_clock or (lambda: datetime.now(timezone.utc))
        self.lock = threading.Lock()
        self.state = 'disabled' if config is None else 'connecting'
        self.values = {}
        self.last_read_at = None
        self.field_read_at = {}
        self.client = None
        self._status_request_attempted = False
        self.setup_error = None
        self._legacy_probe_pending = False
        self._last_legacy_probe = 0
        self._tls_context = None
        self.printer = PrinterStatus()
        self.slot_report = SlotReport()

    def transition(self, state):
        with self.lock:
            self.state = state
            self.values.clear()
            self.printer.clear()
            self.slot_report.clear()

    def invalidate_slot_snapshot(self):
        with self.lock:
            self.slot_report.clear("awaiting a new complete report after invalidation")

    def slot_snapshot(self):
        with self.lock:
            if self.state!='listening' or not self.config or not self.config.verify:
                return None
            return self.slot_report.snapshot(self.clock())

    def slot_snapshot_diagnostic(self):
        with self.lock:
            if not self.config: return "telemetry disabled"
            if not self.config.verify: return "TLS verification disabled"
            if self.state!="listening": return "MQTT not listening"
            return self.slot_report.diagnostic(self.clock())

    def printer_snapshot(self):
        with self.lock:
            result = self.printer.snapshot(self.state, self.clock())
            if result['admission'] == 'auto' and (not self.config or not self.config.verify):
                result['admission'] = 'manual'
            return result

    def snapshot(self):
        with self.lock:
            now = self.clock()
            result = {'status': self.state, 'humidity_percent': None, 'temperature_c': None,
                      'humidity_grade': None, 'last_read_at': self.last_read_at,
                      'field_read_at': dict(self.field_read_at)}
            if self.setup_error:
                result['diagnostic'] = MESSAGES[self.setup_error]
            elif self.state in ('disconnected', 'connection_rejected', 'subscription_rejected'):
                result['diagnostic'] = MESSAGES[{'disconnected':'mqtt_connection','connection_rejected':'mqtt_authentication','subscription_rejected':'mqtt_subscription'}[self.state]]
            if self.state != 'listening':
                return result
            for name, (value, timestamp) in self.values.items():
                if now - timestamp < self.config.stale_seconds:
                    result[name] = value
            if any(result[k] is not None for k in ('humidity_percent', 'temperature_c', 'humidity_grade')):
                result['status'] = 'live'
            elif self.values:
                result['status'] = 'stale'
            else:
                result['status'] = 'waiting'
            return result

    def ingest(self, topic, payload, retained=False):
        if not self.config or retained or topic != self.topic:
            return
        values = parse_report(payload)
        with self.lock:
            if self.state != 'listening':
                return
            now = self.clock()
            received = self.wall_clock().isoformat()
            self.printer.ingest(payload, now, received)
            self.slot_report.ingest(payload, now, received)
            for key, value in values.items():
                self.values[key] = (value, now)
                if value is not None:
                    self.field_read_at[key] = received
                    self.last_read_at = received

    @property
    def topic(self):
        return f'device/{self.config.serial}/report'

    def start(self):
        if self.config is None:
            return
        cfg = self.config
        context, self._legacy_probe_pending = tls_context(cfg)
        self._tls_context = context
        self._last_legacy_probe = time.monotonic()
        # Lazy import: optional telemetry cannot prevent existing GUI use.
        import paho.mqtt.client as mqtt
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                             client_id='ams-touch-' + secrets.token_hex(8),
                             clean_session=True, protocol=mqtt.MQTTv311)
        client.username_pw_set('bblp', cfg.access_code)
        if not cfg.verify:
            print('MQTT telemetry: WARNING TLS peer verification disabled; trusted LAN only.', flush=True)
        if cfg.verify and not cfg.check_hostname:
            print('MQTT telemetry: TLS certificate trust enabled; hostname check disabled.', flush=True)
        client.tls_set_context(context)
        client.tls_insecure_set(not cfg.verify or not cfg.check_hostname)
        client.reconnect_delay_set(min_delay=5, max_delay=120)
        client.on_connect = self._on_connect
        client.on_subscribe = self._on_subscribe
        client.on_disconnect = self._on_disconnect
        client.on_connect_fail = self._on_connect_fail
        client.on_message = self._on_message
        self.client = client
        client.connect_async(cfg.host, 8883, keepalive=60)
        client.loop_start()

    def _on_connect(self, client, userdata, flags, reason, properties):
        if reason.is_failure:
            self.transition('connection_rejected')
            return
        self.setup_error = None
        self._legacy_probe_pending = False
        self.transition('connecting')
        rc, _ = client.subscribe(self.topic, qos=0)
        if rc != 0:
            self.transition('subscription_rejected')

    def _on_subscribe(self, client, userdata, mid, reasons, properties):
        if len(reasons) != 1 or reasons[0].is_failure:
            self.transition('subscription_rejected')
            return
        self.transition('listening')
        self._request_initial_status(client)

    def _request_initial_status(self, client):
        """Exactly one best-effort status query per process, only after SUBACK.

        No control/setting commands, retries, retained publishes, or idle inference
        from the request itself. The normal fresh-report admission rules still apply.
        """
        with self.lock:
            if (not self.config or not self.config.verify or
                    not self.config.request_status_on_start or
                    self.state != 'listening' or self._status_request_attempted):
                return
            self._status_request_attempted = True
        try:
            # Fixed P1-series status query; never accept a caller-supplied topic or payload.
            result = client.publish(f'device/{self.config.serial}/request',
                                    json.dumps({'pushing': {'sequence_id': '0', 'command': 'pushall'}}),
                                    qos=0, retain=False)
            if result.rc == 0:
                print('MQTT telemetry: initial status snapshot requested; awaiting report.', flush=True)
            else:
                print('MQTT telemetry: initial status request unavailable; waiting for passive reports.', flush=True)
        except Exception:
            # Do not log remote details or interrupt the passive subscription.
            print('MQTT telemetry: initial status request failed; waiting for passive reports.', flush=True)

    def _on_connect_fail(self, client, userdata):
        if self.state not in ('connection_rejected', 'subscription_rejected', 'configuration_error'):
            self.transition('disconnected')
        # The printer may have been offline when the container started. Probe
        # on the MQTT thread between connection attempts, at most every 30 s.
        if self._legacy_probe_pending and time.monotonic()-self._last_legacy_probe>=30:
            self._last_legacy_probe = time.monotonic()
            try:
                self._legacy_probe_pending = not _auto_legacy_probe(self._tls_context, self.config)
            except SetupError as exc:
                self._legacy_probe_pending = False
                self.setup_error = exc.code
                print('MQTT telemetry: '+MESSAGES[exc.code], flush=True)
                self.transition('configuration_error')

    def _on_disconnect(self, client, userdata, flags, reason, properties):
        if self.state not in ('connection_rejected', 'subscription_rejected', 'configuration_error'):
            self.transition('disconnected')

    def _on_message(self, client, userdata, message):
        self.ingest(message.topic, message.payload, message.retain)

    def stop(self):
        if self.client is not None:
            self.client.disconnect()
            self.client.loop_stop()
            self.transition('disconnected')


def start_from_env(env=None):
    try:
        telemetry = Telemetry(Config.from_env(env))
        telemetry.start()
        if telemetry.config:
            if telemetry.config.verify and telemetry.config.request_status_on_start:
                print('MQTT telemetry: report subscription with one startup status request enabled.', flush=True)
            else:
                print('MQTT telemetry: passive report subscription enabled.', flush=True)
        return telemetry
    except Exception as exc:
        # Fixed categories only, never include exception text or credentials.
        code = (exc.code if isinstance(exc, SetupError) else
                'mqtt_certificate_invalid' if isinstance(exc, ssl.SSLError) else
                'mqtt_configuration')
        print('MQTT telemetry: setup failed. '+MESSAGES[code]+' GUI remains available.', flush=True)
        telemetry = Telemetry()
        telemetry.setup_error = code
        telemetry.transition('configuration_error')
        return telemetry
