# Changelog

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
