# AMS-Touch v0.2.0 — easier setup and reliable startup

## What's new

- One-shot, read-only MQTT status snapshot at startup, with the same verified idle, GUI exclusion, exact pending settings and readback safeguards. No MQTT printer-control or filament-setting commands.
- Automatic in-app printer certificate enrollment using the pinned official Bambu CA and verified serial; advanced certificate helper fallback and automatic legacy certificate compatibility for the known missing-extension case, checked using the actual container TLS runtime and exact trusted leaf.
- Specific WebUI and log diagnostics for missing certificate mounts, unreadable secret files, write failures, Pelorus connection/TLS/authentication and MQTT setup errors.
- Four-field Unraid template, authenticated WebUI setup for Studio and optional MQTT, private appdata settings persistence, automatic local application reload and automatic verified certificate enrollment. Performance defaults remain built into the image.
- A loading screen during setup verification and reload, followed by an automatic return to the dashboard. A desktop or laptop is recommended for the initial configuration; day-to-day use is designed for a touchscreen.
- A read-only Bambu Studio desktop readiness check before startup reads. Normal native Unraid boot uses independent Auto Start toggles and does not require a separate host follower script.
- Startup waiting screen automatically returns to the dashboard after a prolonged wait; background startup read is not canceled.

## Installation and compatibility

Read [Unraid setup](UNRAID-SETUP.md) and [MQTT telemetry](MQTT-TELEMETRY.md). The image remains Linux AMD64, non-root UID/GID 10001, for an original four-slot AMS and P1S using LinuxServer Bambu Studio with Pelorus. Native Windows Bambu Studio is unsupported. Reserve the Studio GUI whenever automatic reading could run; set AMS_AUTO_READ_ON_START=false otherwise. Keep MQTT TLS verified; Pelorus HTTPS trust is separate.

Existing template installations retain saved environment values and mappings. Refresh the template or adjust them manually for the simplified defaults, and back up appdata before updating. No automatic permission changes are made, and the certificate helper never overwrites a different existing certificate.

Community Applications submission remains pending; the pre-release candidate requires full CI and live fresh-install/restart/assignment validation before stable publishing.
