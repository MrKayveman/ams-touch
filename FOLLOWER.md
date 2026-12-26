# Host-side dependency follower

AMS-Touch supports three opt-in startup policy modes through the existing host
helper. The new v0.1.7 manager installs a persistent schedule for live mode
on Unraid using the installed User Scripts plugin. It does not install the
plugin itself, manage Bambu Studio, or change printer settings.

| Mode in env.local | Use |
| --- | --- |
| `explicit` (default) | Ordinary Docker restart policy. No follower. |
| `follow` | Inherit the upstream boot policy when running the Compose helper; no runtime supervision. Rerun the helper after upstream policy changes. |
| `live` | Reconcile actual container states periodically. AMS-Touch's independent Docker restart policy must be `no`. |

## Prerequisites

- Both containers on the same Docker host; use the existing AMS-Touch
  source/Compose project and actual Bambu Studio container name.
- Host account with access to Docker and the scheduler configuration
  (typically root on Unraid); Docker Compose, PHP CLI, and `flock`.
- Installed Unraid User Scripts plugin with its initialized persistent and
  runtime schedule directories and cron updater. Tested with User Scripts
  2025.06.21 on Unraid 7.4.1. Other versions are not yet validated.
- A regular, persistent env.local. Keep secrets private. Persist any custom
  `COMPOSE_PROJECT_NAME` there, rather than exporting it only in your shell.
  Do not export `AMS_RESTART_MODE`, `AMS_RESTART_POLICY`, or
  `COMPOSE_PROJECT_NAME` when running the manager.

The manager verifies the schedule files agree with the supported plugin layout
and checks that Docker resolves exactly one AMS-Touch Compose service with
restart policy `no` and a distinct upstream container. It refuses to guess
when an existing wrapper, schedule, or configuration is ambiguous.
Close the User Scripts scheduling page before changes; its editor does not
share the manager's lock.

## Install or adopt

Ensure the printer is idle, reserve Studio for AMS-Touch, finish any active
AMS operation and back up the existing project and scheduler first. If Studio
cannot be reserved at container start, set `AMS_AUTO_READ_ON_START=false`
before recreating AMS-Touch.

For a fresh setup, set the mode in env.local (replace any existing entry):

```ini
AMS_RESTART_MODE=live
AMS_RESTART_POLICY=no
```

Disable AMS-Touch's separate Unraid Auto Start toggle if one exists. Leave
Bambu Studio's Auto Start as desired. For fresh setup or whenever changing the
mode or Compose settings, run:

```sh
sh scripts/compose-up.sh bambustudio
```

This builds/creates the existing target and reconciles once unless maintenance
has disabled the follower. It does not start or stop the upstream container.
The manager only installs the scheduler; it does not build or start either
container itself. For an already correctly configured live-mode deployment,
you can install the host manager without rebuilding the image.

Run from the deployed AMS-Touch project directory on the host:

```sh
sh scripts/manage-follower.sh install bambustudio
sh scripts/manage-follower.sh status
```

Replace `bambustudio` with the actual upstream container name. Default
cadence is once a minute for a new schedule. Existing recognized wrappers
are adopted in place only if they match the supported exact format for this
project, without creating a duplicate or overwriting their body. A new install
uses a project-specific generated name beginning with `AMSTouchFollower`.
Existing schedule cadence is retained when no interval is supplied.

To set an interval explicitly, for example five minutes:

```sh
sh scripts/manage-follower.sh install bambustudio 5
```

The supported interval values in minutes are 1, 2, 3, 4, 5, 6, 10, 12, 15,
20, 30 and 60. Polling delay can be up to the selected interval plus operation
time, or longer if Docker or the host is unavailable. This is not instantaneous
event delivery or a guarantee that Studio has finished initializing.

For an existing manual schedule not matching the recognized User Scripts
wrapper, remove or migrate that schedule deliberately before using the manager.
The manager cannot detect arbitrary cron entries, other scheduler services or
a second project on the host. Do not run multiple followers for the same
target. Existing disabled markers are cleared only on successful install or
enable. No core Unraid UI files are modified.

## Maintenance and manual stops

```sh
sh scripts/manage-follower.sh disable
sh scripts/manage-follower.sh status
# Only after successful disable, stop AMS-Touch for maintenance:
docker compose --env-file env.local stop ams-touch
# Perform maintenance.
sh scripts/manage-follower.sh enable
sh scripts/manage-follower.sh status
```

Disable removes the follower from the custom cron schedule, retains its
configured interval, and writes a persistent `.ams-follow.disabled` marker.
The reconciliation script checks this under its existing host lock, so queued
invocations of the updated script defer as well. The displayed interval in
status is the saved schedule, not an indication that a disabled job is running.

Neither disable nor enable directly starts or stops containers. Once enabled,
the next scheduled reconciliation may start or stop AMS-Touch. A manually
stopped AMS-Touch will otherwise be restarted if Studio is confirmed running.
If upstream is confirmed stopped, a running AMS-Touch is stopped; transitional
or unavailable states defer. A missing target is never created by the follower.

For live-mode rebuilds, disable first, build/create with
`sh scripts/compose-up.sh bambustudio` and enable only after maintenance is
complete. Verify the desired state. A disabled managed schedule is not
automatically re-enabled by a normal build or reboot.

## Uninstall or switch mode

```sh
sh scripts/manage-follower.sh uninstall
sh scripts/manage-follower.sh status
```

Uninstall removes only the identified wrapper and its User Scripts schedule.
It leaves the disable marker to suppress stale queued invocations and does
not delete AMS-Touch, env.local, persistent data or Docker containers.
Unrelated files and schedules are preserved. An old script directory may
remain if it contains unrelated files. Reinstall can create and enable a new
wrapper; the manager clears the marker after successful activation.

When switching to explicit or boot-only mode, first disable or uninstall the
managed schedule (or disable/remove your manual schedule). Set the selected
mode in env.local, set the intended explicit restart policy if applicable, and
run the Compose helper. Removing the follower does not change the currently
configured live mode or restart policy automatically.

## Other Docker hosts

Automatic scheduler installation is currently Unraid-only. A normal Linux
Docker/Compose installation does not require PHP or User Scripts. Use a
persistent host scheduler, such as a root/user cron job with the appropriate
Docker privileges, to run:

```sh
cd /absolute/path/to/ams-touch
sh scripts/follow-bambu.sh bambustudio
```

Set a suitable schedule, for example every minute. Ensure the scheduler
uses the same Compose project, and that the host mount and Docker daemon
are available. Disable/remove the manual schedule before intentionally
stopping AMS-Touch or changing modes. If migrating from the managed Unraid
installation, its disable marker must not remain when intentionally enabling
manual following; remove the marker only after confirming no old managed or
queued scheduler jobs remain and that the manual job targets the right project.
Do not grant additional privileges to the web application or mount the host
Docker socket.

## Backups and rollback (Unraid)

Before installing or removing a schedule, back up the deployed project scripts
and the persistent User Scripts configuration to a private location outside
both directories, e.g. from the project directory:

```sh
umask 077
BACKUP="../ams-touch-follower-backup-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BACKUP" &&
  cp -a scripts "$BACKUP/" &&
  cp -a /boot/config/plugins/user.scripts "$BACKUP/"
```

The manager stages files and attempts to restore the previous schedule,
runtime schedule, cron configuration, wrapper and marker on a reported
write/update failure. If rollback fails, it attempts to leave following
disabled and reports an error. An interruption or power loss during a
multi-file update may need manual recovery: these updates are not a single
atomic transaction.

If status refuses because the persistent/runtime schedule or custom cron
diverges, inspect the User Scripts configuration and apply the intended
schedules using the plugin UI before retrying. Do not overwrite unrelated
schedule edits from an old backup. If reverting to a previous AMS-Touch
version, stop or disable all follower schedules before restoring the previous
scripts and settings. Restore the chosen legacy schedule through User Scripts
only after verifying the upstream, Compose project and restart policy.
See DEPLOYMENT.md for full application rollback.

## Tests and troubleshooting

PHP fixture checks must run on a host with PHP, not inside the AMS-Touch
container. They use temporary directories and mock Docker/cron actions:

```sh
php -l scripts/manage-follower.php
php -l tests/test_manage_follower.php
php tests/test_manage_follower.php
```

For a CLI smoke test, `sh scripts/manage-follower.sh status` should report
the identified follower or that none is installed. An invalid action must
fail rather than silently succeeding.

For live verification, while no printer or AMS operation is running:

1. Install/adopt; check one schedule and the expected cadence. Repeat install
   and check for duplicates.
2. Disable and enable; verify the status/marker; uninstall and reinstall.
3. Confirm unrelated User Scripts and schedule rows have not changed.
4. With Bambu Studio running, stop AMS-Touch only. It should return after the
   next scheduled reconciliation. Stop/start the upstream from both the
   Docker UI and CLI; AMS-Touch should follow.
5. Before rebooting, leave any shell working directory under an array/cache mount (e.g. `cd /`) and close sessions holding files on those mounts. Reboot cleanly when safe. With upstream Auto Start enabled, verify both
   containers eventually run and status still shows the schedule enabled.
   A disabled follower should remain disabled across restart.
6. Check the WebUI normally after startup. A running container is not
   equivalent to fresh printer idle evidence or available Studio GUI.

If following does not happen, inspect the mode/policy in env.local, actual
container restart policy, Docker availability, scheduler status, and the
User Scripts execution logs. The native Unraid Docker tab may still show
"3rd Party" rather than the follower state; the CLI status is authoritative
for the managed schedule configuration, not a live guarantee of cron health.

The application itself remains subject to its existing startup-read,
idle-gating, and GUI safety settings.
