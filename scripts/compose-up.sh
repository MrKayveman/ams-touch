#!/bin/sh
# Run on the Docker host, not inside AMS-Touch. Never mount the Docker socket.
set -eu
if [ "$#" -ne 1 ]; then
    echo 'Usage: sh scripts/compose-up.sh BAMBU_STUDIO_CONTAINER' >&2
    exit 2
fi
upstream=$1
case "$upstream" in ''|-*|*[!a-zA-Z0-9_.-]*) echo 'Invalid container name or ID' >&2; exit 2;; esac
cd "$(dirname "$0")/.."
policy=$(docker inspect --type container --format '{{.HostConfig.RestartPolicy.Name}}' "$upstream")
case "$policy" in
    always|unless-stopped) AMS_RESTART_POLICY=$policy ;;
    no|on-failure|'') AMS_RESTART_POLICY=no ;;
    *) echo 'Unknown upstream restart policy; refusing to guess.' >&2; exit 1 ;;
esac
# Unraid stores its independent Auto Start list as: container-name [delay].
# Read only; never edit Unraid's configuration. The engine policy provides boot startup.
list=${AMS_UNRAID_AUTOSTART_FILE:-/var/lib/docker/unraid-autostart}
if [ -e "$list" ]; then
    [ -r "$list" ] || { echo 'Cannot read Unraid Auto Start list.' >&2; exit 1; }
    name=$(docker inspect --type container --format '{{.Name}}' "$upstream")
    name=${name#/}
    enabled=$(awk -v name="$name" '$1 == name { found=1 } END { print found+0 }' "$list")
    if [ "$enabled" = 1 ] && [ "$AMS_RESTART_POLICY" = no ]; then
        AMS_RESTART_POLICY=unless-stopped
    fi
fi
export AMS_RESTART_POLICY
printf 'AMS-Touch restart policy: %s (based on %s)\n' "$AMS_RESTART_POLICY" "$upstream"
docker compose --env-file env.local up -d --build
