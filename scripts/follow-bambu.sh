#!/bin/sh
# One host-side reconciliation. Schedule regularly (e.g. every minute on Unraid).
# No Docker socket inside either service; no GUI or printer commands.
set -eu
[ "$#" -eq 1 ] || { echo 'Usage: sh scripts/follow-bambu.sh BAMBU_STUDIO_CONTAINER' >&2; exit 2; }
cd "$(dirname "$0")/.."
. ./scripts/restart-common.sh
upstream=$1
valid_container "$upstream"
load_restart_config
[ "$mode" = live ] || exit 0
[ "$policy" = no ] || fail 'Live follow requires AMS_RESTART_POLICY=no; run compose-up.sh first.'
# Serialize scheduled runs. Fail rather than concurrently issuing start/stop.
command -v flock >/dev/null 2>&1 || fail 'Live follow requires the host flock utility.'
umask 077
exec 9> .ams-follow.lock
flock -n 9 || exit 0
[ ! -e .ams-follow.disabled ] || exit 0
# Use the configured Compose project (including COMPOSE_PROJECT_NAME, if set).
target=$(compose ps -a -q ams-touch 2>/dev/null) || exit 0
[ -n "$target" ] || exit 0
case "$target" in *[!a-fA-F0-9]*) fail 'Expected exactly one AMS-Touch container ID; no action taken.';; esac
# Inspect by name/ID, but mutate only the immutable inspected target ID.
up=$(docker inspect --type container --format '{{.Id}} {{.State.Status}}' "$upstream" 2>/dev/null) || exit 0
ams=$(docker inspect --type container --format '{{.Id}} {{.State.Status}} {{.HostConfig.RestartPolicy.Name}} {{index .Config.Labels "com.docker.compose.service"}}' "$target" 2>/dev/null) || exit 0
# Docker statuses and IDs cannot contain whitespace.
set -f
set -- $up
[ "$#" -eq 2 ] || exit 0
up_id=$1; up_state=$2
set -- $ams
[ "$#" -eq 4 ] || exit 0
ams_id=$1; ams_state=$2; ams_policy=$3; ams_service=$4
[ "$up_id" != "$ams_id" ] || fail 'Upstream and target containers must differ.'
[ "$ams_service" = ams-touch ] || fail 'Target is not the AMS-Touch Compose service.'
[ "$ams_policy" = no ] || fail 'AMS-Touch has an independent engine restart policy; reconcile with compose-up.sh first.'
case "$up_state:$ams_state" in
    running:created|running:exited) action=start ;;
    created:running|exited:running|dead:running) action=stop ;;
    *) exit 0 ;; # No action on ambiguous/transitional states or already matched states.
esac
# Recheck the upstream by its supplied name to catch a concurrent restart/recreate.
latest=$(docker inspect --type container --format '{{.Id}} {{.State.Status}}' "$upstream" 2>/dev/null) || exit 0
[ "$latest" = "$up" ] || exit 0
case "$action" in
    start) docker start "$ams_id" >/dev/null ;;
    stop) docker stop --time 10 "$ams_id" >/dev/null ;;
esac
printf 'AMS-Touch: %s (Bambu Studio %s)\n' "$action" "$up_state"
