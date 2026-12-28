# AMS-Touch v0.2.0 — easier setup and reliable startup

## What's new

- One-shot, read-only MQTT status snapshot at startup, with the same verified idle, GUI exclusion, exact pending settings and readback safeguards. No MQTT printer-control or filament-setting commands.
- Automatic in-app printer certificate enrollment using the pinned official Bambu CA and verified serial; advanced certificate helper fallback and automatic legacy certificate compatibility for the known missing-extension case, checked using the actual container TLS runtime and exact trusted leaf.
- Specific WebUI and log diagnostics for missing certificate mounts, unreadable secret files, write failures, Pelorus connection/TLS/authentication and MQTT setup errors.
- Four-field Unraid template, authenticated WebUI setup for Studio and optional MQTT, private appdata settings persistence, automatic local application reload and automatic verified certificate enrollment. Performance defaults remain built into the image.
- A loading screen during setup verification and reload, followed by an automatic return to the dashboard. A desktop or laptop is recommended for the initial configuration; day-to-day use is designed for a touchscreen.
- A read-only Bambu Studio desktop readiness check before startup reads, plus bounded preflight retries if the Studio window appears before its Device/AMS controls are ready; no replay after an attempted GUI action or slot read. Transient Pelorus HTTPS handshake interruptions are retried during startup, without changing TLS verification or ignoring genuine certificate verification errors. Normal native Unraid boot uses independent Auto Start toggles and does not require a separate host follower script.
- Startup waiting screen automatically returns to the dashboard after a prolonged wait; background startup read is not canceled.

## Installation and compatibility

Read [Unraid setup](UNRAID-SETUP.md) and [MQTT telemetry](MQTT-TELEMETRY.md). The image remains Linux AMD64, non-root UID/GID 10001, for an original four-slot AMS and P1S using LinuxServer Bambu Studio with Pelorus. Native Windows Bambu Studio is unsupported. Reserve the Studio GUI whenever automatic reading could run; set AMS_AUTO_READ_ON_START=false otherwise. Keep MQTT TLS verified; Pelorus HTTPS trust is separate.

Existing template installations retain saved environment values and mappings. Refresh the template or adjust them manually for the simplified defaults, and back up appdata before updating. No automatic permission changes are made, and the certificate helper never overwrites a different existing certificate.

## Known issues and workarounds

- **AMS profiles or colors revert after successful readback:** Similar rollback has been reported in Bambu Studio independent of AMS-Touch ([upstream issue #13830](https://github.com/bambulab/BambuStudio/issues/13830)). Restarting the Bambu Studio container while the printer is idle may restore normal synchronization. Verify a manual Studio edit persists, then read AMS again before editing or printing. See the [troubleshooting workaround](README.md#known-upstream-issue-ams-filament-settings-revert-after-a-successful-assignment) and [AMS-Touch #34](https://github.com/MrKayveman/ams-touch/issues/34). The underlying cause is not confirmed; no assignment timing changes or automatic retries are introduced.

## Validation and remaining scope

The maintainer verified a clean native Unraid installation, WebUI setup and certificate enrollment, catalog and slot reads, fast assignment/readback, MQTT telemetry, delayed Bambu Studio startup and automatic AMS reading after an actual NAS reboot. The final runtime candidate `candidate-843b9caad1b9` passed 346 Python tests, seven JavaScript tests and the container smoke test. Startup during an active print has automated idle-gating coverage but still requires [physical validation (#38)](https://github.com/MrKayveman/ams-touch/issues/38). Wider printer/desktop compatibility remains unvalidated. Community Applications catalog review is separate from the GitHub release; until approved, use the registry image/manual native template.

## Docker images

The release workflow builds and validates the image before publishing `ghcr.io/mrkayveman/ams-touch:0.2.0` and `:latest`. Pin `:0.2.0` for a predictable version; use [PACKAGING.md](PACKAGING.md) for installation and rollback.
