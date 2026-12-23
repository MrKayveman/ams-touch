#!/bin/sh
# Shared host-side functions; never source env.local as executable shell code.
fail() { printf '%s\n' "$*" >&2; exit 1; }
compose() { docker compose --env-file env.local "$@"; }

load_restart_config() {
    [ -f env.local ] && [ ! -L env.local ] ||
        fail 'env.local must be a regular file (not a symlink).'
    # An exported value would mask the persisted configuration on this invocation.
    [ "${AMS_RESTART_MODE+x}" != x ] && [ "${AMS_RESTART_POLICY+x}" != x ] ||
        fail 'Unset exported AMS_RESTART_MODE/AMS_RESTART_POLICY; configure them in env.local.'
    config=$(compose config --environment 2>/dev/null) ||
        fail 'Cannot read Compose environment; check Docker Compose and env.local.'
    mode=$(printf '%s\n' "$config" | sed -n 's/^AMS_RESTART_MODE=//p')
    policy=$(printf '%s\n' "$config" | sed -n 's/^AMS_RESTART_POLICY=//p')
    mode=${mode:-explicit}
    case "$mode" in explicit|follow|live) :;; *) fail 'Invalid AMS_RESTART_MODE (explicit, follow or live).';; esac
}

persist_policy() {
    desired=$1
    if [ "$policy" = "$desired" ]; then return; fi
    # Atomic replacement in the same directory. Preserve unrelated lines, keep
    # credentials private, and validate the staged Compose environment before use.
    umask 077
    original=$(cksum < env.local)
    staged=$(mktemp .env.local.restart.XXXXXX)
    trap 'rm -f "$staged"' EXIT
    trap 'exit 1' HUP INT TERM
    awk -v policy="$desired" '
      /^[[:space:]]*(export[[:space:]]+)?AMS_RESTART_POLICY([[:space:]]*[:=]|[[:space:]]*$)/ {
        if (++seen > 1) exit 1
        print "AMS_RESTART_POLICY=" policy
        next
      }
      { print }
      END { if (!seen) print "AMS_RESTART_POLICY=" policy }
    ' env.local > "$staged" || fail 'Duplicate restart policy entries; simplify env.local and retry.'
    candidate=$(docker compose --env-file "$staged" config --environment 2>/dev/null) ||
        fail 'Staged restart configuration did not validate; env.local unchanged.'
    actual=$(printf '%s\n' "$candidate" | sed -n 's/^AMS_RESTART_POLICY=//p')
    [ "$actual" = "$desired" ] ||
        fail 'Cannot persist restart policy; check env.local for conflicting entries.'
    # Protect multiline/interpolated values and all other effective settings.
    # Docker Compose injects a per-invocation CLI plugin socket; it is not stable configuration.
    before=$(printf '%s\n' "$config" | sed -e '/^AMS_RESTART_POLICY=/d' -e '/^DOCKER_CLI_PLUGIN_SOCKET=/d' | LC_ALL=C sort)
    after=$(printf '%s\n' "$candidate" | sed -e '/^AMS_RESTART_POLICY=/d' -e '/^DOCKER_CLI_PLUGIN_SOCKET=/d' | LC_ALL=C sort)
    [ "$before" = "$after" ] ||
        fail 'Restart policy change would alter other environment settings; env.local unchanged.'
    [ "$(cksum < env.local)" = "$original" ] ||
        fail 'env.local changed during reconciliation; retry.'
    mv -f "$staged" env.local
    trap - EXIT HUP INT TERM
    policy=$desired
    printf 'Persisted AMS_RESTART_POLICY=%s in env.local\n' "$policy"
}

valid_container() {
    case "$1" in ''|-*|*[!a-zA-Z0-9_.-]*) fail 'Invalid container name or ID';; esac
}
