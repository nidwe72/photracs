#!/usr/bin/env bash
# side: app
# The migration runner for photracs databases (separation phases S4c1, E2;
# T1): the framework's generic runner cyrodracs/tools/apply-migrations.sh
# (in the sibling cyrodracs repo, found by the workspace locator) with
# photracs' own A scripts (photracs/src/main/resources/db/migrations-app).
#
#   photracs/tools/apply-migrations.sh <db>           apply every pending script
#   photracs/tools/apply-migrations.sh <db> --check   list applied/pending, change nothing
#
# Runs from any working directory; everything else (number order, legacy
# rule, backups into cyrodracs_db/backups) as the framework runner, see its
# header and cyrodracs_docs dev/howtos.md, "Write and apply a database migration".
# Environment: CYRODRACS_WORKSPACE (else the workspace is found by walking up
# to the folder that holds cyrodracs_db/). Exit 2 = framework runner not found.
set -euo pipefail

# --- workspace (dev/howtos.md, "Find the workspace from a script or test") --
find_workspace() {
  if [ -n "${CYRODRACS_WORKSPACE:-}" ]; then
    (CDPATH= cd -- "$CYRODRACS_WORKSPACE" && pwd) && return
    echo "apply-migrations: CYRODRACS_WORKSPACE=$CYRODRACS_WORKSPACE is not a folder" >&2; return 1
  fi
  local d; d="$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
  while [ "$d" != / ]; do
    [ -d "$d/cyrodracs_db" ] && { echo "$d"; return 0; }
    d="$(dirname "$d")"
  done
  echo "apply-migrations: workspace not found (no cyrodracs_db/ above this script; set CYRODRACS_WORKSPACE)" >&2; return 1
}
WS="$(find_workspace)" || exit 2
HERE="$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
APP="$(dirname "$HERE")"
RUNNER="$WS/cyrodracs/tools/apply-migrations.sh"
[ -x "$RUNNER" ] || { echo "apply-migrations: framework runner $RUNNER not found" >&2; exit 2; }
exec "$RUNNER" --app-folder "$APP/src/main/resources/db/migrations-app" "$@"
