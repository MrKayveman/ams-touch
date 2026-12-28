# Optional read-only AMS telemetry

## Why this exists

AMS-Touch was created to make filament profile and color changes accessible on
an older tablet without replacing Bambu Studio or requiring LAN-only mode.
Bambu Studio is still the only path AMS-Touch uses to manipulate filament
settings. GUI automation and exact pending-settings verification remain the exclusive write path. GUI readback is the default; optional post-commit MQTT readback is described below. Printer-status telemetry can now satisfy the idle portion of manual operation admission.

The original AMS has a humidity sensor, but the Studio interface may display
a qualitative indicator rather than the actual relative humidity percentage.
The local printer reports can contain the raw percentage and temperature.
Displaying them next to the four slot cards helps users monitor desiccant
condition without interacting with Bambu Studio, adding Home Assistant, or
operating a separate MQTT broker. They are environmental measurements within
the AMS, **not** a measurement of the moisture content of individual spools,
and not an independent indication that a printer is idle.

## Architecture and the read-only boundary

    Browser -- authenticated AMS-Touch WebUI --> existing AMS-Touch container
       GUI operations --> Pelorus --> Bambu Studio --> printer
       telemetry only <-- Paho MQTT client <-- printer LAN MQTT endpoint

The printer already provides an MQTT endpoint; AMS-Touch is only a client.
The optional component connects to one configured private IPv4 address on TCP
8883 using MQTT 3.1.1 over TLS, a random client identifier, a fresh session,
username `bblp`, and the printer's local access code. It subscribes at QoS 0
to exactly `device/<printer-serial>/report`. It never subscribes to wildcard
topics, performs discovery, talks to a cloud MQTT endpoint, or uses MQTT to
change any printer configuration or control a print. When initial status
requests are enabled and peer TLS verification is on, the sole application
PUBLISH is one fixed, non-retained QoS 0 `pushing.pushall` status query to
`device/<printer-serial>/request` after the first successful subscription.
This asks for a full status report rather than changing printer state.
There is no periodic polling, automatic retry of the request, or arbitrary
MQTT command interface. Normal MQTT connection, subscription, keepalive and
disconnect protocol packets are sent.

Read-only is an **application behavior**, not a guarantee of access-code
permissions: the printer may accept other requests from credentials that this
application holds. The code is not a broker enforcing a read-only ACL. No
additional Docker port, Docker socket, Home Assistant, MQTT broker, Bambu
cloud token, account credentials, certificate impersonation, or permissions
are required. The application does not modify the printer's network or
authorization settings. Do not disable protective firmware features to use it.

The client runs in the existing WebUI process on a background network loop.
It automatically reconnects with bounded backoff, re-subscribes on successful
connection, and receives reports the printer publishes. An initial status request, if enabled, is attempted at most once per process; reconnects remain passive.
It does not acquire the GUI operation lock. The authenticated API returns sanitized AMS readings and printer status/progress/slot indicators, never printer identifiers, credentials, filenames or raw messages. No readings, messages or credentials are stored
by the telemetry module. No telemetry is shared with the Internet. The
existing host-side container dependency and shutdown behavior are unchanged.

## Configuration

This feature is **off by default**, including for existing installations.
If disabled, it makes no MQTT connection and operations use on-demand inline manual confirmation.
Enable it only if you want the extra readings. On your Docker host, edit the
existing private `env.local` (never overwrite it with config.example).

| Environment variable | Default | Meaning |
| --- | --- | --- |
| AMS_MQTT_ENABLED | false | Set true to opt in. |
| AMS_MQTT_HOST | unset | Printer's own private IPv4 address, **not** the NAS or Studio IP. Only RFC1918 IPv4 addresses accepted. |
| AMS_MQTT_SERIAL | unset | Exact printer serial; case sensitive. |
| AMS_MQTT_ACCESS_CODE | unset | Local printer access code, **not** Bambu account or Pelorus password. On the P1S, find it on the printer's WLAN screen (see below). |
| AMS_MQTT_ACCESS_CODE_FILE | unset | Alternative mounted private secret file; use instead of the preceding variable, not both. |
| AMS_MQTT_TLS_VERIFY | true | Validate peer certificates; false is an explicit insecure compatibility option. |
| AMS_MQTT_CA_FILE | unset | Optional path inside the container to a trusted printer certificate/CA bundle. |
| AMS_MQTT_TLS_CHECK_HOSTNAME | true | Verify IP identity by default. With certificate verification enabled, false requires a dedicated CA file. |
| AMS_MQTT_TLS_LEGACY_CERT | auto with verified dedicated CA file, otherwise false | Strict runtime TLS first. Auto permits the known missing-key-usage-extension exception only when the relaxed verified handshake presents the exact trusted individual leaf. False forces strict; true explicitly opts in to legacy compatibility with verified TLS and dedicated certificate file. |
| AMS_MQTT_REQUEST_STATUS_ON_START | follows AMS_AUTO_READ_ON_START (default true) | With verified TLS, request one full status report after the first successful report subscription. Set false for strictly passive MQTT; explicit true enables the initial status query even when startup slot reading is disabled. Never sent if TLS verification is disabled. |
| AMS_MQTT_STALE_SECONDS | 300 | Maximum age of an individual field in seconds, 30–3600. |
| AMS_TEMPERATURE_UNIT | C | Display the AMS temperature in Celsius (C) or Fahrenheit (F), for all browsers using this container. The raw API temperature remains Celsius. |

Example (placeholders, not a real printer):

    AMS_MQTT_ENABLED=true
    AMS_MQTT_HOST=192.168.1.100
    AMS_MQTT_SERIAL=YOURPRINTERSERIAL
    AMS_MQTT_ACCESS_CODE=YOURPRIVATEACCESSCODE
    AMS_MQTT_TLS_VERIFY=true
    AMS_MQTT_STALE_SECONDS=300
    AMS_TEMPERATURE_UNIT=C

For native Unraid installations, the AMS-Touch template exposes the core MQTT settings under **Show more settings**. The [Unraid field-by-field defaults and tested P1S compatibility table](UNRAID-SETUP.md#4-optional-mqtt-defaults-vs-the-tested-original-p1s-setup) distinguishes the secure default values from the optional certificate-specific exceptions. Keep telemetry disabled until the printer IP, serial, LAN access code (or private access-code file), and certificate trust are configured. Certificate paths refer to files inside the AMS-Touch container; add a read-only Path mapping for any host certificate or secret file. The separate **Automatic startup read** option can then be enabled once the catalog exists and verified idle reports have been received. See [native template setup](PACKAGING.md#enable-mqtt-and-automatic-startup-reads-in-unraid).

### Find the local access code on a Bambu Lab P1S

1. On the P1S's physical screen, open the **WLAN** network settings and select your connected Wi-Fi network.
2. Select **Access Code** to display the printer's local access code.
3. Enter the displayed code as the value of `AMS_MQTT_ACCESS_CODE` in your private `env.local` file (or put it in the optional mounted access-code file described below). Copy the code exactly, including any leading zeros.

Find the printer IP and serial in its network/device settings or Bambu Studio. Leave cloud mode as it is; local telemetry may work
while cloud functionality remains enabled. Actual support depends on model,
firmware and network policy: not guaranteed. This version does not attempt any
authorization workaround. Never post the local access code or serial online.

To use an access-code file, remove AMS_MQTT_ACCESS_CODE from env.local, create
a private `mqtt-access-code.local` file containing only the code, uncomment
its read-only mount in compose.yaml, and set
`AMS_MQTT_ACCESS_CODE_FILE=/certs/mqtt-access-code`. Ensure the container's
UID 10001 can read it without exposing it to unrelated host users. This is
preferable to an environment variable, which Docker administrators can inspect.
Keep env.local, certificates, access-code files and private backups outside
source control and restrict host permissions. Do not paste full Docker inspect
or Compose config output into issue reports; either can contain secrets.

### TLS and printer identity

TLS is always used. Default verification checks the certificate chain and
the configured IP address. Some printers present a self-signed certificate
or one without an IP subject alternative name. To preserve certificate trust,
obtain the correct printer certificate or dedicated trusted CA through a
trusted process, verify its identity independently, mount it read-only as shown
in compose.yaml, and set AMS_MQTT_CA_FILE=/certs/printer-ca.pem. If that dedicated
certificate does not match the IP address, AMS_MQTT_TLS_CHECK_HOSTNAME=false
is an explicit exception; chain validation remains enabled, but names are no
longer checked. Do not use a general-purpose CA bundle with that exception.

#### Automated certificate setup on the Docker host

The recommended first-time path for Unraid/Linux Docker is the host-side [prepare-mqtt-certificate.sh](scripts/prepare-mqtt-certificate.sh) helper. It requires Bash, Docker CLI, GNU timeout/coreutils, and OpenSSL 3.x on the host. Download the script, review it, and supply the trusted Bambu Studio container name, the printer's private IPv4 address and exact serial (from its own device settings), and the existing dedicated AMS-Touch appdata directory:

```sh
curl -fsSL https://raw.githubusercontent.com/MrKayveman/ams-touch/main/scripts/prepare-mqtt-certificate.sh -o /tmp/prepare-mqtt-certificate.sh
bash /tmp/prepare-mqtt-certificate.sh bambustudio 192.168.1.100 YOURPRINTERSERIAL /mnt/user/appdata/ams-touch
```

A different installed CA path can be supplied as the optional fifth argument. The helper verifies the TLS handshake and independently validates the extracted leaf using only the installed Bambu Studio printer CA and the supplied serial. It detects if the verified leaf does not match the printer's IP or needs relaxed legacy X.509 extension checks, then prints the exact read-only mount and recommended environment variables. It refuses untrusted certificates, failed connections, public IPs, symlink destinations and silent certificate rotation. It does not require the MQTT access code, change printer settings, mount the Docker socket, change Docker configuration or restart a container. Keep verification enabled. If it fails, investigate the printer identity, network, installed CA or firmware rather than disabling verification. An existing different certificate must be reviewed and backed up before deliberately replacing it.

Apply the reported read-only Path mapping (`printer-leaf.pem` on the host to `/certs/printer-ca.pem` inside the container) and matching MQTT TLS variables. The host OpenSSL strict result is informational only. Keep the helper’s legacy=auto recommendation; AMS-Touch tests strict TLS in its own Python/OpenSSL runtime and only accepts the known exception for the exact trusted leaf. Verify live MQTT after recreating AMS-Touch. The following manual steps remain available for troubleshooting.

#### Tested secure setup using Bambu Studio's installed CA

For the original P1S/AMS tested with Python 3.13, the printer certificate's
common name was its serial number, not the IP. The following steps use
Bambu Studio's installed CA bundle to verify the specific printer and then
trust its individual certificate. Run from the AMS-Touch project on the host.
Replace the placeholders with local values; do not include your secrets in
a public issue or example.

1. Locate the installed Bambu Studio public CA bundle (container name may vary):

       docker exec bambustudio sh -c 'find /opt /usr/share /config -type f -name printer.cer 2>/dev/null'
       docker cp bambustudio:/opt/bambustudio/resources/cert/printer.cer ./printer-ca.pem

   Use the actual returned path if different. The path above is the tested
   LinuxServer container layout.

2. Verify the printer's certificate using the trusted bundle and serial.
   Only continue on successful verification; verify your printer identifiers
   independently from its device settings.

       PRINTER_IP=192.168.1.100
       PRINTER_SERIAL=YOURPRINTERSERIAL
       timeout 10 openssl s_client -connect "$PRINTER_IP:8883" \
         -CAfile printer-ca.pem -verify_hostname "$PRINTER_SERIAL" \
         -verify_return_error -brief </dev/null
       timeout 10 openssl s_client -connect "$PRINTER_IP:8883" </dev/null 2>/dev/null \
         | openssl x509 -out printer-leaf.pem
       openssl verify -CAfile printer-ca.pem -verify_hostname "$PRINTER_SERIAL" printer-leaf.pem

   Expect printer-leaf.pem: OK. Keep the bundle and leaf file private to the
   host project in the sense of avoiding accidental distribution or changes;
   they are public certificates, not private keys.

3. The non-root application (UID 10001) needs read access to the leaf
   certificate. Set `chmod 644 printer-leaf.pem`. Keep write access limited
   to the host administrator. Mount exactly the validated leaf certificate
   read-only under the existing service's volumes in compose.yaml:

       - ./printer-leaf.pem:/certs/printer-ca.pem:ro

4. Set the standard MQTT fields in env.local plus:

       AMS_MQTT_TLS_VERIFY=true
       AMS_MQTT_CA_FILE=/certs/printer-ca.pem
       AMS_MQTT_TLS_CHECK_HOSTNAME=false

   This uses the specific verified leaf as trust anchor, not a broad CA bundle.
   Python 3.13 supports partial-chain trust. Automatic legacy compatibility tests strict TLS in the container itself. If strict X.509 checks reject
   the known missing CA key usage extension, auto selects the compatibility
   exception only with the verified dedicated certificate:

       AMS_MQTT_TLS_LEGACY_CERT=auto

   Auto only disables the strict extension-validation flag after the known missing-extension error and an exact verified leaf match, **not** certificate
   validation or TLS encryption. Explicit true is also available for a separately validated certificate; false forces strict mode. A changed
   or renewed printer certificate must be verified again and replaced
   intentionally; do not download a replacement blindly. Recreate the service.

   A permission error at startup is not an authentication failure: check the
   public certificate mount and file mode before changing the access code.
   A connected/subscribed client can take a minute or longer to receive useful
   unsolicited AMS fields.

For a temporary test on an isolated, trusted printer LAN, a user may
explicitly set AMS_MQTT_TLS_VERIFY=false (omit AMS_MQTT_CA_FILE). This keeps
encryption but disables both certificate and identity validation. It **does
not protect against a malicious impersonating endpoint or man-in-the-middle**;
the access code could be exposed. It is never the default or an automatic
fallback. Prefer verified TLS, trusted network isolation, and restrict the
container's egress to the intended printer address. Do not expose the local
printer MQTT port or AMS-Touch WebUI to the Internet.

## Data and availability

The original single AMS is matched by ID 0 in the report's
`print.ams.ams` array. Only these fields are extracted:
- `humidity_raw`: actual relative humidity percent, 0–100 inclusive.
- `humidity`: firmware-reported ordinal index 1–5, mapped as 5=A, 4=B, 3=C, 2=D, 1=E for the original AMS. Invalid or missing index is never inferred from RH.
- `temp`: internal AMS temperature in degrees Celsius, accepted only over
  a conservative 0 to 100 range.

Numeric strings and numbers are accepted. Non-finite values, unsupported
sentinels outside those ranges and malformed field values are rejected.
A missing field does not overwrite a fresh value because reports may be
incremental; each field has an independent age measured from local receipt.
The ordinal `humidity` is not converted to percent or used as a fallback. The grade is drawn as text over our original droplet, never as a copied Studio asset.
There is no estimation or fabricated data, and multiple-AMS support is not
included. The droplet is original AMS-Touch SVG artwork; the fill height
tracks relative humidity and is not a reproduction of the Studio grade icon.

**Last Reading** is a third dashboard metric, beside humidity and temperature on wide compact displays. It displays the date and time of the last valid field received, in
the browser local timezone. When field receipt times differ, the most recent appears as the main date/time and each field is labeled separately underneath (RH, Temp, Grade). Browser polls, retained messages, malformed or
invalid values, and connection activity do not advance the timestamp. The last
valid receipt time remains visible when disconnected or stale, while numbers
and the grade disappear as appropriate. Receipt history resets on restart.
It is not a sensor acquisition timestamp or a guarantee of accuracy.

The browser polls the AMS-Touch state API approximately once per second while active.
The MQTT subscription receives unsolicited reports continuously; the printer decides
when to include AMS readings, with no fixed reporting interval promised. A new valid
field updates its receipt timestamp even if its numeric value has not changed.
The default five-minute expiry applies to each field separately, not to a polling
interval. The dashboard need not be open for the container to receive reports.

To display Fahrenheit, set `AMS_TEMPERATURE_UNIT=F` in your existing
`env.local` and recreate the AMS-Touch container (a simple restart will not reload
Compose environment variables). Use `C` for Celsius. The default is C; values are
case-insensitive, and an invalid value falls back to C with a startup warning.
The browser uses one decimal place; for example, 27.6 °C is 81.7 °F. This only
changes display formatting, not sensor data, MQTT, freshness or GUI operations.

The existing browser poll updates readings without rebuilding slot cards
or affecting assignments. The panel appears above slots on the overview;
it is hidden while editing a slot. A missing/invalid/stale reading displays
an em dash. The panel indicates connection/setup failure, waiting, or stale
data. During initial loading, reconnect or expiry the full panel displays a prominent status and waiting indicator rather than empty readings; error states do not show a loading animation. Previous valid receipt dates remain visible. Retained MQTT reports are ignored because their measurement age is
unknown. Disconnect clears both readings immediately, even if they were
recent. After reconnect, fresh unsolicited reports are required. No persisted
readings survive restart. The age limit reflects receipt time, not sensor
sample time, because the report does not necessarily include a sensor timestamp.

If the printer publishes only changes, a quiet sensor may become stale even
while the connection is healthy. Adjust the expiry if appropriate; the app
will never send a request to force a reading. Missing or stale measurements
are not evidence of low humidity, idle printer, or permission to edit.

## Troubleshooting and validation

1. Upgrade using DEPLOYMENT.md and test with MQTT disabled first. Existing
   port, data, catalog, GUI workflow and startup behavior should be unchanged.
2. Configure the variables and recreate only AMS-Touch from its existing
   Compose project. For live-follow setups use the same existing host helper
   after suspending the scheduler for the upgrade; re-enable the scheduler
   afterward. No Bambu Studio restart is required.
3. Open AMS-Touch on the familiar address. A waiting state should change to
   numeric readings only when a matching fresh report arrives. Check against
   an independent known report (or the printer UI if it exposes raw RH).
   Compare actual percentages, not a humidity grade.
4. Verify normal GUI read/assignment with idle confirmation. During a print,
   simply observe telemetry; do not trigger GUI operations or force a report.
5. With the printer idle, temporarily block only the telemetry connection
   or use a deliberately unreachable private IP for the test. Confirm the
   readings become unavailable and GUI operations remain unaffected if
   Studio is still connected. Restore the correct IP; expect fresh data
   after reconnection. Also test wrong serial and missing credentials.
6. Disable the option and recreate the service. Telemetry should disappear;
   no network subscription should be created.

Check `docker compose --env-file env.local logs --tail 80 ams-touch` for
sanitized configuration messages. For connection failure, check private IP,
access code, certificate trust and firewall reachability on TCP 8883; for
waiting or stale status, check exact serial and whether unsolicited reports
include ID 0 and humidity_raw/temp. Do not switch into LAN-only or developer
mode merely to make this optional feature work. If firmware or hardware
does not expose these fields, leave telemetry disabled.

## References and status

- Bambu Studio original AMS index display mapping: https://github.com/bambulab/BambuStudio/blob/v02.09.02.62/src/slic3r/GUI/Widgets/AMSItem.cpp#L220-L230 ; upstream level icons are 5=A and 1=E (reference only, not redistributed).
- Bambu Studio upstream source mapping raw humidity to percentage:
  https://github.com/bambulab/BambuStudio/blob/9d78c04efd9d0bb9354c1b7ee547a291c5d9f50e/src/slic3r/GUI/DeviceCore/DevFilaSystem.cpp
- Community protocol documentation (unofficial, may change):
  https://github.com/Doridian/OpenBambuAPI/blob/main/mqtt.md
- MQTT client library: https://eclipse.dev/paho/clients/python/

Live testing on the maintainer’s Unraid/P1S in cloud mode verified passive MQTT with certificate verification enabled and the explicit legacy certificate option. The original AMS returned 32% RH and temperatures around 27–28 °C, and later dashboard testing displayed the firmware grade D and last-receipt timestamp on the 1200×600 tablet. Mock tests cover stale, unavailable, and reconnect handling and Celsius/Fahrenheit conversion. Sustained printing, real reconnections, other printers and AMS variants, and full host-side regression testing remain outstanding. The feature is optional and disabled by default.

## Printer status and operation admission (0.1.4 preview)

The existing subscription also consumes explicitly present `gcode_state`,
`mc_print_stage`, `stg_cur`, `mc_percent`, `mc_remaining_time`,
`layer_num`, `total_layer_num`, `ams_status`, `ams.tray_now`,
`ams.tray_tar`, `ams_mapping` and `ams_mapping2`. Data is memory-only.
Status and individual numeric fields expire after 90 seconds independently
of the humidity/temperature timeout. Deltas do not replace omitted fields;
retained messages are ignored, disconnect clears printer data, and new jobs
clear previous progress. Percent is printer-reported (including preparation).
Remaining time is printer-reported minutes, not a countdown.

Observed P1S states: IDLE, PREPARE, RUNNING (stage 0 observed during
extrusion; other stages during preparation/finishing), PAUSE, FINISH and
FAILED (manual cancellation also reports FAILED). Unknown states are not idle.
Observed AMS movement codes 258–263 are shown as changing during active jobs;
specific mechanical sub-stages are not inferred. Slot indices 0–3 correspond
to Slots 1–4 (internal identifiers A1–A4); 255 was observed when unloaded. The current tray is a selected
filament indication, not proof of extrusion.

The mapping is advisory: a valid original-AMS mapping received while a
fresh terminal/idle state is known can be associated with the immediately
following active job within 120 seconds. Both mapping encodings must agree
if present. Clear mapping at terminal state, new preparation or reconnect;
do not assume a mapping will replay mid-print. Never use it to authorize
editing other slots in this preview. The maintainer confirmed Bambu Studio permits unused-slot editing while printing, but AMS-Touch has not yet implemented per-slot write authorization: automatic filament backup and missed-map behavior need independent validation. Tapping a busy slot opens a local message: selected or mapped slots are described as in use or reserved for the current print, and other slots as unavailable pending safe verification. The warning does not open an editor, issue any MQTT request, or submit a GUI operation.

The permanent idle checkbox is removed. Users initiate operations except for the default-enabled startup read described below, and must reserve Studio. Known PREPARE/RUNNING/PAUSE or fresh AMS movement
blocks any operation. Automatic admission requires verified TLS, fresh IDLE,
FINISH or FAILED, fresh print stage 1 and AMS status 0; FINISH/FAILED also
require fresh tray_now=255. Missing, stale, disconnected, unsupported or
unverified-TLS data require explicit on-demand manual verification. In v0.1.5, assignment Review uses a single Confirm & apply button when idle is verified; a distinct Confirm idle & apply button provides explicit manual verification when evidence becomes unavailable. No separate assignment checkbox is required. The sidebar shows the last valid gcode state and receipt time after it expires; it is explicitly stale, clears on reconnect, and does not change operation admission. No periodic MQTT request is published to refresh it. The single optional initial status query is not evidence of idle on its own. The user must still match the physical filament and reserve Studio. No automatic catalog refreshes or slot writes are triggered by MQTT.
Server checks again after obtaining the GUI lock and preflight, during
read/scan stages and before the single assignment commit; failed automatic
verification never silently downgrades to manual. A positive busy GUI
activity diagnostic also vetoes entry. The operator must still confirm the
physical filament and exclusive GUI usage on Review. No MQTT report or GUI
recognition guarantees a hardware interlock; do not start a print during
an operation. If an operation stops before commit, inspect and close the
unsubmitted material dialog without confirming, then read AMS again.

**Startup read (#17).** Enabled by default (including when omitted);
`AMS_AUTO_READ_ON_START=false` disables it. The feature performs a single
read-only GUI synchronization per AMS-Touch process start. It requires a
valid saved catalog, verified TLS MQTT and fresh idle/quiescent evidence
using the rules above, plus a read-only Pelorus desktop readiness check. It waits for up to ten minutes. With verified TLS
and the initial status request enabled, the client asks for one full status
snapshot after successful subscription; P1-series delta-only reports may
otherwise omit unchanged idle fields for a long time. It then waits for
the normal fresh, non-retained report evidence, with no repeated queries.
Set `AMS_MQTT_REQUEST_STATUS_ON_START=false` to remain strictly passive.
A manual operation
supersedes the waiting task. If no valid report arrives, MQTT is disabled,
the GUI vetoes the operation or a read fails, manually retry when safe.
The feature does not scan the catalog, submit settings, or run periodic
slot reads. Reserve Studio at each startup, or explicitly disable startup reads
in env.local and recreate the service. MQTT itself remains optional and off
by default; without verified MQTT, automatic startup reads are skipped.

Validation: captured single/multicolor jobs, paused/cancelled and completed
reports informed parser tests. Live integration, stale/disconnect recovery,
GUI classification and compact layout regression checks remain. The maintainer verified automatic startup reads on FrankenNAS and displayed the verified slots and stale-status manual fallback in the review screen.


## Experimental post-commit MQTT verification (0.1.5)

Set `AMS_MQTT_VERIFY_ASSIGNMENT=true` only after configuring certificate-verified
MQTT and the optional read-only preset directory (AMS_MQTT_PRESET_DIR=/presets).
The write still occurs exactly once through Bambu Studio, after existing admission,
focus and exact pending-settings checks. AMS-Touch discards its cached tray snapshot
after that click returns, waits for the material dialog to actually close, and
checks that the original main Studio window is focused and has no child dialogs.

A complete four-slot non-retained report newly received after that invalidation
may verify the requested slot when its identity resolves unambiguously through
the existing GUI catalog and local preset IDs, and its actual RGBA matches exactly.
There is no extra waiting for MQTT: an absent, incomplete, ambiguous, expired,
different or unverifiable report immediately falls back to the established GUI
readback. Success is labeled "Verified Slot N via MQTT." This is configuration
readback, not confirmation of the physical spool or a printer-side transaction ID.
No MQTT requests are sent by assignment or verification; saved snapshots
are cleared after the operation too. Default false; recreate after changing.


### Diagnostic refinements

When AMS_TIMING=true, a failed fast read or post-commit verification prints a
bounded diagnostic reason, never a full MQTT payload or raw printer identifiers.
The reason describes the currently available snapshot (or last invalidation),
so it is diagnostic rather than evidence of a write failure. For post-commit
verification, a complete fresh TLS-verified four-slot report is still required,
but only the requested tray needs to resolve to an exact catalog profile and
actual RGBA. Unrelated unresolved preset IDs no longer prevent a successful
verification of the changed slot. Full Read AMS still resolves all four.
Reports with any invalid or incomplete tray records are still rejected; no
delta merging, stale reuse, retries of writes, or MQTT publishing by readback.


### Optional system presets and late readback

System filament IDs can resolve through a separate read-only copy of the
installed BBL/filament directory, with AMS_MQTT_SYSTEM_PRESET_DIR and exact
AMS_MQTT_PRINTER_PROFILE (e.g. Bambu Lab P1S 0.4 nozzle). Select only the unique
compatible variant with the exact printer profile, follow its unique
inheritance chain to the explicit filament ID owner, and verify inherited
vendor, material, temperature range and exact existing GUI catalog identity.
No preset files are bundled. Duplicate identities across sources, cyclic or
missing inheritance, unknown model compatibility and mismatches fail closed.
See DEPLOYMENT.md for copying and updating the read-only mount.

With AMS_MQTT_VERIFY_DURING_READBACK=true, a second check runs after ordinary
GUI readiness/detection and before opening the readback dialog; a matching
new full report can avoid opening it. There is no extra fixed waiting and no
attempt to cancel a GUI operation already begun. If the report is still
missing, normal GUI readback proceeds. Complete four-tray report and
post-click invalidation requirements remain unchanged.
