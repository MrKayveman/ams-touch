# AMS-Touch v0.1.5 — Touchscreen and performance update

A major usability update for the original four-slot AMS on the Bambu Lab P1S. Designed for an older touchscreen tablet, with faster operations and the same guarded Bambu Studio write path.

## Touchscreen improvements

- Choose manufacturer → material family → labeled color tile using your existing Bambu Studio catalog. Exact profile variants, search and manual color adjustments remain available.
- Frequently Used appears first on the manufacturer page. It learns from verified successful filament changes, with local persistent history and a reset option.
- Streamlined review: one Confirm & apply tap with verified idle, or explicit Confirm idle & apply when automatic idle evidence is unavailable. No redundant checkbox.
- Printer status has its own section at the bottom of the operations sidebar. Stale status retains the last reported state and timestamp, clearly marked unverified.
- Full-page startup progress explains initialization and automatic AMS reads. Humidity, temperature and Last Reading are aligned; the redundant MQTT caption is removed.
- Restore guarded dismissal of the recognized printer-information retrieval notice.

## Performance improvements

- On the maintainer's FrankenNAS/P1S, earlier GUI assignments took roughly 32–34 seconds; the final tested build completed two profile-and-color assignments in 16.00 and 16.66 seconds — roughly half the original time.
- Four-slot GUI read completed in 10.36 seconds in the final test.
- Faster guarded native HEX entry, optional readiness-based profile navigation, reuse of adjacent verified detection and configurable post-commit settling. Skip the color picker when the actual selected color already matches.
- Optional fast Read AMS resolves a recent complete verified MQTT snapshot against mounted custom and installed system filament presets and the existing catalog. A successful earlier four-slot resolution took 0.01 seconds; incomplete or ambiguous reports fall back to the GUI.
- Optional independent post-commit MQTT verification can skip GUI readback only when a fresh complete verified report exactly matches the requested slot profile and color. A second opportunistic check is available before GUI readback. The final two live assignments used the GUI fallback; MQTT verification speed gains remain to be validated live.

These are observed timings from one deployment, not controlled universal benchmarks. Studio response times and hardware vary. No MQTT write commands, no required LAN-only mode, no automatic commit retries, and no mid-print editing. Exact pending verification, operation admission and committed readback remain mandatory.

## Upgrade

Preserve your existing private env.local, certificate/secret mounts, Compose customization and persistent data. See [config.example](config.example) for all available settings and the optional faster configuration; see [DEPLOYMENT.md](DEPLOYMENT.md) and [MQTT-TELEMETRY.md](MQTT-TELEMETRY.md) for setup, read-only preset mounts and compatibility switches.

Builds locally as `ams-touch:0.1.5`. Tested on the maintainer's P1S/Unraid setup; broader printer, firmware, reconnect and browser validation remains outstanding.

Free and open source. Feedback and contributions welcome.
