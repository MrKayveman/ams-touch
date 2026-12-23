# AMS-Touch v0.1.2 — container startup and dependency following

This focused patch builds on v0.1.1. It addresses the reported Unraid
startup-policy persistence problem (#19) and adds an opt-in live dependency
follower for same-host deployments.

## What's new

- The host launch helper can persist the resolved restart policy in env.local
  instead of exporting it only for the current Compose invocation.
  Configuration validation ignores Docker CLI's transient plugin socket while
  continuing to reject unintended changes to other effective settings.
- With boot following enabled, Unraid Auto Start ON resolves to `always`
  (including graceful stop/reboot); OFF resolves to `no`. Without an Unraid
  list, the helper follows the upstream Docker engine boot policy.
- Optional live-state following uses a scheduled **host** script to start
  AMS-Touch when Bambu Studio is running, and stop AMS-Touch when Studio is
  confirmed stopped. No Docker socket or daemon privileges in AMS-Touch.
  Live following requires a persistent host schedule; the package does not
  install or alter global Unraid settings.
- Explicit restart policies remain independent. Existing settings without
  the new mode are treated as explicit to avoid silently changing behavior.
- Invalid, ambiguous or unavailable runtime status does not authorize a
  container lifecycle action. No automatic GUI actions or material writes.

## Upgrade

Back up the existing env.local, source and persistent /data, then follow
[DEPLOYMENT.md](DEPLOYMENT.md). Image tag: `ams-touch:0.1.2` (built locally
from source). For the live dependency mode, set `AMS_RESTART_MODE=live`,
run `sh scripts/compose-up.sh bambustudio`, and configure the host schedule
as described in README. For boot-policy-only following, use
`AMS_RESTART_MODE=follow`. Reuse the existing Compose project and data path.

## Validation and issue scope

- [#19](https://github.com/MrKayveman/ams-touch/issues/19): implementation
  and mocked host CLI regression tests included. Tested successfully on Unraid
  7.4.1: upgraded from 0.1.1, rebuilt with the persisted live policy, manually
  reconciled stopped/running Bambu Studio, and confirmed scheduled start/stop
  from the Docker tab. A graceful host reboot was intentionally deferred while
  the NAS was running a parity check. Boot-only mode is covered by mocked
  tests, not a live reboot. #19 remains open for reboot verification.
- [#20](https://github.com/MrKayveman/ams-touch/issues/20): automated host
  scheduler installation/removal is a future enhancement; live mode currently
  requires manual schedule configuration.
- [#2](https://github.com/MrKayveman/ams-touch/issues/2): configurable catalog
  due interval remains available; no unattended GUI scans.
- [#17](https://github.com/MrKayveman/ams-touch/issues/17): automatic startup
  slot read remains deferred, pending reliable positive idle detection.
- [#14](https://github.com/MrKayveman/ams-touch/issues/14) and
  [#15](https://github.com/MrKayveman/ams-touch/issues/15): actual humidity
  percentage and filament favorites are still planned, not included.

All application GUI, catalog and assignment behavior is unchanged from 0.1.1.
Operator idle and GUI reservation confirmation remains required. A running
Bambu Studio container is not proof of printer readiness or idle state.
