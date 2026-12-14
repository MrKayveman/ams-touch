# Changelog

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
