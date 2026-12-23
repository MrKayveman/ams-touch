#!/bin/sh
# Run on the Docker host, not inside AMS-Touch. Never mount the Docker socket.
set -eu
[ "$#" -eq 1 ] || { echo 'Usage: sh scripts/compose-up.sh BAMBU_STUDIO_CONTAINER' >&2; exit 2; }
cd "$(dirname "$0")/.."
. ./scripts/restart-common.sh
upstream=$1
valid_container "$upstream"
load_restart_config
case "$mode" in
    explicit)
        printf 'Explicit restart policy: %s (upstream following disabled)\n' "${policy:-unless-stopped}"
        ;;
    follow)
        engine=$(docker inspect --type container --format '{{.HostConfig.RestartPolicy.Name}}' "$upstream") ||
            fail 'Cannot inspect Bambu Studio restart policy.'
        case "$engine" in
            always|unless-stopped) desired=$engine ;;
            no|on-failure|'') desired=no ;;
            *) fail 'Unknown upstream restart policy; refusing to guess.' ;;
        esac
        # When present, Unraid's independent Auto Start list takes precedence.
        # Use always even if Unraid explicitly stopped containers at shutdown.
        list=${AMS_UNRAID_AUTOSTART_FILE:-/var/lib/docker/unraid-autostart}
        if [ -e "$list" ]; then
            [ -f "$list" ] && [ -r "$list" ] || fail 'Cannot read Unraid Auto Start list.'
            name=$(docker inspect --type container --format '{{.Name}}' "$upstream") ||
                fail 'Cannot inspect Bambu Studio name.'
            name=${name#/}
            valid_container "$name"
            enabled=$(awk -v name="$name" '$1 == name { found=1 } END { print found+0 }' "$list")
            case "$enabled" in 1) desired=always;; 0) desired=no;; *) fail 'Cannot determine Unraid Auto Start.';; esac
        fi
        persist_policy "$desired"
        printf 'Following Bambu Studio boot policy: %s\n' "$policy"
        ;;
    live)
        # No independent engine restart: only the host follower decides when to run.
        persist_policy no
        compose up --no-start --build ams-touch
        sh scripts/follow-bambu.sh "$upstream"
        printf '%s\n' 'Live follow configured. Schedule scripts/follow-bambu.sh on the host to maintain the dependency.'
        exit 0
        ;;
esac
compose up -d --build ams-touch
