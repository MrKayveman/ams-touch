# AMS-Touch v0.1.8 — container distribution and fast GUI profile

This release makes AMS-Touch easier to install on the validated x86-64 Unraid/Linux Docker stack, while retaining the existing Bambu Studio/Pelorus prerequisites and source-based workflow. The project remains a community preview for one P1S with one original four-slot AMS, not a standalone slicer or native Windows automation tool.

## What's new

- Prebuilt public GitHub Container Registry image: `ghcr.io/mrkayveman/ams-touch:0.1.8`; `latest` advances only after the current stable release's checks pass. The package is [here](https://github.com/MrKayveman/ams-touch/pkgs/container/ams-touch).
- The maintainer's tested fast GUI profile is the default in the Docker image, fresh configuration and staged Unraid template: direct guarded HEX entry, Alt+N/Alt+S shortcuts, quick tabs and native scrolling, exact profile readiness polling and 0.5-second verified-readback settling. Explicit environment overrides still work. No exact pending/readback verification, idle admission, single-commit or GUI lock checks are removed.
- Container launches the WebUI by default, exposes port 8080, uses non-root UID/GID 10001 and persistent `/data`. No Docker socket or elevated capabilities required. Optional MQTT telemetry/verification and the host-side follower retain their existing opt-in configurations.
- GitHub Actions builds and tests Linux AMD64 images before publishing. Images include OCI source/version/revision metadata and license/third-party attribution.
- Staged Unraid Community Applications template and icon, including advanced performance options. **Not yet listed in Community Applications**; native template validation and submission remain outstanding.

## Installation and migration

See [PACKAGING.md](PACKAGING.md) for the versioned container install, exact performance defaults, Unraid candidate test and compatibility overrides. [DEPLOYMENT.md](DEPLOYMENT.md) covers backups, source upgrades and rollback. Keep the existing instance stopped while testing the new one; reserve Bambu Studio and operate only while idle. MQTT requires the existing certificate-trust configuration; no new outbound reporting or analytics.

## Validation and limitations

The registry candidate was pulled and tested on FrankenNAS on December 28, 2026: authenticated WebUI, non-root writable appdata, catalog refresh, persistence on restart, live humidity and temperature with verified MQTT, and automatic idle-gated read on startup. Applying the fast profile restored the expected quick filament-change behavior on the maintainer's original AMS/P1S. The final 0.1.8 image undergoes the automated release checks again; native Community Apps installation and broader printer/desktop validation remain pending. Disable individual optimizations if GUI incompatibilities occur; never blindly retry an uncertain assignment.
