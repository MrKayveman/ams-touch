# AMS-Touch

A lightweight, touch-first control panel for changing filament profiles and colors on a Bambu Lab P1S with one original four-slot AMS. Reuse an old tablet, or use a richer dashboard on a modern computer.

**v0.1.4 — printer status, availability and automatic startup reads.** [Latest release](https://github.com/MrKayveman/ams-touch/releases/tag/v0.1.4) · [Release notes](RELEASE-NOTES.md) · [Upgrade and rollback](DEPLOYMENT.md). Unofficial community project; not affiliated with Bambu Lab or LinuxServer.io. Tested on one printer and deployment. Not a replacement for Bambu Studio.

## Why AMS-Touch?

AMS-Touch started with a simple problem: I wanted to change filament profiles and colors on my Bambu Lab P1S without having to walk over to my computer every time I swapped a spool.

I had an old touchscreen tablet that I wanted to give a second life as a dedicated control panel next to the printer. I wanted to be able to select my existing custom Bambu Studio filament profiles directly from that screen, without navigating the full slicer interface. I couldn't find a solution that did what I wanted, so I decided to build one.

The goal is simple: make everyday filament changes more convenient, reuse hardware that might otherwise sit unused, and share the result as free and open-source software so others can benefit from it too.

## Screenshots

The AMS Overview screenshot reflects the updated v0.1.3 dashboard. Other screenshots show earlier versions of the setup and filament selection interface.

### Initial Setup
![Initial Setup](screenshots/initial-setup.png)
### AMS Overview
![AMS Overview](screenshots/main-interface.png)

### Manufacturer Selection
![Manufacturer Selection](screenshots/manufacturer-selection.png)

### Filament Profile Selection
![Filament Profile Selection](screenshots/filament-selection.png)

## Features

- Four AMS slot cards with profile and color readback.
- Tap a slot, then choose a manufacturer, filament, color and review the assignment.
- Discover the available filament catalog, including compatible custom profiles exposed by Bambu Studio; keep it in persistent storage.
- Name-based RGB suggestions and remembered color preferences.
- Lite and Enhanced presentation modes, plus an optional compact landscape layout; preferences are local to each browser. Both use the same operation navigation: a left sidebar on wider screens and top controls on narrow screens. Lite avoids the extra client-side visual effects for older tablets; Docker handles the same backend in either mode.
- Progress updates, shared operation lock, exact pending settings checks, one commit attempt and verified Bambu Studio readback.
- Optional faster keyboard and accessibility scrollbar paths. No additional packages installed in Bambu Studio.
- Guarded automatic Device-tab navigation and recognized dialog dismissal before confirmed WebUI operations.
- Last-known AMS slot snapshot restored read-only after restart, configurable catalog due interval, and optional same-host boot-policy or live container-state following.
- Optional local, passive MQTT AMS humidity percentage, firmware grade, temperature (Celsius or Fahrenheit via `AMS_TEMPERATURE_UNIT`) and last reading date/time; no separate broker or Home Assistant. See [MQTT telemetry guide](MQTT-TELEMETRY.md).
- Passive printer status, print progress, layer count, remaining time and advisory AMS slot mapping; fresh idle/quiescent evidence replaces the permanent checkbox. Manual confirmation remains available when MQTT cannot establish idle.

## How it works

```text
Browser -> AMS-Touch container -> authenticated HTTPS Pelorus API
         -> stock LinuxServer Bambu Studio container -> connected printer
```

AMS-Touch uses deterministic accessibility queries, visual icon detection and guarded GUI actions. No LLM service, API key, Docker socket, privileged container or additional Bambu Studio packages are needed for filament operations. Optional telemetry subscribes directly to the printer’s local MQTT report topic, without publishing any printer commands. It is off by default and never replaces the GUI path or physical filament review. See [MQTT-TELEMETRY.md](MQTT-TELEMETRY.md) for architecture, security, credentials, configuration and limitations. Both containers must stay available; reserve the Bambu Studio GUI while an operation is running.

## Compatibility

Live tests used an x86-64 Unraid host, a P1S (firmware reported as 01.10.00.00), one original AMS and an external spool, and an English X11 LinuxServer Bambu Studio session with Selkies 2.3.0 (image build dated 2026-12-04). A 32-bit ARM touchscreen browser and desktop browser worked with earlier versions of the touch UI; the earlier compact 1024×600 layout passed offline Chromium tests. The v0.1.3 sidebar and telemetry dashboard were also exercised on the maintainer’s 1200×600 tablet; other screen sizes remain unvalidated in this release. The browser device and container host need not share an architecture. Other printers, multiple AMS units, empty/RFID-specific slot layouts, non-English interfaces and other Bambu Studio releases are not validated. Only Slots 1–4 are editable (internal API/CLI/cache identifiers remain A1–A4); the external spool icon is used for detection, not editing.

## Install

### 1. Prepare Bambu Studio

Install [LinuxServer Bambu Studio](https://docs.linuxserver.io/images/docker-bambustudio/) using its normal persistent `/config` mount. Preserve existing data when upgrading. Configure these supported environment variables in its container template:

| Variable | Value |
|---|---|
| `PELORUS` | `true` |
| `PIXELFLUX_WAYLAND` | `false` |
| `CUSTOM_USER` | Create a username here |
| `PASSWORD` | Create a password here |

Use the normal HTTPS port (3001 by default) and keep the container running. Once the container is running, open the Bambu Studio WebUI, install the Bambu Network plug-in when prompted, and sign in to your Bambu Lab account. Connect your printer to Bambu Studio and verify that it is accessible before proceeding. These steps are required for AMS-Touch to work with this configuration.

**Required: Bambu Studio must be running, connected to the intended printer, and reserved for AMS-Touch throughout each operation.** AMS-Touch attempts to close recognized blocking dialogs (About, known retrieval information, and Materials Setting via its non-committing Close control), then navigates to Device when needed and verifies the AMS. Unknown dialogs, ambiguous navigation, and unavailable AMS stop the operation. Closing known dialogs may discard unsaved edits; finish or discard them before reserving the GUI. If recognition fails, close dialogs manually and select Device. **Do not expose Pelorus publicly: it can control the graphical session and run commands.**

### 2. Configure AMS-Touch

Download the source ZIP from [GitHub Releases](https://github.com/MrKayveman/ams-touch/releases) and extract it. For upgrades, preserve your existing configuration and data using [DEPLOYMENT.md](DEPLOYMENT.md). For a new installation, run from the extracted project directory on the Docker host:

```sh
mkdir -p data
sudo chown 10001:10001 data
chmod 700 data
umask 077
cp config.example env.local
chmod 600 env.local
```

On an Unraid root shell, omit `sudo`. Edit `env.local` with your own host address and credentials. The WebUI credentials are separate from Bambu Studio's credentials. Use a unique WebUI password of at least 12 characters. `AMS_BIND_IP` should be a trusted LAN interface address, or leave it as `127.0.0.1` for a local HTTPS reverse proxy.

**Choose your preferred temperature units during initial setup.** In `env.local`, explicitly review and set:

| Variable | Value |
|---|---|
| `AMS_TEMPERATURE_UNIT` | `C` for Celsius (default, e.g. 27.6 °C) or `F` for Fahrenheit (e.g. 81.7 °F). |
| `AMS_AUTO_READ_ON_START` | `true` (default, including when omitted) for one read-only startup sync with verified MQTT and reserved Studio; `false` to disable. |
| `AMS_MQTT_ENABLED` | `false` (default) or `true` to enable optional humidity, temperature and printer status telemetry. See [MQTT-TELEMETRY.md](MQTT-TELEMETRY.md) for the required printer credentials and certificate trust setup. |

Temperature units are a container-wide display preference only. Choose them now even if telemetry is disabled; the preference will apply whenever telemetry is enabled. To change the choice later, edit `env.local` and recreate the AMS-Touch service using your normal launch method below (a simple container restart does not reload its environment). Raw MQTT/API temperatures remain Celsius.

To change the catalog refresh interval, set `AMS_CATALOG_REFRESH_MINUTES` in `env.local` (whole minutes, 0–525600). The default is 30 if omitted; for example, 360 means six hours, 1440 means daily, and 0 disables recurring due reminders for a valid catalog. Initial setup and manual refresh remain available. Invalid values stop the service with a configuration error. Recreate the container after editing the environment with the appropriate launch command below; no code rebuild is necessary for an interval-only change. This setting controls when the catalog is marked due, not unattended GUI scans.

The example configuration sets `PELORUS_TLS_VERIFY=false` to accommodate the self-signed HTTPS certificates commonly used by local Bambu Studio containers. HTTPS traffic remains encrypted, but the server's identity is not verified, leaving the connection vulnerable to interception or impersonation. Use this setting only on a trusted, isolated local network. **Enable certificate verification whenever possible.** Set `PELORUS_TLS_VERIFY=true` and, for a self-signed certificate, supply an appropriately trusted certificate/CA using `PELORUS_CA_FILE` and a read-only bind mount (see the `compose.yaml` comment). If `PELORUS_TLS_VERIFY` is omitted, AMS-Touch defaults to `true`. Do not share env files. Docker administrators can inspect environment variables.

**Automatic Read AMS on container start (#17).** Enabled by default, including on upgrades that omit `AMS_AUTO_READ_ON_START`. Reserve Bambu Studio for AMS-Touch whenever its container starts, including when the host-side follower starts it. If Studio is not reserved, explicitly set `AMS_AUTO_READ_ON_START=false` before launching. A valid existing catalog and certificate-verified MQTT configuration are required. The WebUI stays available while waiting up to ten minutes for fresh idle/quiescent reports. Once eligible, the ordinary GUI read workflow reads all four slots once; no filament settings are submitted and no catalog scan is triggered, even if the catalog is due. A new installation still requires manual initial catalog setup, which already reads the slots. Manual operations take precedence over a waiting startup read. A blocked GUI, lost idle evidence or failed read leaves editing locked and requires manual retry; there is no automatic retry of an attempted read. No ongoing periodic AMS read is enabled. Do not use Studio concurrently or start a print during a read. Set the option back to `false` and recreate the container to disable it.

### 3. Build and launch

```sh
docker compose --env-file env.local up -d --build
docker compose --env-file env.local logs -f ams-touch
```

This builds from source; no published registry image is required.

**Container startup and dependency modes (same Docker host).** Set the following in
`env.local`; the default/migration-safe mode is `explicit`:

| `AMS_RESTART_MODE` | Behavior |
| --- | --- |
| `explicit` | Independent startup; retain your chosen `AMS_RESTART_POLICY` (default `unless-stopped`). No automatic following. |
| `follow` | Reconcile Bambu Studio's boot policy when you run the host helper. With an Unraid Auto Start list present, enabled means `always`, disabled means `no`. On other Docker hosts, inherit `always` / `unless-stopped`, or use `no`. |
| `live` | A scheduled host-side follower starts/stops AMS-Touch to match Bambu Studio's actual container state. Sets and persists the independent Docker restart policy to `no`. |

For either follow mode, edit `env.local` to set the selected mode (replace an
existing entry, or add it if absent). Then run on the **Docker host**, not in a
container:

```sh
sh scripts/compose-up.sh bambustudio
```

Substitute your actual Bambu Studio container name. If you use a custom
Compose project name, use the same `COMPOSE_PROJECT_NAME` environment variable
for the helper and scheduler that you use for deployment (or configure it in
env.local). Do not export `AMS_RESTART_MODE` or `AMS_RESTART_POLICY` from the
shell; edit env.local instead. The helper atomically persists the resolved
policy in env.local, so future regular Compose builds do not revert it.
It refuses ambiguous configuration rather than overwriting unrelated settings.
Back up env.local before changing modes. Legacy env.local without a mode is
treated as explicit; a previous `AMS_RESTART_POLICY=no` is not automatically
overridden.

- **Boot following:** rerun the helper after changing Bambu Studio's Auto Start
  setting or engine restart policy. On Unraid, `always` allows AMS-Touch to
  restart after an explicit stop followed by a Docker daemon/host restart.
  An explicit stop suppresses engine restarts until Docker restarts or the
  container is manually started. Unraid's own Auto Start list is authoritative
  when present; the helper only reads it. There is no startup ordering guarantee.
- **Live following:** after setting `AMS_RESTART_MODE=live`, disable AMS-Touch's
  separate Unraid Auto Start toggle (leave Bambu Studio's toggle as desired).
  Run the helper above to build/create AMS-Touch without unconditionally
  starting it and reconcile once. Then schedule this command on the host,
  preferably every minute (Unraid User Scripts, Custom schedule `* * * * *`,
  or an equivalent persistent host scheduler):

  ```sh
  cd /path/to/ams-touch
  sh scripts/follow-bambu.sh bambustudio
  ```

  Use the deployed source directory and matching Compose project. The host
  needs Docker Compose and `flock`. The follower does not run inside AMS-Touch.
  There can be a delay of up to the scheduler interval (plus startup time).
  It does not create missing containers, start/stop Bambu Studio, click Studio,
  or read/write filament settings. Missing, restarting, paused or uncertain
  containers cause deferral; when Bambu Studio is confirmed stopped, the
  follower stops a running AMS-Touch. If Bambu Studio is running, an explicitly
  stopped AMS-Touch will be started again at the next reconciliation.
  A running Bambu Studio container does not guarantee the printer or GUI is
  ready; ordinary confirmed manual operations remain required.
  Pause/disable the host schedule before maintenance, changing modes, or
  intentionally keeping AMS-Touch stopped. For live-mode rebuilds, rerun the
  helper rather than unconditional `compose up -d`.

No helper edits Unraid's global Auto Start list or mounts the Docker socket
inside AMS-Touch. No unattended GUI reads or assignments are enabled.
Keep credentials and appdata in persistent storage, not /tmp.

Open `http://YOUR-LAN-IP:8080/` using the configured WebUI credentials (or access through a trusted HTTPS reverse proxy). **HTTP Basic credentials travel unencrypted on HTTP.** Prefer HTTPS, restrict access to trusted devices, and never expose either service directly to the internet.

### 4. Use the panel

**Before starting setup, refreshing the catalog, reading AMS, or applying settings, confirm that the printer is idle (not printing or paused) and that Bambu Studio is reserved for AMS-Touch.** With fresh verified MQTT idle and quiescent AMS evidence, click Read AMS or Refresh catalog directly. Otherwise an inline one-operation manual idle/reserved-GUI confirmation appears; known active states block operations. Assignments retain the physical filament and GUI reservation review. Automatic navigation is available for recognized English toolbar layouts; the WebUI attempts Device navigation only before an operation and waits for verified AMS visibility. If readiness cannot be verified, the operation stops. The CLI diagnostics and manual CLI commands still require Device to be selected manually.

1. With the printer idle and Bambu Studio reserved, the first-run setup screen requires **Refresh filament catalog**. Confirm the printer is idle and Bambu Studio is reserved, then start the scan. Read/assign operations remain blocked during setup. A successful refresh automatically reads all four AMS slots under the same GUI lock and idle confirmation. If catalog discovery fails, correct the upstream UI and retry. If only the AMS read fails, the saved catalog is retained and Read AMS can be used to retry. Existing valid catalogs skip setup.
2. Verify all four displayed slots. After a restart, the last complete saved snapshot (if available) is displayed with its timestamp and explicitly marked unverified. Confirm the printer is idle and click **Read AMS** before editing any slot, unless the automatic startup read has already verified all four. A failed read retains the saved snapshot but does not unlock editing. Startup reads are enabled by default but require verified idle MQTT and a valid existing catalog, as described in the setup section; automatic assignment never occurs. Manual WebUI catalog refresh also reads the four slots automatically.
3. Physically load the intended, printer/AMS-compatible filament. Tap a slot, choose manufacturer and profile, and review the suggested color or choose one yourself.
4. On Review, confirm the filament matches and the GUI is reserved; also confirm idle if automatic verification is unavailable. Apply once. Wait for verified readback. Never change an active or paused print's material settings.
5. During an active print, the slot cards remain visible and tappable for an explanation. Tapping a selected or job-reserved Slot 1–4 displays a warning that the slot is in use or required later in the print. Other protected slots display an availability warning; no settings are submitted. Bambu Studio permits editing unused slots during a print (maintainer-confirmed), but this preview does not yet grant that permission because complete job mapping and automatic backup eligibility must be established.
6. Select **Lite** and **Compact panel** on small touchscreens if desired. These preferences do not affect other browsers.

## Optional AMS environment readings

Enable the local, read-only MQTT subscriber if you want actual AMS relative humidity and temperature on the dashboard without Home Assistant. The default is disabled; existing installs need no configuration changes. This uses the printer’s own LAN MQTT endpoint, not a broker you install. See [MQTT-TELEMETRY.md](MQTT-TELEMETRY.md) before enabling it, including TLS verification and credential storage. Humidity readings remain independent of printer state. Fresh printer and AMS state may authorize the idle portion of a manually initiated operation; this is not a hardware safety interlock.

## Safety and limitations

- Keep the printer idle throughout operations, reserve Bambu Studio and verify material compatibility. The MQTT check is passive and cannot guarantee exclusive printer access; the GUI diagnostic is only a secondary positive-busy veto. Never use unattended.
- Readback is Bambu Studio's reported configuration, not independent hardware telemetry. A commit can succeed even if readback fails. If unverified or aborted, inspect Bambu Studio, resolve any dialog, read the AMS again and verify the physical spool. Do not blindly resend a write.
- Catalog discovery relies on the upstream UI and is not guaranteed exhaustive. The catalog is marked due after the configured `AMS_CATALOG_REFRESH_MINUTES` interval from its last successful synchronization; the WebUI shows the last sync and next due time (or manual-only mode). Refresh remains manually initiated; unattended idle-only scanning is not yet implemented. Do not refresh while printing or paused, and do not start a print during a scan. A due timestamp never authorizes GUI interaction by itself. The last valid catalog is retained if a scan fails.
- The shared lock covers current AMS-Touch operations using the same local data directory; it cannot lock out manual Bambu Studio interaction or old builds. Never remove the lock file while any instance is active.
- RGB colors are approximate; alpha/translucent color editing is not implemented. Generic profiles may not have a meaningful color suggestion. Learned overrides are profile-specific.
- The optimization flags in `config.example` reflect the live-tested English X11 setup. Disable unsupported flags and resolve any unexpected UI state before a new operation. No automatic replay of a failed write. Upstream updates may require changes to automation.
- Do not stop the service while an operation is running. Use a dedicated local host/network and keep both services updated. This preview has not undergone a professional security audit.

## Troubleshooting

```sh
docker compose --env-file env.local logs --tail 100 ams-touch
```

**If initial setup, catalog discovery, or AMS reading fails, check Bambu Studio's screen first.** Close any open dialogs (including About Bambu Studio), return to Device, and verify that one AMS plus external spool is visible and the printer is idle before retrying a read-only operation. If an assignment failed or its outcome is uncertain, inspect the current settings and read back the AMS before considering another write; do not blindly retry. For a stale browser page, refresh or clear site data. To diagnose performance set `AMS_TIMING=true` and recreate the service. Use `AMS_ALT_HEX=false`, `AMS_ALT_SELECT=false`, `AMS_FAST_COLOR=false`, or `AMS_DIRECT_SCROLL=false` for compatibility if shortcuts or native scrolling fail. Disable experimental features before starting a new operation, not during a transaction.

## Roadmap

See [ROADMAP.md](ROADMAP.md). Initial scope is single-AMS manual operation; automatic idle-only catalog refresh ([#2](https://github.com/MrKayveman/ams-touch/issues/2)), wider AMS telemetry compatibility (core humidity percentage and temperature implemented in 0.1.3 for the tested original AMS, [#14](https://github.com/MrKayveman/ams-touch/issues/14)), touch-friendly picker and automatically ranked frequently used profiles ([#15](https://github.com/MrKayveman/ams-touch/issues/15)), filament cloning, RGBA, wider printer support and registry/Unraid distribution are planned.

## Development

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -p 'test_*.py'
node tests/test_search.js
node tests/test_mode.js
node tests/test_navigation.js
node tests/test_idle_confirm.js
node tests/test_slot_notice.js
```

Optional browser tests use Playwright and Chromium with mock API responses (`python tests/browser_display.py`). They do not contact the printer. Contributions and reproducible bug reports are welcome. Remove credentials, printer identifiers and private profile data from any logs or screenshots you share.

## Development and AI Disclosure

AMS-Touch was developed with extensive assistance from OpenAI's ChatGPT.

AI was used to assist with software architecture, code generation, debugging, automated testing, and documentation. The project's direction, feature requirements, design decisions, and real-world testing were led by the project's maintainer.

While considerable effort has been made to test and validate the generated code, bugs and unexpected behavior may still exist. Community contributions, code reviews, and constructive feedback are welcome.

This project is also an experiment in what can be accomplished through collaboration between a human with a technical background and artificial intelligence.

## Credits and licensing

AMS-Touch is licensed under the GNU Affero General Public
License v3.0 (AGPL-3.0).

See [LICENSE](LICENSE) for the full license terms and
[THIRD_PARTY.md](THIRD_PARTY.md) for upstream attribution.

Built using:

- [Bambu Studio](https://github.com/bambulab/BambuStudio)
- [LinuxServer's Bambu Studio image](https://github.com/linuxserver/docker-bambustudio)
- [Pelorus](https://github.com/linuxserver/pelorus)
- AT-SPI
- xdotool
- Python
- NumPy
- OpenCV

AMS-Touch is an independent community project and is
not affiliated with or endorsed by Bambu Lab.

## Support the project

AMS-Touch started as a way to give an old touchscreen a
second life.

If it helps you and you'd like to buy the developer a
spool of filament, voluntary donations are appreciated,
never required.

There are no paid feature tiers.

[![Donate with PayPal](https://img.shields.io/badge/Donate-PayPal-00457C?style=for-the-badge&logo=paypal)](https://www.paypal.com/donate/?hosted_button_id=MS4TB9SNYP3G4)

Thank you for supporting independent open-source development!

### Experimental print activity diagnostic

From the running AMS-Touch container, run `docker compose --env-file env.local exec -T ams-touch python -m ams_touch activity` with Bambu Studio on Device. The read-only diagnostic uses the SVG-derived active Pause/Stop/Resume geometry and colors, and does not click controls. `running` and `paused` indicate matched icon pairs; `busy` indicates an uncertain active-control candidate; `unknown` includes disabled or absent controls, preparation, unavailable desktop, and unsupported layouts. **Unknown is not idle.** The diagnostic also attempts OCR of the current and target nozzle temperatures in the known wide Device layout. Active Pause/Stop and current temperature above 200°C give high confidence of printing; the icon pair remains active evidence at lower or unreadable temperatures. Heat alone means busy/uncertain, never idle. The GUI diagnostic alone does not authorize startup readback or automatic catalog refresh. See [ACTIVITY-TEST.md](ACTIVITY-TEST.md) for test instructions. It requires real-world validation, including different DPI/themes and printer states. Geometry reference: [Bambu Studio v02.09.02.62 print control SVGs](https://github.com/bambulab/BambuStudio/tree/v02.09.02.62/resources/images).

