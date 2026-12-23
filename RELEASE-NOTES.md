# AMS-Touch v0.1.3 — AMS telemetry and tablet dashboard

This release adds optional AMS environment readings for
[#14](https://github.com/MrKayveman/ams-touch/issues/14), plus a refined touch dashboard.

- Actual raw relative humidity percentage and internal AMS temperature on
  the existing dashboard, with an original SVG droplet.
- Passive LAN MQTT report subscription integrated in AMS-Touch; no separate
  broker or Home Assistant. Opt-in, disabled by default, no request or publish
  commands. No change to GUI-based filament management or idle acknowledgement.
- Certificate verification defaults on; optional local trust configuration,
  secret-file support, independent stale handling and bounded reconnects.
- Reports are read only in memory and sanitized before the existing authenticated
  API exposes the measurements, actual humidity grade and last receipt timestamps. Missing readings remain unavailable.
- Add full date/time of the last valid receipt and the firmware grade overlay on the original droplet. Correct cached-snapshot grid warning.
- Add selectable Celsius or Fahrenheit dashboard temperature via `AMS_TEMPERATURE_UNIT`, default Celsius; explicitly choose the units during initial setup and document passive update timing.
- Move the read/refresh controls and idle acknowledgement into a left-side operation navigation on wider screens; preserve top controls on narrow screens and both presentation modes.
- Improve wide compact tablet layout: larger telemetry values and Last Reading as a third metric beside the slot heading.
- Make initial loading, reconnecting, stale data and configuration errors prominent across the full telemetry banner.
- Incorporate the opt-in legacy certificate compatibility setting successfully tested on Unraid, retaining certificate verification.

See [MQTT-TELEMETRY.md](MQTT-TELEMETRY.md) for the reasons, architecture,
credentials, TLS tradeoffs, compatibility, testing, and troubleshooting.
Follow [DEPLOYMENT.md](DEPLOYMENT.md) to preserve configuration and data.
Image tag: ams-touch:0.1.3 (built locally from source).

## Verification and remaining work

Live testing on the maintainer’s Unraid/P1S in cloud mode showed 32% RH, temperature around 27–28°C, humidity grade D, and last-reading timestamps in the updated compact dashboard on a 1200×600 tablet. Offline JavaScript and MQTT parser/lifecycle tests cover loading, stale fields, disconnects, read-only behavior and unit conversion. Full host-side image regression, sustained printing and real reconnect testing remain outstanding; other AMS models are not validated. The earlier v0.1.2 release's Unraid live-follow behavior remains unchanged; real reboot testing (#19) and host scheduler automation (#20) are still outstanding. #2, #15 and #17 remain open. See CHANGELOG.md for historical releases.

## Install or upgrade

Download the release source ZIP or clone tag v0.1.3. Preserve your existing private env.local, Compose adjustments and persistent data. Build locally using Docker Compose. For a new install, choose C or F via AMS_TEMPERATURE_UNIT while editing env.local; telemetry remains opt-in. See README.md and DEPLOYMENT.md.
