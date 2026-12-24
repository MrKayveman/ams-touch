# AMS-Touch 0.1.4 — deployment and release checklist

This public preview extends v0.1.3 passive MQTT telemetry with printer status and guarded availability.
Existing startup policy and live container-state following are unchanged. It builds the
`ams-touch:0.1.4` local Docker image. No registry image is required.

## Existing installations: back up and upgrade

1. Ensure the printer is idle and AMS-Touch has no running read, refresh or
   assignment. Reserve the Bambu Studio GUI. Do not run two instances against
   the same GUI. Keep the existing upstream Bambu Studio container.
2. Locate your current Compose project and persistent `/data` bind mount.
   Disable any live follower schedule, then stop only AMS-Touch. Use the same
   Compose project name, configuration and
   persistent data path as before. Back up the complete install directory,
   including env.local and data, to a private location outside that directory.
   If AMS_DATA_DIR is an external path or symlink, back up its actual contents
   separately. Do not share a backup or env.local; they contain secrets.
3. Download the source ZIP from the
   [public releases page](https://github.com/MrKayveman/ams-touch/releases)
   and extract it into a separate staging directory. Copy the project files
   from its extracted root into your existing source directory (GitHub's
   generated archive has a top-level project folder). The source contains no
   env.local, persistent data, TLS keys, private screenshots, build cache, or
   Git metadata. Do not replace env.local with config.example or overwrite
   local Compose adjustments (e.g. custom CA mounts). Update the existing
   ams-touch image tag to ams-touch:0.1.4 while preserving local Compose overrides.
4. Validate configuration, build, run the unit tests using the real image
   dependencies, then start the service. Existing port, restart policy and
   volume mappings come from env.local and Compose. For the optional startup
   policy helper, consult README and use it instead of ordinary Compose up.
   Do not turn on both an old and a new instance.

Example for an existing installation (from its Compose directory; include
your usual `-p PROJECT` option on every Compose command if applicable):

    docker compose --env-file env.local stop ams-touch
    umask 077
    backup="../ams-touch-pre-0.1.4-$(date +%Y%m%d-%H%M%S).tar.gz"
    tar -czf "$backup" .
    # Only after the backup succeeds, extract the downloaded source
    # archive into a separate directory and copy its project files.
    # Preserve local env.local, data, and custom Compose configuration.
    docker compose --env-file env.local config -q
    docker compose --env-file env.local build ams-touch
    chmod -R a+rX tests scripts
    docker run --rm --network none --entrypoint python \
      -v "$PWD/tests:/app/tests:ro" -v "$PWD/scripts:/app/scripts:ro" \
      ams-touch:0.1.4 -m unittest discover -s tests -p 'test_*.py'
    # Continue only if validation passes:
    # For explicit mode only:
    docker compose --env-file env.local up -d
    # For follow or live mode, instead run:
    # sh scripts/compose-up.sh bambustudio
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
Automatic reads require a valid existing catalog plus verified MQTT configured
as in MQTT-TELEMETRY.md. An existing explicit false setting stays disabled.

- Restart only AMS-Touch while the printer and AMS are idle; observe the
  waiting message followed by the ordinary four-slot read. No clicks are
  required. Confirm all four slots become verified, the cached timestamp is
  replaced, and the catalog's last-sync timestamp does not change.
- Restart during a print: remain in waiting state, no GUI operation.
  If idle is verified within ten minutes, the read may run once; otherwise
  manual Read AMS is required. A manual operation accepted while waiting
  cancels the automatic attempt.
- Test disabled/failed MQTT, missing initial catalog, stale reports and a
  busy/unavailable GUI: no unverified read or automatic assignment. Check
  the status banner or sanitized startup log; a failed read is not retried.
- Disable the feature in env.local and recreate the container if Studio is
  not dedicated at start. No host reboot or Bambu Studio restart is required.

## Optional MQTT validation

First test with MQTT disabled; only then configure and validate one printer
according to [MQTT-TELEMETRY.md](MQTT-TELEMETRY.md). The feature requires no
extra container or broker, does not modify printer settings and does not
publish MQTT commands. Validate automatic idle eligibility and manual inline fallback. Keep credentials private.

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
   still require manual idle acknowledgement before any read/edit.
4. Disable/suspend the scheduled follower before intentionally stopping
   AMS-Touch, upgrades, or rollback. Otherwise it may start AMS-Touch
   again whenever Bambu Studio is running.

## Rollback

If validation or a live operation fails, disable the live follower schedule
first (if enabled), stop only the 0.1.4 service and use
the private backup. Restore the prior source, Compose and environment from
that backup, keeping any newer data you need in a separate private copy
before replacing it. Restore an external /data backup separately if needed.
Run Compose with the original project name and original configuration. Do
not run two copies at once. Never blindly resend an uncertain assignment.

## Release scope and verification

- Version file, Python __version__, local Compose tag and UI badge are
  aligned to 0.1.4. Existing public screenshots depict prior versions.
- #14: maintainer verified live RH/temperature on P1S/AMS in cloud mode, including the grade overlay, receipt timestamp and compact tablet sidebar. Unit selection has offline regression coverage. Extended printing/reconnect tests and wider hardware compatibility remain outstanding.
- #19 is a prior patch target. Live following was verified on the
  maintainer's Unraid 7.4.1 host with manual reconciliation and scheduled
  Docker-tab start/stop. Graceful reboot testing was deferred during a parity
  check; #19 stays open for that verification. Boot-only mode was tested
  with a mocked CLI. #2, #15 and #20 remain open; #17 is implemented and its default-enabled startup read was verified on FrankenNAS. #23 detailed live-state regression checks remain.
- Earlier v0.1.1 functionality (including #1, #3, #4, #5 and #13) is unchanged.
- In this preparation executor, Docker and OpenCV are unavailable. Run the
  complete real-image suite using the command above, then test on the NAS.
  Paho could not be installed here, and local Chromium could not launch;
  telemetry parser/client mocks and Node tests passed; v0.1.4 mocked WebUI/first-run tests also passed with OpenCV stubbed. Internal1 passed 197 tests on FrankenNAS. Internal3 includes 12 startup-read tests, including the default-enabled behavior; the maintainer confirmed the real startup read works. Repeat the full final-image suite and detailed state-transition smoke tests for subsequent deployments.
  The host-script tests independently run with Python's standard library
  and shell utilities (`flock` included).
