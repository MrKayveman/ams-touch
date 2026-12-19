# AMS-Touch 0.1.1 — deployment and release checklist

This is the consolidated source package containing the tested internal
RC4 build, all three navigation/dialog hotfixes, and the 0.1.1 named-color
parser and inline confirmation changes. It builds the
`ams-touch:0.1.1` local Docker image. No registry image is required.

## Existing installations: back up and upgrade

1. Ensure the printer is idle and AMS-Touch has no running read, refresh or
   assignment. Reserve the Bambu Studio GUI. Do not run two instances against
   the same GUI. Keep the existing upstream Bambu Studio container.
2. Locate your current Compose project and persistent `/data` bind mount.
   Stop only AMS-Touch. Use the same Compose project name, configuration and
   persistent data path as before. Back up the complete install directory,
   including env.local and data, to a private location outside that directory.
   If AMS_DATA_DIR is an external path or symlink, back up its actual contents
   separately. Do not share a backup or env.local; they contain secrets.
3. Download the [v0.1.1 source archive](https://github.com/MrKayveman/ams-touch/releases/tag/v0.1.1)
   and extract it into a separate staging directory. Copy the project files
   from its extracted root into your existing source directory (GitHub's
   generated archive has a top-level project folder). The source contains no
   env.local, persistent data, TLS keys, private screenshots, build cache, or
   Git metadata. Do not replace env.local with config.example or overwrite
   local Compose adjustments (e.g. custom CA mounts).
4. Validate configuration, build, run the unit tests using the real image
   dependencies, then start the service. Existing port, restart policy and
   volume mappings come from env.local and Compose. For the optional startup
   policy helper, consult README and use it instead of ordinary Compose up.
   Do not turn on both an old and a new instance.

Example for an existing installation (from its Compose directory; include
your usual `-p PROJECT` option on every Compose command if applicable):

    docker compose --env-file env.local stop ams-touch
    umask 077
    backup="../ams-touch-pre-0.1.1-$(date +%Y%m%d-%H%M%S).tar.gz"
    tar -czf "$backup" .
    # Only after the backup succeeds, extract the downloaded source
    # archive into a separate directory and copy its project files.
    # Preserve local env.local, data, and custom Compose configuration.
    docker compose --env-file env.local config -q
    docker compose --env-file env.local build ams-touch
    docker run --rm --network none --entrypoint python \
      -v "$PWD/tests:/app/tests:ro" -v "$PWD/scripts:/app/scripts:ro" \
      ams-touch:0.1.1 -m unittest discover -s tests -p 'test_*.py'
    # Continue only if validation passes:
    docker compose --env-file env.local up -d
    docker compose --env-file env.local logs --tail 100 ams-touch

The isolated test container has no Pelorus credentials, production data or
external network access; it does not operate on the printer. Unit tests mock
remote actions and test loopback HTTP in the test container. Run the source
tests with Node on a development host if available:

    node tests/test_search.js
    node tests/test_mode.js
    node tests/test_navigation.js
    node tests/test_idle_confirm.js

If starting fresh, follow README's prerequisites and installation directions.

## Post-upgrade smoke test

With the printer idle and no concurrent GUI interaction:

- Confirm the app opens on its existing LAN address/port and existing catalog
  is preserved. A saved slot snapshot should be marked unverified after a
  restart; Read AMS must still be performed before edits.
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
- 0.1.1 replaces the native read/refresh popup with an inline idle / reserved-GUI acknowledgement. Automatic navigation
  removes the need to select Device manually, not the need to confirm idle.
  See ACTIVITY-TEST.md and ROADMAP.md.

## Rollback

If validation or a live operation fails, stop only the 0.1.1 service and use
the private backup. Restore the prior source, Compose and environment from
that backup, keeping any newer data you need in a separate private copy
before replacing it. Restore an external /data backup separately if needed.
Run Compose with the original project name and original configuration. Do
not run two copies at once. Never blindly resend an uncertain assignment.

## Release scope and maintenance

- Version file, Python __version__, local Compose image tag and UI badge are
  aligned to 0.1.1. This is a source-based release, not a registry image.
- The release consolidates the previous RC4 draft stack (#6–#12) with the
  later tested dialog, Device navigation, named-color and inline acknowledgement
  improvements. Existing public screenshots are retained; they depict RC3.
- Resolved issue scope: #1, #3, #4, #5 and #13. Keep #2 open: the due interval
  is configurable and defaults to 30 minutes, but automatic idle-only scanning
  is not implemented. Existing env.local overrides still apply. Keep #14
  (humidity percentage) and #15 (favorite filaments) open.
- The maintainer reports successful live testing of the resolved workflows
  and approved 0.1.1 for public release. See RELEASE-NOTES.md for details.

## Local verification

The named Black RGBA regression is covered by an end-to-end mocked assignment
using the actual parser, verifying that the Confirm click occurs exactly once
and that alpha mismatches or unreadable settings stop before committing.
The inline acknowledgement is covered by read and refresh JavaScript tests.
160 selected Python unit tests (with the unused OpenCV import stubbed) and
four JavaScript suites passed. Seven OpenCV-dependent image tests and
Chromium/Docker validation remain outstanding in this executor.
For additional validation, run the full real-image unit suite using the
built image and smoke-test an intended filament assignment while idle. The
preparation executor did not have Docker, OpenCV or a working Chromium
executable; these results are not a claim of full automated test coverage.
