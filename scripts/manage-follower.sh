#!/bin/sh
# Host-only Unraid User Scripts integration; no Docker socket inside AMS-Touch.
set -eu
cd "$(dirname "$0")/.."
command -v php >/dev/null 2>&1 || { echo 'PHP CLI required for Unraid User Scripts integration. On other hosts use the documented manual schedule.' >&2; exit 1; }
exec php scripts/manage-follower.php "$@"
