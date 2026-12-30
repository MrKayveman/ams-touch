# AMS-Touch

A lightweight, touch-first control panel for changing filament profiles and colors on a Bambu Lab P1S with one original four-slot AMS. Reuse an old tablet, or use a richer dashboard on a modern computer.

**No printer modifications required.** AMS-Touch works with stock Bambu Lab firmware and standard cloud connectivity on the supported P1S/AMS setup. No firmware flashing, hardware modifications, developer mode, or LAN-only mode required. Filament profile and color changes are performed through Bambu Studio.

For first-time configuration, a desktop or laptop with a keyboard is recommended. Once setup and the initial catalog refresh are complete, the everyday filament-management dashboard is designed for touchscreen use.

**v0.2.0 — easier first-run setup and reliable startup.** [Releases](https://github.com/MrKayveman/ams-touch/releases) · [Release notes](RELEASE-NOTES.md) · [Upgrade and rollback](DEPLOYMENT.md). Unofficial community project; not affiliated with Bambu Lab or LinuxServer.io. Tested on one printer and deployment. Not a replacement for Bambu Studio.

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

## Touchscreen filament picker (v0.1.5)

- Tap a slot, then choose the manufacturer (e.g. INLAND), the material family (e.g. PLA) and the labeled filament tile (e.g. INLAND PLA Black). All entries come from the locally scanned Bambu Studio catalog; no fabricated profiles or hard-coded manufacturer list.
- Material families are inferred from names. PLA+, Silk, CF, and other variants keep their exact catalog names. Unknown or ambiguous families appear under Other. Search all manufacturers or Browse all profiles to bypass the family grouping.
- Known or remembered colors show a swatch and open Review directly. Profiles with no reliable color suggestion have a neutral tile and open Adjust color. Review lets you adjust the color or use a manual HEX value, and optionally remember it. Nothing is submitted before explicit confirmation and Apply settings.
- Frequently Used is pinned first in the manufacturer grid, opening a dedicated page of up to six previous selections, ranked by successful verified change count, then most recent use. Counts distinguish manufacturer, exact profile and RGB. Failed, unverified or no-change assignments do not count. No previous history is invented, and only entries still in the catalog appear. When no history exists yet, the shortcut explains how to build it.
- History is stored only in the existing persistent data directory, as `/data/filament-usage.json`. No analytics or network reporting is added. Reset frequently used clears only that file's history after confirmation, not the catalog, colors or slot settings. Keep the data volume mounted across upgrades.
- The same printer admission, operator responsibility for matching physical filament, GUI lock, pending setting checks and verified readback remain in place. Mid-print editing is still blocked, even for unused slots, until separately validated.


## Features

- Four AMS slot cards with profile and color readback.
- Tap a slot, choose a manufacturer, a material family and a labeled color tile, then review the exact profile and color before applying. Frequently Used shortcuts rank previous verified changes.
- Discover the available filament catalog, including compatible custom profiles exposed by Bambu Studio; keep it in persistent storage.
- Name-based RGB suggestions and remembered color preferences.
- Lite and Enhanced presentation modes, plus an optional compact landscape layout; preferences are local to each browser. Both use the same operation navigation: a left sidebar on wider screens and top controls on narrow screens. Lite avoids the extra client-side visual effects for older tablets; Docker handles the same backend in either mode.
- Progress updates, shared operation lock, exact pending settings checks, one commit attempt and verified Bambu Studio readback.
- Optional faster keyboard and accessibility scrollbar paths. No additional packages installed in Bambu Studio.
- Guarded automatic Device-tab navigation and recognized dialog dismissal before confirmed WebUI operations.
- Last-known AMS slot snapshot restored read-only after restart, configurable catalog due interval, and optional same-host boot-policy or live container-state following.
- Optional local MQTT AMS humidity percentage, firmware grade, temperature (Celsius or Fahrenheit via `AMS_TEMPERATURE_UNIT`) and last reading date/time; no separate broker or Home Assistant. See [MQTT telemetry guide](MQTT-TELEMETRY.md).
- Passive printer status, print progress, layer count, remaining time and advisory AMS slot mapping in a separate section at the bottom of the left operations sidebar (below top controls on narrow displays); fresh idle/quiescent evidence replaces the permanent checkbox. Manual confirmation remains available when MQTT cannot establish idle. When printer status expires, the sidebar displays its last known state and original receipt timestamp marked stale and unverified; this historical state never provides automatic write authorization. It is cleared at reconnect.

## How it works

```text
Browser -> AMS-Touch container -> authenticated HTTPS Pelorus API
         -> stock LinuxServer Bambu Studio container -> connected printer
```

AMS-Touch uses deterministic accessibility queries, visual icon detection and guarded GUI actions. No LLM service, API key, Docker socket, privileged container or additional Bambu Studio packages are needed for filament operations. Optional telemetry subscribes directly to the printer’s local MQTT report topic. When enabled for verified startup reading, it sends one read-only status snapshot query after subscription, then monitors passively; it never publishes printer control or filament-setting commands. It is off by default and never replaces the GUI path or physical filament review. See [MQTT-TELEMETRY.md](MQTT-TELEMETRY.md) for architecture, security, credentials, configuration and limitations. Both containers must stay available; reserve the Bambu Studio GUI while an operation is running.

## Compatibility

**Server platform:** AMS-Touch is intended for Linux-based Docker deployments using the LinuxServer Bambu Studio container and Pelorus. Its guarded GUI automation depends on Linux accessibility interfaces (AT-SPI), virtual desktop behavior, and the Linux Bambu Studio color chooser. Native Windows Bambu Studio is not supported: its color chooser and GUI behavior differ, even if AMS-Touch itself runs in Docker. The only live-validated Docker host is x86-64 Unraid. Other Linux Docker hosts (such as Debian or Ubuntu) may work with the same upstream container but have not been validated. Docker Desktop/WSL2 on Windows using Linux containers is untested and is not a supported configuration; it must not be confused with controlling native Windows Bambu Studio. The browser client can be on Windows, Linux, macOS, or a tablet independently of the server platform.

Live tests used an x86-64 Unraid host, a P1S (firmware reported as 01.10.00.00), one original AMS and an external spool, and an English X11 LinuxServer Bambu Studio session with Selkies 2.3.0 (image build dated 2026-12-04). A 32-bit ARM touchscreen browser and desktop browser worked with earlier versions of the touch UI; the earlier compact 1024×600 layout passed offline Chromium tests. The v0.1.3 sidebar and telemetry dashboard were also exercised on the maintainer’s 1200×600 tablet; other screen sizes remain unvalidated in this release. The browser device and container host need not share an architecture. Other printers, multiple AMS units, empty/RFID-specific slot layouts, non-English interfaces and other Bambu Studio releases are not validated. Only Slots 1–4 are editable (internal API/CLI/cache identifiers remain A1–A4); the external spool icon is used for detection, not editing.

## Install

Unraid native Docker template users: start with the [first-time setup and defaults guide](UNRAID-SETUP.md), with the authenticated WebUI connection and optional MQTT setup wizard. The source-based install below is still supported.

### 1. Prepare Bambu Studio

Install [LinuxServer Bambu Studio](https://docs.linuxserver.io/images/docker-bambustudio/) using its normal persistent `/config` mount. Preserve existing data when upgrading. Configure these supported environment variables in its container template:

| Variable | Value |
|---|---|
| `PELORUS` | `true` |
| `PIXELFLUX_WAYLAND` | `false` |
| `CUSTOM_USER` | Create a username here |
| `PASSWORD` | Create a password here |

Use the normal HTTPS port (3001 by default) and keep the container running. Once the container is running, open the Bambu Studio WebUI, install the Bambu Network plug-in when prompted, and sign in to your Bambu Lab account. Connect your printer to Bambu Studio and verify that it is accessible before proceeding. These steps are required for AMS-Touch to work with this configuration.

**Required: Bambu Studio must be running, connected to the intended printer, and reserved for AMS-Touch throughout each operation.** AMS-Touch attempts to close recognized blocking dialogs (About, known retrieval information, and Materials Setting via its non-committing Close control), then navigates to Device when needed and verifies the AMS. For the exact printer-information retrieval notice, AMS-Touch also recognizes the observed unnamed OK control using relative dialog geometry. Unknown dialogs, ambiguous navigation, and unavailable AMS stop the operation. Closing known dialogs may discard unsaved edits; finish or discard them before reserving the GUI. If recognition fails, close dialogs manually and select Device. **Do not expose Pelorus publicly: it can control the graphical session and run commands.**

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

On an Unraid root shell, omit `sudo`. Edit `env.local` with your own host address and credentials. Use the `CUSTOM_USER` and `PASSWORD` values from the **LinuxServer Bambu Studio container's WebUI** for `PELORUS_USERNAME` and `PELORUS_PASSWORD`. These authenticate access to the container's browser-based desktop and Pelorus API, **not your Bambu Lab cloud account**. Your Bambu Lab sign-in happens inside Bambu Studio itself and is never entered into AMS-Touch. `AMS_WEB_USER` and `AMS_WEB_PASSWORD` are a separate login for AMS-Touch; use a unique password of at least 12 characters. `AMS_BIND_IP` should be a trusted LAN interface address, or leave it as `127.0.0.1` for a local HTTPS reverse proxy.

**Choose your preferred temperature units during initial setup.** In `env.local`, explicitly review and set:

| Variable | Value |
|---|---|
| `AMS_TEMPERATURE_UNIT` | `C` for Celsius (default, e.g. 27.6 °C) or `F` for Fahrenheit (e.g. 81.7 °F). |
| `AMS_AUTO_READ_ON_START` | `true` (default, including when omitted) for one read-only startup sync with verified MQTT and reserved Studio; `false` to disable. |
| `AMS_MQTT_REQUEST_STATUS_ON_START` | By default follows `AMS_AUTO_READ_ON_START`; set `false` for strictly passive monitoring, or explicitly `true` for one initial status query even without automatic slot reading. Requires verified MQTT TLS. |
| `AMS_MQTT_ENABLED` | `false` (default) or `true` to enable optional humidity, temperature and printer status telemetry. See [MQTT-TELEMETRY.md](MQTT-TELEMETRY.md) for the required printer credentials and certificate trust setup. |

Temperature units are a container-wide display preference only. Choose them now even if telemetry is disabled; the preference will apply whenever telemetry is enabled. To change the choice later, edit `env.local` and recreate the AMS-Touch service using your normal launch method below (a simple container restart does not reload its environment). Raw MQTT/API temperatures remain Celsius.

To change the catalog refresh interval, set `AMS_CATALOG_REFRESH_MINUTES` in `env.local` (whole minutes, 0–525600). The default is 30 if omitted; for example, 360 means six hours, 1440 means daily, and 0 disables recurring due reminders for a valid catalog. Initial setup and manual refresh remain available. Invalid values stop the service with a configuration error. Recreate the container after editing the environment with the appropriate launch command below; no code rebuild is necessary for an interval-only change. This setting controls when the catalog is marked due, not unattended GUI scans.

The example configuration sets `PELORUS_TLS_VERIFY=false` to accommodate the self-signed HTTPS certificates commonly used by local Bambu Studio containers. HTTPS traffic remains encrypted, but the server's identity is not verified, leaving the connection vulnerable to interception or impersonation. Use this setting only on a trusted, isolated local network. **Enable certificate verification whenever possible.** Set `PELORUS_TLS_VERIFY=true` and, for a self-signed certificate, supply an appropriately trusted certificate/CA using `PELORUS_CA_FILE` and a read-only bind mount (see the `compose.yaml` comment). If `PELORUS_TLS_VERIFY` is omitted, AMS-Touch defaults to `true`. Do not share env files. Docker administrators can inspect environment variables.

**Experimental fast Read AMS (0.1.5).** After completing normal GUI catalog setup, optionally bind-mount the selected Bambu Studio account's filament directory (including base) read-only at /presets and set AMS_MQTT_PRESET_DIR=/presets in env.local. With verified MQTT idle evidence and an unambiguous complete four-slot report younger than 90 seconds, Read AMS (including startup) looks up each observed tray_info_idx in the local preset filament_id records and matches the exact pre-existing GUI catalog name, vendor, material and temperature range. Actual colors come from the report, not preset defaults. If unavailable, partial, expired, ambiguous, incompatible, or disabled, the existing GUI read executes. This is an optional snapshot, not continuous synchronization. Catalog refresh and writes still use Bambu Studio; post-commit GUI verification is the default; no MQTT publish, LAN-only mode, Docker socket or full Studio config mount required.

**Automatic Read AMS on container start (#17).** Enabled by default, including on upgrades that omit `AMS_AUTO_READ_ON_START`. Reserve Bambu Studio for AMS-Touch whenever its container starts, including when the host-side follower starts it. If Studio is not reserved, explicitly set `AMS_AUTO_READ_ON_START=false` before launching. A valid existing catalog, certificate-verified MQTT configuration and ready Bambu Studio desktop are required. Native Unraid users can enable both independent container Auto Start toggles, with Studio ordered first; no host follower script is required for normal boot. AMS-Touch never changes another container’s boot policy. On the first successful subscription, a single verified-TLS status query normally requests a full report (disable it with `AMS_MQTT_REQUEST_STATUS_ON_START=false`). The query itself never authorizes reading; fresh idle evidence is still required. A full-page startup screen displays the current initialization step while waiting up to ten minutes for fresh idle/quiescent reports and during the subsequent four-slot read. Continue to dashboard (or a prolonged wait of ten seconds) dismisses the waiting screen on that browser only; the automatic read remains pending until it starts, times out, or a manual operation is accepted. Once a read starts, the full-page progress screen remains until it finishes. On timeout or failure the dashboard returns with the reason. Once eligible, the ordinary GUI read workflow reads all four slots once; no filament settings are submitted and no catalog scan is triggered, even if the catalog is due. A new installation still requires manual initial catalog setup, which already reads the slots. Manual operations take precedence over a waiting startup read. If a Studio window exists before its actual Device/AMS controls are ready, AMS-Touch safely retries preflight within the same ten-minute startup window only until any GUI interaction is attempted. Each probe requires current verified idle evidence. A transient HTTPS handshake interruption while Studio starts is retried within this window; an actual certificate verification failure remains terminal. TLS verification settings are not changed. After a guarded Device navigation click, it allows up to 90 seconds (within the startup window) for the AMS to become visible. An unknown dialog is never clicked. A failure after a GUI action, lost idle evidence during a read, or failed slot read leaves editing locked and requires manual retry; there is no automatic retry of an attempted read. No ongoing periodic AMS read is enabled. Do not use Studio concurrently or start a print during a read. Set the option back to `false` and recreate the container to disable it.

### 3. Build and launch

```sh
docker compose --env-file env.local up -d --build
docker compose --env-file env.local logs -f ams-touch
```

Source builds remain supported. For the prebuilt Linux AMD64 registry image, after the release workflow completes pull `ghcr.io/mrkayveman/ams-touch:0.2.0` or `ghcr.io/mrkayveman/ams-touch:latest` from [GitHub Packages](https://github.com/MrKayveman/ams-touch/pkgs/container/ams-touch). See [Unraid first-time setup](UNRAID-SETUP.md) (recommended for Unraid) or [manual Docker install and compatibility](PACKAGING.md). The four-field native template was tested on the maintainer's Unraid host; Community Applications listing is subject to catalog review. Startup during an active print still requires [physical validation (#38)](https://github.com/MrKayveman/ams-touch/issues/38).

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
Compose project name, persist `COMPOSE_PROJECT_NAME` in env.local so the helper,
manager and scheduled job target the same project. Do not export
`AMS_RESTART_MODE` or `AMS_RESTART_POLICY` from the shell; edit env.local instead. The helper atomically persists the resolved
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
- **Live following:** set `AMS_RESTART_MODE=live`, disable AMS-Touch's separate
  Unraid Auto Start toggle if present (leave Bambu Studio's toggle as desired),
  and run the helper above to build/create the target and reconcile once.
  On Unraid with User Scripts installed, use the optional host-only manager
  introduced in v0.1.7:

  ```sh
  sh scripts/manage-follower.sh install bambustudio
  sh scripts/manage-follower.sh status
  ```

  The default interval is one minute; an existing supported schedule is
  preserved unless you supply an interval. Existing exact legacy wrappers
  are adopted without duplication. The manager supports `disable`, `enable`,
  and `uninstall`. See [Follower management](FOLLOWER.md) for prerequisites,
  migration, maintenance, backups and recovery. Ordinary Docker hosts can
  still use a persistent manual host schedule running
  `sh scripts/follow-bambu.sh bambustudio` from the deployed project directory.

  There can be a delay of up to one scheduler interval plus operation time.
  Missing, restarting, paused or uncertain containers cause deferral.
  If Bambu Studio is running, an explicitly stopped AMS-Touch will be
  restarted at the next reconciliation. Disable the follower *before*
  intentionally stopping AMS-Touch or performing maintenance. For live-mode
  rebuilds use the helper, not unconditional Compose up.

No helper edits Unraid's global Auto Start list or mounts the Docker socket
inside AMS-Touch. The follower does not control Bambu Studio or the printer;
the independent, idle-gated startup read setting continues to apply.
Keep credentials and appdata in persistent storage, not /tmp.

Open `http://YOUR-LAN-IP:8080/` using the configured WebUI credentials (or access through a trusted HTTPS reverse proxy). **HTTP Basic credentials travel unencrypted on HTTP.** Prefer HTTPS, restrict access to trusted devices, and never expose either service directly to the internet.

### 4. Use the panel

**Before starting setup, refreshing the catalog, reading AMS, or applying settings, confirm that the printer is idle (not printing or paused) and that Bambu Studio is reserved for AMS-Touch.** With fresh verified MQTT idle and quiescent AMS evidence, click Read AMS or Refresh catalog directly. Otherwise an inline one-operation manual idle/reserved-GUI confirmation appears; known active states block operations. Assignments retain the requested/current settings review. When MQTT verifies idle, the Confirm & apply button is the single explicit operator confirmation; there is no separate checkbox. When idle evidence is unavailable, the distinct **Confirm idle & apply** button constitutes the explicit manual idle acknowledgement. There is no separate assignment checkbox in either mode. Automatic navigation is available for recognized English toolbar layouts; the WebUI attempts Device navigation only before an operation and waits for verified AMS visibility. If readiness cannot be verified, the operation stops. The CLI diagnostics and manual CLI commands still require Device to be selected manually.

1. With the printer idle and Bambu Studio reserved, the first-run setup screen requires **Refresh filament catalog**. Confirm the printer is idle and Bambu Studio is reserved, then start the scan. Read/assign operations remain blocked during setup. A successful refresh automatically reads all four AMS slots under the same GUI lock and idle confirmation. If catalog discovery fails, correct the upstream UI and retry. If only the AMS read fails, the saved catalog is retained and Read AMS can be used to retry. Existing valid catalogs skip setup.
2. Verify all four displayed slots. After a restart, the last complete saved snapshot (if available) is displayed with its timestamp and explicitly marked unverified. Confirm the printer is idle and click **Read AMS** before editing any slot, unless the automatic startup read has already verified all four. A failed read retains the saved snapshot but does not unlock editing. Startup reads are enabled by default but require verified idle MQTT and a valid existing catalog, as described in the setup section; automatic assignment never occurs. Manual WebUI catalog refresh also reads the four slots automatically.
3. Physically load the intended, printer/AMS-compatible filament. Tap a slot, choose manufacturer → material family → exact profile tile, and review the suggested color or choose one yourself.
4. On Review, verify that the physical filament matches the requested settings and that the GUI is reserved. When MQTT verifies idle, tap **Confirm & apply** once. Otherwise, only if you have independently confirmed the printer is idle, tap **Confirm idle & apply** once. Wait for verified readback. Never change an active or paused print's material settings.
5. During an active print, the slot cards remain visible and tappable for an explanation. Tapping a selected or job-reserved Slot 1–4 displays a warning that the slot is in use or required later in the print. Other protected slots display an availability warning; no settings are submitted. Bambu Studio permits editing unused slots during a print (maintainer-confirmed), but this preview does not yet grant that permission because complete job mapping and automatic backup eligibility must be established.
6. Select **Lite** and **Compact panel** on small touchscreens if desired. These preferences do not affect other browsers.

## Optional AMS environment readings

Enable the local, read-only MQTT subscriber if you want actual AMS relative humidity and temperature on the dashboard without Home Assistant. The default is disabled; existing installs need no configuration changes. This uses the printer’s own LAN MQTT endpoint, not a broker you install. See [MQTT-TELEMETRY.md](MQTT-TELEMETRY.md) before enabling it, including TLS verification and credential storage. Humidity readings remain independent of printer state. Fresh printer and AMS state may authorize the idle portion of a manually initiated operation; this is not a hardware safety interlock.

## Safety and limitations

- Keep the printer idle throughout operations, reserve Bambu Studio and verify material compatibility. The MQTT check is passive and cannot guarantee exclusive printer access; the GUI diagnostic is only a secondary positive-busy veto. Never use unattended.
- Readback defaults to Bambu Studio's reported configuration; the optional exact MQTT verification uses the printer's reported configuration, not proof of the physical spool. A commit can succeed even if readback fails. If unverified or aborted, inspect Bambu Studio, resolve any dialog, read the AMS again and verify the physical spool. Do not blindly resend a write.
- Catalog discovery relies on the upstream UI and is not guaranteed exhaustive. The catalog is marked due after the configured `AMS_CATALOG_REFRESH_MINUTES` interval from its last successful synchronization; the WebUI shows the last sync and next due time (or manual-only mode). Refresh remains manually initiated; unattended idle-only scanning is not yet implemented. Do not refresh while printing or paused, and do not start a print during a scan. A due timestamp never authorizes GUI interaction by itself. The last valid catalog is retained if a scan fails.
- The shared lock covers current AMS-Touch operations using the same local data directory; it cannot lock out manual Bambu Studio interaction or old builds. Never remove the lock file while any instance is active.
- RGB colors are approximate; alpha/translucent color editing is not implemented. Generic profiles may not have a meaningful color suggestion. Learned overrides are profile-specific.
- The optimization flags in `config.example` reflect the live-tested English X11 setup. Disable unsupported flags and resolve any unexpected UI state before a new operation. No automatic replay of a failed write. Upstream updates may require changes to automation.
- Do not stop the service while an operation is running. Use a dedicated local host/network and keep both services updated. This preview has not undergone a professional security audit.

## Troubleshooting

```sh
docker compose --env-file env.local logs --tail 100 ams-touch
```

### Known upstream issue: AMS filament settings revert after a successful assignment

**Symptom:** A filament profile or color initially appears correctly in Bambu Studio and AMS-Touch, but the old settings return shortly afterward, even after successful readback. Similar behavior has been reported during manual edits in Bambu Studio itself. Immediate readback verifies the configuration reported at that moment; it does not guarantee that the configuration will persist if it is subsequently overwritten or rejected upstream.

**Suggested workaround:** Restart the Bambu Studio container (not just AMS-Touch). A restart may restore normal synchronization, but it is not a guaranteed permanent fix.

1. Ensure the printer is idle and no AMS-Touch operation is in progress. Stop AMS-Touch temporarily, including any optional automatic follower that would restart it.
2. Restart the Bambu Studio container in Unraid's Docker tab. Wait for Studio to reconnect to the intended printer and show the AMS on the Device tab.
3. Manually edit a slot in Bambu Studio using settings that match the physical filament. Wait several minutes and verify that the new settings persist.
4. Start AMS-Touch again, run **Read AMS** to refresh the displayed slots, and verify that a subsequent assignment also persists before printing.
5. If native Studio edits still revert, close other Bambu Studio and Bambu Handy sessions and investigate the upstream issue. A printer power cycle while idle may help. Do not automatically repeat assignments or disable verification.

Track this in [AMS-Touch #34](https://github.com/MrKayveman/ams-touch/issues/34). Related reports: [Bambu Studio #13830](https://github.com/bambulab/BambuStudio/issues/13830) and [#13649](https://github.com/bambulab/BambuStudio/issues/13649). These reports describe similar symptoms; the exact root cause is not established. If the workaround fails, report the Bambu Studio, network plug-in, printer and AMS firmware versions and whether a manual edit also reverts with AMS-Touch stopped. Remove credentials and printer identifiers from any shared logs.

### Catalog refresh fails even though Bambu Studio is on the Device tab

**Symptom:** AMS-Touch reports `Catalog refresh failed. Check Bambu Studio Device tab, close unexpected dialogs and retry.` The printer and AMS are already visible in Bambu Studio, and the AMS-Touch WebUI is running. This generic message can also indicate a connection failure to Pelorus, rather than a problem with the GUI.

**Likely cause on a fresh Unraid install:** the [LinuxServer Bambu Studio container](https://docs.linuxserver.io/images/docker-bambustudio/) normally uses a self-signed HTTPS certificate. The WebUI setup defaults to `PELORUS_TLS_VERIFY=true` and does not supply a trusted CA automatically. If the certificate is not trusted, or its hostname does not match the Pelorus URL, AMS-Touch cannot verify the upstream HTTPS connection. This prevents catalog discovery and may prevent other GUI operations, even though Bambu Studio itself looks ready. A browser certificate exception does not configure trust inside the AMS-Touch container.

**Preferred fix:** use a trusted Pelorus server certificate that matches the hostname in `PELORUS_URL`. For a private CA or a self-signed certificate suitable for explicit trust, mount the independently verified certificate/CA read-only at `/certs/pelorus-ca.pem`, set `PELORUS_CA_FILE=/certs/pelorus-ca.pem`, and leave `PELORUS_TLS_VERIFY=true`. Ensure the mounted file is readable by UID 10001. See the certificate guidance above.

**Compatibility option for an isolated, trusted LAN only:** if you understand the risk and cannot configure trusted certificates yet, edit the AMS-Touch container in Unraid, change **Verify Pelorus TLS** to `false`, and Apply to recreate the container. For a Compose/source installation, set `PELORUS_TLS_VERIFY=false` in `env.local` and recreate the service. HTTPS remains encrypted, but AMS-Touch no longer authenticates the server's identity; a malicious intermediary could intercept credentials or alter commands. Never use this option across an untrusted network, and do not expose either service to the internet. This setting is independent of the printer's optional MQTT certificate verification; do not disable MQTT verification to troubleshoot Pelorus.

Reserve Bambu Studio, ensure the printer is idle, and retry **Refresh catalog**. If it still fails, verify the actual Pelorus URL (including `/api/pelorus`), Bambu Studio container WebUI username/password (not the Bambu Lab account login), network reachability, and the Device tab/dialog state. Do not share credentials, raw Docker environment dumps or Unraid Apply command output.

**Experimental performance shortcuts:** `AMS_DIRECT_HEX_ENTRY=true` uses guarded native X11 HEX entry when all three color shortcut flags are enabled. `AMS_REUSE_PREFLIGHT_DETECTION=true` (default) reuses immediate detection only for adjacent read-only activity inspection; desktop changes force fresh detection, and writes still redetect before clicking. `AMS_MQTT_VERIFY_ASSIGNMENT=true` optionally verifies saved settings using a newly received complete, certificate-verified MQTT report after the single GUI commit click and dialog close. Requires the existing read-only preset mount and unambiguous exact profile and RGBA matching; missing, differing, stale or partial data immediately falls back to GUI readback. The v0.1.8 Docker image and fresh configuration enable direct HEX entry by default; MQTT assignment verification remains opt-in. Version 0.1.8 enables `AMS_PROFILE_READY_POLL=true` by default in Docker (introduced as an opt-in in 0.1.5): skip fixed preset-tab/brand sleeps only when the exact unique manufacturer header and full matching catalog pane establish readiness. Timing logs explain the reason for MQTT fallback. Post-commit verification resolves only the changed slot from a newly received complete verified four-slot report; Read AMS still resolves all four. No MQTT publishing by assignment or readback. The release optionally resolves installed system IDs from a separate read-only BBL/filament snapshot with an exact printer/nozzle compatibility setting, and optionally checks once more before opening the GUI readback dialog. See DEPLOYMENT.md.

**Automatic viewport recovery (v0.1.6).** Detection can now safely use the visible portion of a clipped AMS viewport when all five edit icons remain identifiable. If the viewport is too clipped to verify, on a dedicated Bambu Studio virtual desktop optionally enable both recovery settings in your existing `env.local`:

```ini
AMS_GUI_AUTO_RECOVER_WINDOW=true
AMS_GUI_AUTO_RESIZE_DISPLAY=true
```

Both default to false. Recreate the service to apply the settings. Window fitting and display growth are limited to initial GUI preflight, with a single recognized focused Studio window and fresh operation admission. Selkies Wayland HEADLESS displays can grow dynamically using the native Selkies resize command when no sufficiently large advertised mode exists. No hardcoded desktop resolution; no display shrinking or physical-output resize. This may change the streamed desktop size. If the compositor is unsupported or the icons cannot be freshly verified, the operation stops; resize the desktop manually and read again. See [deployment validation](DEPLOYMENT.md#v016-viewport-recovery).

**If initial setup, catalog discovery, or AMS reading fails, check Bambu Studio's screen first.** Close any open dialogs (including About Bambu Studio), return to Device, and verify that one AMS plus external spool is visible and the printer is idle before retrying a read-only operation. If an assignment failed or its outcome is uncertain, inspect the current settings and read back the AMS before considering another write; do not blindly retry. For a stale browser page, refresh or clear site data. To diagnose performance set `AMS_TIMING=true` and recreate the service. The v0.1.8 distributed fast readback defaults to a 0.5-second stable desktop interval (set AMS_READBACK_SETTLE_SECONDS=1.5 to restore previous pacing; accepted range 0.5–3.0 seconds) and reuses the newly verified detection only for the immediate readback click, after rechecking desktop and confidence. Set `AMS_FAST_READBACK=false` and recreate to restore the three-second wait and separate detection. Exact pending and saved settings verification, idle checks, single-commit and no ambiguous-click replay remain mandatory. Use `AMS_DIRECT_HEX_ENTRY=false`, `AMS_PROFILE_READY_POLL=false`, `AMS_ALT_HEX=false`, `AMS_ALT_SELECT=false`, `AMS_FAST_COLOR=false`, or `AMS_DIRECT_SCROLL=false` for compatibility if shortcuts or native scrolling fail. Disable experimental features before starting a new operation, not during a transaction.

## Roadmap

See [ROADMAP.md](ROADMAP.md). Initial scope is single-AMS manual operation; automatic idle-only catalog refresh ([#2](https://github.com/MrKayveman/ams-touch/issues/2)), wider AMS telemetry compatibility (core humidity percentage and temperature implemented in 0.1.3 for the tested original AMS, [#14](https://github.com/MrKayveman/ams-touch/issues/14)), touch-friendly picker and automatically ranked frequently used profiles ([#15](https://github.com/MrKayveman/ams-touch/issues/15)), filament cloning, RGBA, wider printer support and Unraid Community Applications submission are planned. Registry distribution is introduced in v0.1.8.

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

