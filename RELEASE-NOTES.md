# AMS-Touch v0.1.7 — optional Unraid follower management

A host-side maintenance release for [#20](https://github.com/MrKayveman/ams-touch/issues/20). It makes the existing opt-in live dependency mode easier to install, maintain and remove without manually configuring an Unraid User Script.

## What's new

- Automatically install a persistent Unraid User Scripts schedule, or adopt a recognized existing legacy follower without duplication.
- Configurable polling interval (default one minute), status, disable/enable, and uninstall commands.
- Persistent maintenance marker prevents queued follower jobs from restarting AMS-Touch while disabled.
- Validate the actual Compose container and restart policy before activation; preserve unrelated User Scripts, refuse ambiguous configuration, and attempt rollback on reported scheduler errors.
- Existing explicit and boot-only modes are unchanged. Ordinary Docker hosts can still schedule the same host-side reconciliation script manually.

## Getting started

On the Docker host, with the printer idle, Bambu Studio reserved, and a configured live-mode Compose service:

```sh
sh scripts/manage-follower.sh install bambustudio
sh scripts/manage-follower.sh status
```

Before maintenance:

```sh
sh scripts/manage-follower.sh disable
# Perform maintenance.
sh scripts/manage-follower.sh enable
```

See [FOLLOWER.md](FOLLOWER.md) for prerequisites, backups, migration, interval selection, manual-stop behavior and rollback. See [DEPLOYMENT.md](DEPLOYMENT.md) for application upgrades. Never expose the Docker socket to the AMS-Touch container.

## Validation

11 mocked Python host-script regression checks and 20 PHP fixture checks passed; real CLI entry-point execution was verified separately. The maintainer verified adoption, fresh install, enable/disable, uninstall/reinstall, repeated install, scheduled restart, CLI and WebUI upstream start/stop and preserved unrelated scripts and schedules on FrankenNAS. In one scheduled restart test AMS-Touch was observed running again within five seconds after the stop completed; polling delay varies with schedule timing. The installed follower survived a real host reboot and AMS-Touch started with Bambu Studio. Unraid reported an unclean shutdown because the cache mount remained busy; investigation is ongoing and a clean post-install shutdown has not yet been verified.

No changes to the touchscreen, MQTT, GUI assignments or printer safety constraints. No automatic installer for other Linux schedulers and no native Unraid Docker-column changes are included.
