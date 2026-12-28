# AMS-Touch 0.2.0 — deployment and release checklist

Version 0.2.0 retains the prebuilt Linux AMD64 GHCR image and fast GUI defaults introduced in v0.1.8, and adds first-run WebUI configuration, verified printer certificate enrollment and bounded startup readiness checks. Source builds and the optional v0.1.7 host-side Unraid follower manager are retained. Native Unraid installations can follow [UNRAID-SETUP.md](UNRAID-SETUP.md) and use the independent Auto Start toggles. See [PACKAGING.md](PACKAGING.md) for the versioned registry install, exact performance defaults, compatibility overrides and the staged Unraid template. The following source-based upgrade path remains supported.

## Supported deployment platform

The supported, live-tested deployment is an x86-64 Unraid (Linux) Docker host running AMS-Touch alongside the LinuxServer Bambu Studio container with Pelorus. The automation expects Linux AT-SPI accessibility, the validated virtual desktop and Linux-specific color chooser. Native Windows Bambu Studio is not supported, including when the AMS-Touch backend runs in Docker. Other Linux Docker hosts may work with the same container stack but are not yet validated; Docker Desktop/WSL2 Linux-container deployments on Windows are also untested and unsupported. The web browser client does not need to run Linux. See [Compatibility in the README](README.md#compatibility) for hardware and UI limitations.

## Existing installations: back up and upgrade

1. Ensure the printer is idle and AMS-Touch has no running read, refresh or
   assignment. Reserve the Bambu Studio GUI. Do not run two instances against
   the same GUI. Keep the existing upstream Bambu Studio container.
2. Locate your current Compose project and persistent `/data` bind mount.
   Disable any live follower schedule, then stop only AMS-Touch. For a managed Unraid follower, use `sh scripts/manage-follower.sh disable`; for a legacy/manual schedule, disable it using the existing scheduler. Back up any host scheduler configuration separately (see FOLLOWER.md). Use the same
   Compose project name, configuration and
   persistent data path as before. Back up the complete install directory,
   including env.local and data, to a private location outside that directory.
   If AMS_DATA_DIR is an external path or symlink, back up its actual contents
   separately. Do not share a backup or env.local; they contain secrets.
3. Obtain the v0.2.0 source ZIP from GitHub
   and extract it into a separate staging directory. Copy the project files
   from its extracted root into your existing source directory (GitHub's
   generated archive has a top-level project folder). The source contains no
   env.local, persistent data, TLS keys, private screenshots, build cache, or
   Git metadata. Do not replace env.local with config.example or overwrite
   local Compose adjustments (e.g. custom CA mounts). Update the existing
   ams-touch image tag to ams-touch:0.2.0 while preserving local Compose overrides.
4. Validate configuration, build, run the unit tests using the real image
   dependencies, then start the service. Existing port, restart policy and
   volume mappings come from env.local and Compose. For the optional startup
   policy helper, consult README and use it instead of ordinary Compose up.
   Do not turn on both an old and a new instance.

Example for an existing installation (from its Compose directory; include
your usual `-p PROJECT` option on every Compose command if applicable):

    # Disable the existing host follower first, if configured.
    docker compose --env-file env.local stop ams-touch
    umask 077
    backup="../ams-touch-pre-0.2.0-$(date +%Y%m%d-%H%M%S).tar.gz"
    tar -czf "$backup" .
    # Only after the backup succeeds, extract the downloaded source
    # archive into a separate directory and copy its project files.
    # Preserve local env.local, data, and custom Compose configuration.
    docker compose --env-file env.local config -q
    docker compose --env-file env.local build ams-touch
    chmod -R a+rX tests scripts
    docker run --rm --network none --entrypoint python \
      -v "$PWD/tests:/app/tests:ro" -v "$PWD/scripts:/app/scripts:ro" \
      ams-touch:0.2.0 -m unittest discover -s tests -p 'test_*.py'
    # Continue only if validation passes:
    # For explicit mode only:
    docker compose --env-file env.local up -d
    # For follow or live mode, instead run:
    # sh scripts/compose-up.sh bambustudio
    # For managed live following, once the rebuild validates:
    # sh scripts/manage-follower.sh enable
    # For a legacy schedule, re-enable it or adopt it as in FOLLOWER.md.
    docker compose --env-file env.local logs --tail 100 ams-touch

The isolated test container has no Pelorus credentials, production data or
external network access; it does not operate on the printer. Unit tests mock
remote actions and test loopback HTTP in the test container. Run the source
tests with Node on a development host if available:

    node tests/test_search.js
    node tests/test_mode.js
    node tests/test_navigation.js
    node tests/test_idle_confirm.js
    node tests/test_telemetry_ui.js
    node tests/test_slot_notice.js

If starting fresh, follow README's prerequisites and installation directions.
During the initial `env.local` edit choose `AMS_TEMPERATURE_UNIT=C` (default)
or `F` (Fahrenheit). Existing installs may add the same setting. Recreate
the service after any environment edit; restarting alone is insufficient.

## Post-upgrade smoke test

With the printer idle and no concurrent GUI interaction:

- Confirm the app opens on its existing LAN address/port and existing catalog
  is preserved. A saved slot snapshot should be marked unverified after a
  restart until a current Read AMS completes (either manual or automatic startup).
- From Prepare, Preview, Project, Calibration, Filament Manager and Device,
  test Read AMS. The first five should navigate to Device when recognizable;
  from Device the app should simply read. Known material dialogs are closed
  without committing settings; unknown dialogs must be rejected.
- Check a manual catalog refresh followed by four-slot read; confirm a real
  intended filament assignment only while idle, and inspect its readback.
- Verify catalog due interval: 30 minutes by default, configurable in
  AMS_CATALOG_REFRESH_MINUTES, 0 for manual-only. This is not an unattended scan.
- Confirm the restart configuration and, if using the helper, upstream
  startup behavior. No independent auto-start toggle or boot ordering is
  changed by the helper. Preserve old instance stopped.
- 0.1.4 replaces the permanent checkbox with fresh MQTT-based idle eligibility and an inline confirmation fallback. Automatic navigation does not reserve the GUI.
  See ACTIVITY-TEST.md and ROADMAP.md.
- Confirm the UI displays Slot 1–Slot 4 on the dashboard, editor, progress, and status banner. Existing snapshots, CLI and API still use A1–A4 internally. No data migration is required.
- During a two-color test print, tap the active slot and the future reserved slot. Each should display the in-use warning; tapping another protected slot should explain uncertain availability. Dismiss the warning with OK or Escape; no editor or POST should be opened. Verify normal editing resumes after the printer and AMS are idle.

## Automatic startup Read AMS validation (#17)

Startup Read AMS is enabled by default, including when the variable is omitted
on upgrades. Reserve Bambu Studio for AMS-Touch at startup, or set
`AMS_AUTO_READ_ON_START=false` in env.local before recreating the service.
Automatic reads require a ready Bambu Studio desktop, a valid existing catalog plus verified MQTT configured
as in MQTT-TELEMETRY.md. An existing explicit false setting stays disabled. The initial status query defaults to the startup-read setting; it sends at most one read-only snapshot request after verified MQTT subscription. To preserve strictly passive MQTT, set `AMS_MQTT_REQUEST_STATUS_ON_START=false`.

- Restart only AMS-Touch while the printer and AMS are idle; observe the
  full-page startup screen with a waiting message, followed by four-slot read progress. No clicks are
  required. Confirm all four slots become verified, the cached timestamp is
  replaced, and the catalog's last-sync timestamp does not change.
- Restart during a print: remain in waiting state, no GUI operation.
  If idle is verified within ten minutes, the read may run once; otherwise
  manual Read AMS is required. A manual operation accepted while waiting
  cancels the automatic attempt. Continue to dashboard dismisses only the
  waiting screen for that browser (automatically after ten seconds); the pending automatic read still follows
  the existing eligibility rules. Once a read starts, progress fills the page
  until it finishes. Timeout or failure returns to the dashboard with the reason.
- Test disabled/failed MQTT, missing initial catalog, stale reports and a
  busy/unavailable GUI: no unverified read or automatic assignment. Check
  the status banner or sanitized startup log; a failed read is not retried.
- Disable the feature in env.local and recreate the container if Studio is
  not dedicated at start. No host reboot or Bambu Studio restart is required.

## Optional MQTT validation

First test with MQTT disabled; only then configure and validate one printer
according to [MQTT-TELEMETRY.md](MQTT-TELEMETRY.md). The feature requires no
extra container or broker, does not modify printer settings and does not
publish MQTT control or filament-setting commands. The optional initial status query must only request a report; it never bypasses verification or repeats automatically. Validate automatic idle eligibility and manual inline fallback. Keep credentials private.

## Unraid dependency validation (issue #19)

Use the same project name and directory as the current installation. Set one
mode in env.local and use the host helper. Do not enable a second AMS-Touch
container or its separate Unraid Auto Start toggle when testing live following.
Before any stop/reboot, ensure the printer is idle and no AMS operation is
running.

1. **Boot policy:** set `AMS_RESTART_MODE=follow`, enable Bambu Studio's
   Unraid Auto Start, run `sh scripts/compose-up.sh bambustudio`, and verify:

       grep '^AMS_RESTART_POLICY=' env.local
       docker inspect AMS_TOUCH_CONTAINER --format '{{.HostConfig.RestartPolicy.Name}}'

   Both should report `always`. A plain Compose recreate should retain it.
   Test a real graceful shutdown/reboot. For the OFF case, disable Bambu
   Studio's Auto Start and rerun the helper; both should report `no`.
2. **Live dependency (optional):** set `AMS_RESTART_MODE=live` and rerun the
   same helper. Verify the persisted policy and actual engine policy are both
   `no`. Configure the host schedule from README before testing.
   - Stop Bambu Studio manually; wait one schedule interval. AMS-Touch
     should stop.
   - Start Bambu Studio; after reconciliation, AMS-Touch should start.
   - Repeat with a graceful host reboot. With the schedule active and
     Bambu Studio Auto Start enabled, both should eventually be running.
     With upstream Auto Start disabled and its engine policy also not
     starting it, AMS-Touch should remain stopped.
   - Missing/unavailable containers and transitional states are deferred; do
     not confuse a running container with a ready printer.
3. Fresh browser load must retain the normal read-only cached state and
   still enforce verified MQTT idle or the documented manual idle fallback; automatic startup reads require fresh verified idle and a valid catalog.
4. Disable/suspend the scheduled follower before intentionally stopping
   AMS-Touch, upgrades, or rollback. Otherwise it may start AMS-Touch
   again whenever Bambu Studio is running.

## Rollback

If validation or a live operation fails, disable the live follower schedule
first (if enabled), stop only the upgraded service and use
the private backup. Restore the prior source, Compose and environment from
that backup, keeping any newer data you need in a separate private copy
before replacing it. Restore an external /data backup separately if needed.
Run Compose with the original project name and original configuration. Do
not run two copies at once. Never blindly resend an uncertain assignment. If reverting the scheduler too, follow the host-side rollback in [FOLLOWER.md](FOLLOWER.md); do not blindly restore an old schedule over unrelated changes.

## Release scope and verification

- Version file, Python version, Compose tag and UI badge are aligned to 0.2.0. Existing public screenshots depict prior versions.
- #14: maintainer verified live RH/temperature on P1S/AMS in cloud mode, including the grade overlay, receipt timestamp and compact tablet sidebar. Unit selection has offline regression coverage. Extended printing/reconnect tests and wider hardware compatibility remain outstanding.
- #19: prior live-mode graceful host reboot verified on FrankenNAS; boot-only policy and explicit mode have mocked regression coverage. A real boot-only mode reboot has not been performed.
- #20: 11 isolated Python shell regression checks and 20 PHP fixture checks passed; PHP CLI invocation was separately verified after correcting the entry-point guard. Live Unraid adoption, disable/enable, uninstall/reinstall, repeated installation, CLI and WebUI upstream start/stop, scheduled restart and unchanged unrelated scripts/schedules verified. The installed scheduler persisted across a real host reboot and both containers started. The host reported an unclean shutdown after the busy cache mount failed to unmount; root cause remains undetermined. Clean post-install shutdown remains unverified. No automatic scheduler installer on other hosts.
- #2: automatic idle-gated catalog refresh remains outstanding; #15, #17 and #23 are implemented as documented, with remaining wider compatibility and safety validation.
- Earlier v0.1.1 functionality (including #1, #3, #4, #5 and #13) is unchanged.
- The registry workflow builds the exact runtime image and executes the isolated Python, Node and startup checks before a push. See [PACKAGING.md](PACKAGING.md) for the live candidate record and outstanding template validation. Run the complete real-image suite using the command above for local source builds and test on the NAS.
  For v0.1.5, 55 focused mocked Python tests and all six Node test scripts passed. Paho could not be installed here, and local Chromium could not launch;
  telemetry parser/client mocks and Node tests passed; v0.1.4 mocked WebUI/first-run tests also passed with OpenCV stubbed. Internal1 passed 197 tests on FrankenNAS. Internal3 includes 12 startup-read tests, including the default-enabled behavior; the maintainer confirmed the real startup read works. Repeat the full final-image suite and detailed state-transition smoke tests for subsequent deployments.
  The host-script tests independently run with Python's standard library
  and shell utilities (`flock` included).

## v0.1.5 picker validation

With the printer idle, try INLAND → PLA → Black (if that exact entry is in your catalog). Confirm the swatch and exact profile; no operation should run before Apply. Try a custom unknown-color entry, manual HEX, global search, back navigation and compact layout at 1200 × 600. Change a physically matching spool setting, verify Studio readback, then reopen the picker and tap Frequently Used (first manufacturer tile). Verify its dedicated ranked list leads directly to Review. With no history, it explains how the list is populated. Repeat a successful change to confirm the count increments; a no-op must not increment it. Restart the container and check that history persists. Reset history only if you want to erase it; catalog and saved colors must survive. No extra environment variable is required.

### Retrieval dialog regression check

With the printer idle and the known Bambu Studio info notice showing “Retrieving printer information, please try again later.”, tap Read AMS. Confirm it dismisses the notice using its named OK button or the uniquely recognized custom lower-right panel, then verifies Device and reads all four slots. Unknown or ambiguous dialogs must still stop the operation. This fallback has mocked coverage using the maintainer’s actual captured accessibility geometry; real NAS validation is pending.

### One-tap assignment review

When the printer is verified idle by MQTT, Review must display Confirm & apply without a checkbox. The operator must review the exact requested settings, match the physical filament and reserve Bambu Studio. On stale or unavailable telemetry, a distinct Confirm idle & apply button replaces the automatic button; tap only after independently verifying idle. No checkbox is shown. Known busy states must disable both confirmation actions, and the previous admission mode’s button cannot submit after a state change. The backend admission, GUI and verification checks are unchanged.

### Printer status sidebar

Check Standard and Compact panel layouts at 1200 × 600: Printer status should sit below Read AMS and Refresh catalog at the bottom of the left sidebar, remain visible when editing a slot, and keep full progress/remaining-time/layer data readable when printing. On narrow displays it appears below the top controls. If MQTT is disabled, no empty printer status card should appear.

### Last-known printer state

When gcode state reports stop for 90 seconds, the sidebar should show the last known valid state and its original receipt time, marked stale and not verified. Independent fresh humidity reports must not refresh printer state. On a new valid printer state report the stale marker should disappear. Reconnection clears the old printer state. Check that historical idle does not unlock automatic authorization.


## 0.1.5 performance benchmark

With the printer idle and Bambu Studio reserved, set `AMS_TIMING=true` in env.local and recreate AMS-Touch. Run the same profile/color assignment used for the baseline and compare the timestamps and TIMING lines. Check both pending settings and final Studio readback. New timings distinguish GUI preflight, activity inspection, manufacturer look/tab/expand, readback settle and slot open, total assignment workflow and four-slot read. Nested timings overlap; do not sum them twice. The first tuning pass is experimental: `AMS_FAST_READBACK=true` (default) reduces the post-commit stable desktop window from 3 to 1.5 seconds and reuses only the immediately verified detection, with fresh desktop/confidence and expected main window checks. A rejected pre-click snapshot is discarded. A recognized retrieval notice permits one conservative read-only retry, never another commit. `AMS_FAST_READBACK=false` restores 3 seconds and a separate detection; recreate after changing it. An uncertain write must be inspected and read again, never blindly resent. The final maintainer tests completed GUI assignments in 16.00 and 16.66 seconds and a four-slot GUI read in 10.36 seconds. Broader performance and reliability validation remains outstanding.


## Experimental fast MQTT Read AMS (0.1.5)

Keep the existing working GUI catalog and certificate-verified MQTT configuration. On the host, inspect Bambu Studio's /config mount with docker inspect and identify its host source. Bind only the active account's .config/BambuStudio/user/<account>/filament directory, including base, at /presets:ro in compose.yaml; do not mount the entire config, Docker socket, or credential files. Set AMS_MQTT_PRESET_DIR=/presets in env.local. Preserve any existing certificate/secret mounts and recreate AMS-Touch. Confirm the container's non-root user can read the preset files, without weakening access to unrelated configuration.

When the printer is idle, click Read AMS, or restart AMS-Touch to exercise startup. If a certificate-verified report of all four original AMS slots was received within 90 seconds, and each ID resolves uniquely to an exact existing GUI catalog name with matching material/temperature, the status should say all four slots were read from verified local MQTT. Compare all four names and actual reported colors against Studio; no GUI commands should occur. If no recent complete report is available at the moment the read begins, the ordinary GUI read runs instead; partial tray reports invalidate the fast snapshot rather than merging old fields, and reconnect clears it. The GUI catalog remains authoritative and is not replaced by a file scan; derived presets without an independent filament ID are not guessed. Past MQTT snapshots are cleared around any attempted assignment so fast read needs a later report. Existing idle checks, actual GUI assignment and default post-commit GUI readback remain in force. To disable fast reads, remove or blank AMS_MQTT_PRESET_DIR and recreate the service. Keep AMS_TIMING=true for comparisons.


### Half-second post-commit benchmark

Set AMS_READBACK_SETTLE_SECONDS=0.5 in env.local and recreate AMS-Touch. The v0.1.8 Docker/config.example default is 0.5 seconds; explicit 1.5 restores earlier pacing, and AMS_FAST_READBACK=false overrides the setting with the original three-second wait and independent detection. The shorter interval affects only stable desktop time after the commit dialog actually disappears; no dialog timeout, focus check, pending verification, single-commit protection, or final readback is removed. A recognized retrieval notice still gets one read-only retry using three seconds. Invalid values fall back to 1.5 seconds. Compare the Readback GUI settle and detection and WebUI assignment workflow timings; the nominal additional saving is one second, not a measured result. Restore 1.5 if the printer-information retrieval notice recurs or readback fails. Timing logs also show whether Studio's post-selection color already matches the requested color; only an actual match skips the color picker.


### Optional performance shortcuts

Preserve existing working env.local and customized Compose mounts. Set the
following in env.local and recreate AMS-Touch (do not merely restart it):

```dotenv
AMS_TIMING=true
AMS_FAST_COLOR=true
AMS_ALT_HEX=true
AMS_ALT_SELECT=true
AMS_DIRECT_HEX_ENTRY=true
AMS_REUSE_PREFLIGHT_DETECTION=true
AMS_MQTT_VERIFY_ASSIGNMENT=true
```

The direct HEX switch is enabled by the v0.1.8 Docker profile; MQTT assignment verification still defaults to false. Explicit environment values override the image defaults. Preflight reuse
defaults to true; set false to compare the previous independent detection.
The direct input runs only after verified Alt+N in the focused English X11
picker, checks window identity throughout and retains exact pending verification.
If it fails, do not retry an ambiguous entry; inspect and close the uncommitted
dialog, read AMS again, disable the switch and recreate if necessary.

The activity check reuses only the adjacent preflight detection and obtains a
fresh screenshot; desktop changes cause fresh detection. Initial slot opening
and final GUI fallback retain their independent safety checks.

MQTT verification requires existing verified TLS and the read-only preset mount.
Once the dialog has closed, it checks for a complete exact matching report
received after the GUI commit click, or falls back immediately to ordinary GUI readback.
The report is received after the click, not necessarily generated after it.
No extra waiting, MQTT commands or change to admission. See MQTT-TELEMETRY.md.

Benchmark physically matching filament changes while idle. Compare TIMING Picker
HEX entry, WebUI GUI activity inspection and total WebUI assignment workflow
against internal11. Look for SUCCESS: ... MQTT readback or
"MQTT assignment readback unavailable or different; using GUI." Independently
check Studio configuration and physical spool on each test. If uncertain, read
again before any further write. Set the new opt-ins false to restore earlier
paths. Keep the same mount, restart settings and follower as before.


### Manufacturer readiness and MQTT diagnostics

The v0.1.8 Docker profile enables `AMS_PROFILE_READY_POLL=true` by default. For older environments or explicit overrides, set it in env.local and recreate AMS-Touch. This WebUI-only experiment also
requires AMS_FAST_PROFILE=true and the existing scanned catalog. The
preset-tab click no longer sleeps for a fixed 0.4 seconds: it checks for the
exact unique manufacturer header. The manufacturer expansion click also
omits its fixed 0.4-second delay and polls for the exact target and complete
profile-pane fingerprint from the existing catalog. Both checks have a
three-second polling budget, apart from transport call time. A stale,
duplicate, missing or changed manufacturer list cannot authorize a profile
click. If the fingerprint is unavailable before starting, use the established
pacing instead. If it changes mid-operation, abort without committing; inspect
the dialog, close uncommitted settings, refresh the catalog as needed and retry
only after reading AMS again. Set AMS_PROFILE_READY_POLL=false to restore the
original pacing. No change to the CLI default or the single-commit safeguards.

With AMS_TIMING=true, logs now identify why MQTT Read AMS or assignment readback
fell back: missing/expired snapshot, partial tray report, incompatible tray
state, absent/duplicate preset ID, catalog mismatch, report changing during
lookup, or different requested settings. No raw reports, preset IDs, access
codes or addresses are logged. Assignment verification still needs a newly
received complete verified four-slot report after the commit click, but only
the changed slot's preset must resolve. Read AMS still requires all four
identities to resolve. No MQTT publish or additional wait.

Compare Manufacturer switch preset tab, Manufacturer expand and settle,
Profile target navigation and total assignment time. These stages may shift
time between them because readiness polling replaces sleeps; only the total
establishes whether speed improved. Check the aligned three telemetry headings
on the 1200 × 600 tablet and confirm the redundant read-only label is absent
during a complete live reading. Partial/stale/loading messages remain.


### System presets and opportunistic late verification

On the Docker host, copy only Bambu Studio's installed BBL/filament directory
from the currently running Studio container to a separate directory under
appdata (not the AMS-Touch build context). Example for Unraid:

```sh
mkdir -p /mnt/cache/appdata/ams-touch-system-presets
docker cp bambustudio:/opt/bambustudio/resources/profiles/BBL/filament/. /mnt/cache/appdata/ams-touch-system-presets/
chmod -R a+rX /mnt/cache/appdata/ams-touch-system-presets
```

Import a fresh snapshot for any Studio/preset upgrade; do not merge stale
and new copies. This contains only shipped preset JSON, not account files,
credentials or Studio configuration. Add the following optional volume to
the existing ams-touch service, preserving all current custom mounts:

```yaml
      - /mnt/cache/appdata/ams-touch-system-presets:/system-presets:ro
```

Set these values in env.local (use the exact configured printer/nozzle display
name; the example is for P1S with 0.4 mm nozzle):

```ini
AMS_MQTT_SYSTEM_PRESET_DIR=/system-presets
AMS_MQTT_PRINTER_PROFILE=Bambu Lab P1S 0.4 nozzle
AMS_MQTT_VERIFY_DURING_READBACK=true
```

Keep the custom preset mount, TLS verification, AMS_MQTT_VERIFY_ASSIGNMENT=true,
and AMS_TIMING=true for testing. Rebuild/recreate with the existing follower
lock. System preset resolution looks up the explicit ID owner, follows unique
parent names and selects exactly one compatible variant with an exact
configured printer/nozzle entry. The inherited material, vendor and nozzle
range must match the report and existing GUI catalog; no guessed mapping.
Duplicate IDs across sources, missing parents, cycles, multiple compatible
variants or mismatches force the GUI fallback. No system preset file is
bundled or modified.

When GUI commit closure has been verified, check MQTT immediately as before.
If it misses, prepare the usual GUI readback and check once more before
opening the readback dialog (and after the existing conservative retry settle,
if applicable). No extra sleep/wait for reports and no cancellation of a
GUI click already issued. Both checks require a report received after the
commit click returned. If the report arrives too late, GUI readback completes
normally. Look for SUCCESS: ... MQTT readback during GUI preparation and
compare the total assignment timing. The opt-in defaults false; remove
AMS_MQTT_SYSTEM_PRESET_DIR to disable system lookup. No extra broker, Docker
socket, MQTT publishing or LAN-only mode required.


## v0.1.6 viewport recovery

The clipped-viewport detector is always enabled. The optional geometry recovery
settings default to false and can be enabled separately in `env.local`:

```ini
AMS_GUI_AUTO_RECOVER_WINDOW=true
AMS_GUI_AUTO_RESIZE_DISPLAY=true
```

Preserve the existing Compose mounts and other environment values; recreate the
container with your normal launch method. With the printer idle and Studio
reserved, reproduce a clipped AMS viewport. A complete MQTT Read AMS may bypass
the GUI, so use a normal GUI-backed read or a physically correct assignment.
The recovery log should identify window fitting or the requested virtual-display
mode. Confirm all four slots and the external spool edit icon are freshly
detected before any assignment. A recovery is attempted only before an operation,
never during pending settings or readback.

The native Selkies Wayland resize command and the integrated viewport fix were
confirmed by the maintainer on FrankenNAS. The recovery adapts to the current
display geometry and is not tied to the maintainer's desktop size. Unsupported
compositors, multiple outputs, focus changes, unverified icons, or clients that
override the resized desktop can still require manual intervention. Disable the
switches and recreate if incompatible. No MQTT commands or changes to the printer
are involved in geometry recovery. The local preparation ran 86 focused regression
tests with OpenCV mocked; run the full suite in the actual Docker image for
real image-processing and dependency coverage.
