# Changelog

## 0.2.0 — 2026-12-28 — first-run setup and startup reliability

- Automate verification and preparation of the printer MQTT certificate; choose the known legacy compatibility exception using the actual container TLS runtime and the exact trusted leaf.
- Diagnose certificate/secret mount, appdata, Pelorus TLS/authentication/connection and MQTT setup problems with sanitized actionable messages.
- Request one verified initial status snapshot, preserve existing idle and GUI guards, and wait for Bambu Studio desktop readiness before automatic reads.
- Simplify the Unraid template to four required install fields; configure Studio, preferences and optional MQTT through authenticated WebUI Settings with private persistence and safe application reload. Automatically authenticate printer certificates using the pinned official Bambu CA, verify the serial and save a fingerprint-specific local pin; retain the helper for advanced fallback.
- Open the dashboard during a prolonged startup wait without canceling the read. Independent native Auto Start toggles support normal boot without a follower script.
- Show verification/reconnection progress after saving WebUI Settings, automatically return to the dashboard once the reloaded application is reachable, and leave validation errors actionable without replaying a save.
- Retry startup-only preflight before any GUI interaction if Studio is still loading after host boot. Allow a longer bounded wait after one guarded Device navigation, recheck verified idle, and never replay an attempted action or slot read. Distinguish transient Pelorus HTTPS handshake failures from actual certificate verification failures, retrying only the former during startup.
- Keep Settings separate from display preferences with an accessible, touch-sized gear button at the right of the dashboard header.
- Live validation: native Unraid first-run setup, certificate enrollment, slot/catalog reads, fast assignment/readback, verified telemetry, delayed Studio startup and automatic four-slot read after an actual NAS reboot. Final runtime candidate `843b9caad1b9`: 346 Python tests, 7 JavaScript tests and image smoke check passed. Physical startup-during-print test remains open ([#38](https://github.com/MrKayveman/ams-touch/issues/38)); wider compatibility and Community Applications catalog review remain outstanding.

## 0.1.8 — container distribution and fast GUI defaults

- Add tested Linux AMD64 image build, isolated regression/startup checks, OCI metadata, and versioned GHCR publishing. Preserve source installs and explicit command overrides.
- Expose web port 8080, default to serve, and ensure a new data volume is writable by non-root UID/GID 10001.
- Bake the maintainer-validated ten-setting fast GUI profile into the image, fresh config.example and staged Unraid template. Guarded direct HEX entry, Alt shortcuts, profile readiness polling and half-second readback retain existing verification and fail-closed behavior; explicit overrides restore compatibility. MQTT fast reads and verification remain opt-in.
- Public candidate pulled and exercised on FrankenNAS, including catalog refresh, persisted snapshot, verified MQTT telemetry, automatic startup read and expected fast filament-change behavior. Native Unraid template installation, Community Apps review and wider compatibility testing remain outstanding.

## 0.1.7 — optional Unraid dependency follower management

- Implement host-only Unraid User Scripts scheduler management for [#20](https://github.com/MrKayveman/ams-touch/issues/20): install/adopt, status, disable/enable, configurable minute interval and uninstall.
- Adopt an exact legacy follower without rewriting its existing wrapper; repeated installation does not create duplicates. Preserve other User Scripts and reject ambiguous configuration.
- Guard maintenance with a persistent disable marker under the existing reconciliation lock. No independent Docker restart policy in live mode, no global Auto Start list changes, no Docker socket inside AMS-Touch.
- Validate live mode and Docker container identity before activation; stage scheduler files and attempt rollback on reported failure.
- 11 mocked Python host-script regression checks and 20 PHP fixture checks passed. CLI invocation, fresh installation, adoption, disable/enable, uninstall/reinstall, repeated install, scheduled execution, upstream CLI/WebUI start/stop and preservation of unrelated scripts and schedules passed on FrankenNAS. The installed schedule persisted across a real host reboot and both containers started. Unraid reported an unclean shutdown after the cache mount remained busy; the root cause is under investigation, so a clean post-install shutdown is not yet verified.
- Ordinary Docker hosts retain manual scheduling. No changes to UI, MQTT, printer safety, or assignment behavior.

## 0.1.6 — AMS viewport recovery

- Fix [#25](https://github.com/MrKayveman/ams-touch/issues/25): safely intersect partially off-screen AMS viewports with screenshot bounds, preserve scaling and coordinate guards, and require all five aligned edit icons.
- Add a specific error for unsafe viewport geometry rather than a generic Studio readiness error.
- Opt-in automatic window fitting and virtual-display growth during preflight; choose a sufficiently large advertised mode or use native Selkies Wayland resizing on HEADLESS outputs. Derive the requested dimensions from actual geometry, never shrink the display, and require fresh verification before proceeding.
- Both recovery switches default off; no changes to MQTT, assignment safety, persistent data, or printer firmware.
- Maintainer confirmed the viewport fix on FrankenNAS/P1S; 86 focused mocked regression tests passed. Full real-dependency test suite and wider compositor/display compatibility remain to be validated.

## 0.1.5 — touchscreen and performance update

- Catalog-driven manufacturer, material and color tiles, with exact profile variants, search, manual color and review.
- Frequently Used manufacturer shortcut ranked by verified successful changes; local persistent history and reset.
- Remove redundant assignment checkbox; retain explicit confirmation and manual idle fallback. Block mid-print editing.
- Move printer status into the operations sidebar; show last known state and timestamp when stale; improve startup loading and telemetry heading alignment.
- Restore guarded dismissal of recognized printer-information retrieval notices.
- Faster guarded profile navigation, direct HEX entry, conditional color picker and adjacent detection reuse; configurable readback settling with conservative fallback.
- Optional read-only MQTT slot identity mapping from custom and installed system presets; complete verified reports only, exact catalog match and GUI fallback.
- Optional post-commit MQTT verification, including a second opportunistic check before opening GUI readback. Retain single GUI commit, exact pending verification and safe GUI fallback.
- Add regression tests, timing diagnostics and configuration documentation. Maintainer observed 16.00–16.66s GUI assignments and 10.36s four-slot GUI read on final build. Earlier assignments took roughly 32–34s; tests used different profiles and are not a controlled benchmark. Final live assignments used GUI readback; MQTT assignment verification still needs live validation.

## 0.1.4 — 2026-12-24 — printer status and automatic startup reads

- Add optional passive printer status, progress, remaining minutes, layers, selected slot and advisory job mapping (#23). Independent 90-second state/field freshness and reconnect reset; no MQTT publish.
- Remove the permanent idle checkbox; fresh verified MQTT quiescence allows manual operation initiation, unknown/unavailable telemetry uses inline confirmation, and known activity blocks. Preserve explicit assignment review, GUI preflight, pending verification and readback. Recheck admission at start, during scans/reads and immediately before commit.
- Rename user-facing slot labels to Slot 1–Slot 4; preserve existing internal identifiers and saved snapshots.
- Tapping a protected slot displays an in-app explanation; distinguishes active/reserved slots from unknown availability without submitting an operation.
- Add default-enabled startup Read AMS (#17), with an explicit false setting to disable: one read-only sync with verified MQTT idle/quiescent reports, an existing catalog and the ordinary GUI lock/preflight. Wait up to ten minutes, never fall back to manual authorization, and cancel the waiting startup task when a manual operation is accepted. No catalog refresh or automatic writes.
- No mid-print slot editing or unattended catalog refresh. Internal1 passed all 197 Python tests in the maintainer’s NAS image. Internal3 passed 39 focused Python tests and the maintainer verified automatic startup reads on FrankenNAS. Full final-image regression, reconnect and wider hardware testing remain outstanding.

## 0.1.3 — 2026-12-23 — AMS telemetry and tablet dashboard

- Implement optional passive local MQTT subscription for issue #14: original AMS ID 0 raw relative humidity and internal temperature. No separate broker, cloud token, publish, or request command. Default off.
- Add original droplet visualization and temperature on the dashboard, independent field expiry, disconnect/reconnect handling, and safe unavailable states.
- Add explicit TLS verification options, optional mounted secret, sanitized API and documentation in MQTT-TELEMETRY.md.
- Add `AMS_TEMPERATURE_UNIT=C|F` for container-wide dashboard temperature display. Raw MQTT/API readings remain Celsius; invalid values fall back to C. Document passive report timing and freshness.
- Move Read AMS, Refresh catalog and their idle acknowledgement into a touch-sized left sidebar on wider displays; retain top controls on narrow displays and Lite mode for older browsers.
- Improve compact-tablet readability: larger humidity and temperature values, Last Reading as a third metric, and align telemetry beside the slot heading on wide compact panels; retain full-row layout on small displays.
- Keep the loading state inside the same compact telemetry bar. Add CSS asset regression checks.
- Show a full-width telemetry loading/reconnecting/stale banner with clear connection state and indeterminate activity indicator; configuration and subscription errors remain explicit.
- Add actual firmware humidity grade over the original droplet and local-time last valid receipt date/time (per-field when different). Fix cached-snapshot warning spanning the grid.
- Incorporate opt-in legacy X.509 compatibility while retaining verified TLS, with safer configuration diagnostics.
- Preserve existing GUI operations, manual idle confirmation, startup behavior, and data. Live RH/temperature, grade, timestamps and the compact tablet sidebar were demonstrated on the maintainer’s Unraid/P1S in cloud mode. Broader hardware, sustained printing and real reconnect validation remain outstanding. Temperature unit selection is explicitly documented in initial setup.

## 0.1.2 — container startup and dependency following

- Fix [#19](https://github.com/MrKayveman/ams-touch/issues/19): persist the resolved restart policy atomically in env.local; distinguish explicit settings, boot following and live following. Existing configurations without a mode remain explicit.
- With Unraid Auto Start enabled, boot-follow mode persists `always` so a deliberate shutdown stop does not leave AMS-Touch stopped after the next Docker startup. Disabled Auto Start resolves to `no`.
- Add an opt-in scheduled host follower that starts/stops the existing AMS-Touch Compose service according to the actual Bambu Studio container state; no Docker socket inside the application. Unknown or transitional states defer.
- Exclude the Docker CLI's transient plugin socket from configuration comparison; reject unrelated effective setting changes as before.
- Verified live following on Unraid 7.4.1 via CLI and scheduled Docker-tab start/stop. Graceful reboot validation deferred during a parity check; #19 remains open.
- No changes to filament operations, cached snapshots or printer activity detection. #2, #14, #15, #17 and #20 remain open.

## 0.1.1 — named palette color support and non-modal operations

- Correctly parse Bambu Studio named palette colors such as Black (#000000FF), preserving exact RGBA for pending verification and post-submit readback. The color picker can also open from an already named color.
- Report an explicit NOT committed error if pending settings are unreadable or do not match the request. No automatic commit retries or weakened comparison.
- Replace native Read AMS and Refresh catalog confirmation popups with an inline, per-operation idle/reserved-GUI acknowledgement. Assignment retains its explicit review.
- Includes all prior RC4 dialog recovery and Device navigation improvements.
- Resolves [#1](https://github.com/MrKayveman/ams-touch/issues/1) (loading/sync screens), [#3](https://github.com/MrKayveman/ams-touch/issues/3) (last-known slot restoration), [#4](https://github.com/MrKayveman/ams-touch/issues/4) (known blocking dialogs), [#5](https://github.com/MrKayveman/ams-touch/issues/5) (post-confirmation synchronization/readback), and [#13](https://github.com/MrKayveman/ams-touch/issues/13) (automatic Device navigation).
- Partially implements [#2](https://github.com/MrKayveman/ams-touch/issues/2): configurable catalog due interval (30 minutes by default, 0 to disable recurring reminders). Positive idle detection and unattended scans remain outstanding; the issue stays open.
- Deferred enhancements: [#14](https://github.com/MrKayveman/ams-touch/issues/14) (AMS humidity percentage) and [#15](https://github.com/MrKayveman/ams-touch/issues/15) (favorite filament profiles).

## 0.1.0-rc4 — guarded GUI recovery and improved readiness

- Loading screens and guarded recovery for unavailable data and in-progress operations.
- Configurable catalog refresh due interval; manual-only mode and no unattended scans yet.
- Last-known AMS snapshot restored as unverified/read-only after restart; host launch helper follows Bambu Studio startup policy.
- Known dialog preflight and bounded post-confirmation readback settling; no replay of assignments.
- Read-only SVG-derived activity diagnostic with current nozzle temperature OCR corroboration. High confidence requires active Pause/Stop and current nozzle above 200°C; unavailable/low temperature never overrides active controls.

- Automatic navigation from recognized Bambu Studio toolbar tabs to Device before confirmed WebUI reads, refreshes and assignments. Reverify AMS after a single navigation click.
- Safely close the known About, retrieving-printer-information, and Materials Setting dialogs. Never automatically Confirm or Reset material settings, or dismiss unknown dialogs.

The activity diagnostic is experimental and read-only. Automatic idle authorization, unattended refresh and automatic startup GUI reads remain disabled. Operator confirmation is still required. See DEPLOYMENT.md and ACTIVITY-TEST.md.

## 0.1.0-rc3 — automatic AMS pull after refresh

- Every successful WebUI catalog refresh automatically reads A1–A4 under the same operation lock and idle confirmation.
- First-run setup stays visible during both phases, then opens the populated dashboard.
- If the read fails after catalog save, retain the catalog, discard partial slot data and allow a manual read retry.

## 0.1.0-rc2 — first-run catalog setup

- Required first-run catalog refresh, with explicit idle confirmation and retry after failure.
- Server rejects WebUI reads and assignments without a valid catalog; existing valid catalogs skip setup.

## 0.1.0-rc1 — initial preview candidate

- Manual four-slot inspection and verified filament profile/color assignment.
- Catalog discovery and persistent color suggestions/overrides.
- Touch-first manufacturer navigation, Lite/Enhanced modes and per-browser Compact panel layout.
- Guarded keyboard shortcuts and direct accessibility scrollbar navigation, with configurable compatibility paths.
- Shared GUI operation lock, stale-settings checks, progress and bounded verification retries.
- Source-based Docker Compose installation and documentation.

Known scope: P1S with one original AMS in a tested English X11 session; manual idle confirmation; no unattended updates; RGB only; no profile cloning yet. See README and THIRD_PARTY for prerequisites and release restrictions.
