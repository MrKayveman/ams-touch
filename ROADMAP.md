# Roadmap

## v0.1.0 preview
- Single P1S / original AMS, manual reads and verified assignments.
- Manufacturer-first navigation, color suggestions, local display preferences.
- Source build, documentation, known limits and test suite.

## v0.1.3
- Optional read-only LAN MQTT humidity percentage, grade, temperature and last-receipt timestamps for the original AMS ([#14](https://github.com/MrKayveman/ams-touch/issues/14)); verified live on the maintainer’s P1S in cloud mode.
- Celsius/Fahrenheit selection in initial configuration and touch-friendly dashboard/sidebar.

## v0.1.4
- Read-only printer status/progress, advisory AMS mapping and automatic idle admission with inline manual fallback ([#23](https://github.com/MrKayveman/ams-touch/issues/23)); Slot 1–4 labels and explanatory protected-slot dialogs; maintainer verified the dashboard on FrankenNAS; detailed print/pause, reconnect and tablet regression checks remain.

- Default-enabled automatic startup slot reads with verified MQTT idle gating and an existing catalog (#17); maintainer verified container startup read on FrankenNAS.

## v0.1.5 — catalog-driven touchscreen picker
- Implement [#15](https://github.com/MrKayveman/ams-touch/issues/15) for a dedicated touchscreen-focused release: large manufacturer → material/variant → labeled color tiles derived from the installed filament catalog, not hard-coded catalog entries.
- Add a virtual manufacturer tile, pinned first, for locally ranked Frequently Used selections based on verified successful changes; retain search, exact-profile selection, manual color overrides and safe fallback for unrecognized names/colors.
- Make all selection, navigation, review and confirmation controls usable on the 1200 × 600 tablet. Preserve printer eligibility checks, physical filament/Studio reservation confirmation, GUI locks and verified readback.
- Continue wider fresh-install, upgrade, tablet and MQTT readback validation after the maintainer’s successful live GUI assignment tests.

## v0.1.7 — host-side follower management
- Automate Unraid User Scripts scheduler installation, adoption, enabling/disabling and removal ([#20](https://github.com/MrKayveman/ams-touch/issues/20)); verified live on FrankenNAS, post-install reboot persistence verified; a clean shutdown remains unverified because the host cache mount failed to unmount. Manual scheduling remains supported on other hosts.
- The prior live-mode reboot test for [#19](https://github.com/MrKayveman/ams-touch/issues/19) passed; boot-only mode has mocked regression coverage.

## v0.1.8 — container registry distribution
- Linux AMD64 GHCR distribution and image CI; initial public candidate verified on FrankenNAS with clean isolated data, authenticated UI, catalog, verified MQTT and automatic startup read.
- Default fast GUI profile validated by the maintainer, with configurable compatibility overrides; Community Apps template staged but native template test and catalog submission/review remain pending.

## Later / ongoing
- Explore an optional Unraid companion plugin/Community Applications integration that displays the actual follower state in the Docker UI without altering core Unraid files. No native column modification is included in v0.1.7.
- Implement slot-level edit authorization during printing: maintainer confirmed Bambu Studio permits unused-slot changes, but verify backup slots, complete mapping and reconnect/missed mapping behavior before allowing writes in AMS-Touch.
- Automatic AMS refresh, idle-gated catalog synchronization, reconnection. The configurable 30-minute catalog due interval is implemented in 0.1.1; unattended idle-only catalog scans remain open ([#2](https://github.com/MrKayveman/ams-touch/issues/2)).
- Expand telemetry validation to sustained printing, real reconnects, additional firmware and AMS models; maintain read-only semantics.
- Clone existing filament profiles before implementing creation from scratch; preserve tuning, change name, color and cost, leave original intact, verify synchronization and refresh catalog.
- RGBA/translucent color editing and rendering.
- More devices, languages, configurations and accessibility testing.
- Submit the validated native Unraid template to Community Applications (see [PACKAGING.md](PACKAGING.md)); catalog approval, stable-image pull on the maintainer host and broader Linux compatibility are separate checks.

## v0.2.0 — first-run reliability and native Unraid distribution
- Consolidate verified certificate setup, initial MQTT status snapshot, runtime compatibility, setup diagnostics, simplified template and Studio readiness gating.
- Combined candidate successfully tested on the supported P1S/AMS Unraid stack, including the clean setup, delayed Studio startup and actual NAS reboot. [Physical startup-during-print check (#38)](https://github.com/MrKayveman/ams-touch/issues/38) is deferred; automated gating checks pass.
