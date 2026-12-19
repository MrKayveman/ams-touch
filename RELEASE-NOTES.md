# AMS-Touch v0.1.1

This early-preview release makes everyday filament changes less
dependent on which screen Bambu Studio was left on.

## What's new
- Named palette colors such as Black (#000000FF) now verify correctly before Confirm and during readback; exact RGBA comparison remains enforced.
- Read AMS and Refresh catalog use an inline idle/reserved-GUI acknowledgement instead of a browser popup.
- Guarded automatic navigation to the Device tab before confirmed WebUI
  operations, with AMS verification before continuing.
- Dismiss recognized About, retrieving-printer-information and Materials
  Setting dialogs; Materials Setting uses its non-committing Close control.
- More reliable post-assignment synchronization and bounded verified readback.
- Restore the last-known AMS slot snapshot after restart, explicitly unverified
  until Read AMS succeeds.
- Loading and recovery screens for setup and catalog/AMS operations.
- Configurable catalog refresh **due interval** via
  `AMS_CATALOG_REFRESH_MINUTES` (default 30; 0 disables recurring reminders).
- Optional same-host launch helper follows Bambu Studio's startup policy.
- Experimental **read-only** print-activity diagnostic combining SVG-derived
  active controls and current nozzle-temperature OCR.

## GitHub issue resolution

The maintainer reports successful live validation of the resolved workflows
in this release. The following issues are resolved by the cumulative release changes:

| Issue | Resolution in 0.1.1 |
| --- | --- |
| [#1](https://github.com/MrKayveman/ams-touch/issues/1) | Dedicated loading and synchronization screens, with progress and recovery states. |
| [#3](https://github.com/MrKayveman/ams-touch/issues/3) | Restore persistent last-known AMS slots after restart; display as unverified/read-only until a successful Read AMS. |
| [#4](https://github.com/MrKayveman/ams-touch/issues/4) | Safely dismiss recognized blocking dialogs before GUI operations; never commit unconfirmed material edits or dismiss unknown dialogs. |
| [#5](https://github.com/MrKayveman/ams-touch/issues/5) | Wait for stable synchronization after Confirm, then perform bounded verified readback without replaying the write. |
| [#13](https://github.com/MrKayveman/ams-touch/issues/13) | Navigate from recognized Prepare, Preview, Project, Calibration or Filament Manager tabs to Device and verify AMS before proceeding. |

[#2 — idle-aware catalog recheck](https://github.com/MrKayveman/ams-touch/issues/2)
is **partially implemented and remains open**. The configurable due interval
defaults to 30 minutes; it marks the catalog due and does not trigger an
unattended scan. Existing installations can override the default in
`env.local` using `AMS_CATALOG_REFRESH_MINUTES`. For example, 360 means six
hours and 0 disables recurring due reminders. Manual refresh remains available.
Automatic scanning still requires validated positive idle detection, ongoing
readiness checks during the scan, and safe handling of busy, paused, stale
or unknown state. A due timestamp or low nozzle temperature alone is not
proof of idle.

## Upgrade
Download the [v0.1.1 source archive](https://github.com/MrKayveman/ams-touch/releases/tag/v0.1.1). Build from source using the existing env.local and persistent /data settings.
Back up first, stop the old instance and follow DEPLOYMENT.md. Do not run two
instances against one Bambu Studio session. Image tag: `ams-touch:0.1.1`.

## Important limits
0.1.1 remains an early preview for the tested single-AMS P1S English X11 setup.
Printer-idle and GUI reservation confirmation still required. Automatic idle
authorization, unattended refresh and automatic startup GUI reads are not
enabled. Unknown dialogs/layouts abort; uncertain writes are never blindly
retried. Readback is from Bambu Studio, not independent printer telemetry.

## Next
Validate reliable positive idle detection for unattended workflows and removal
of the remaining manual acknowledgement. Add actual AMS humidity percentage display
([issue #14](https://github.com/MrKayveman/ams-touch/issues/14)).
Add a user-selectable favorites list for frequently used filament profiles
([issue #15](https://github.com/MrKayveman/ams-touch/issues/15)).
