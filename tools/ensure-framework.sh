#!/usr/bin/env bash
# side: app
# Installs the framework jar (the cyrodracs repo, a sibling of this repo in
# the workspace) into ~/.m2 when the framework code changed since the last
# install, so photracs (a standalone Maven project on that jar) builds
# against the current framework (separation phases S4c1, E2; guide:
# cyrodracs_docs dev/testing.md).
#
#   tools/ensure-framework.sh          install if stale, else nothing
#   tools/ensure-framework.sh --force  install anyway
#
# Key: HEAD + uncommitted diff + untracked files of the whole cyrodracs repo
# (same rule as code_key in dev-app.sh and photracs_tests_ui/run.sh); stored
# in photracs/.cache/framework.key. A change in photracs never reinstalls.
# The install is "./mvnw -q install -DskipTests" in cyrodracs (the gate runs
# the framework's unit tests itself). Log: photracs/.cache/framework-install.log.
# Used by photracs/dev-app.sh, photracs_tests_ui/run.sh and the gate.
# Environment: CYRODRACS_WORKSPACE (else the workspace is found by walking up
# to the folder that holds cyrodracs_db/). Exit 0 = up to date, 1 = install
# failed, 2 = workspace or cyrodracs repo not found.
set -uo pipefail

# --- workspace (dev/howtos.md, "Find the workspace from a script or test") --
find_workspace() {
  if [ -n "${CYRODRACS_WORKSPACE:-}" ]; then
    (CDPATH= cd -- "$CYRODRACS_WORKSPACE" && pwd) && return
    echo "ensure-framework: CYRODRACS_WORKSPACE=$CYRODRACS_WORKSPACE is not a folder" >&2; return 1
  fi
  local d; d="$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
  while [ "$d" != / ]; do
    [ -d "$d/cyrodracs_db" ] && { echo "$d"; return 0; }
    d="$(dirname "$d")"
  done
  echo "ensure-framework: workspace not found (no cyrodracs_db/ above this script; set CYRODRACS_WORKSPACE)" >&2; return 1
}
WS="$(find_workspace)" || exit 2
HERE="$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
APP="$(dirname "$HERE")"           # photracs
REPO="$WS/cyrodracs"               # the framework
[ -d "$REPO/.git" ] || { echo "ensure-framework: framework repo $REPO not found" >&2; exit 2; }
CACHE="$APP/.cache"
KEY_FILE="$CACHE/framework.key"
LOG="$CACHE/framework-install.log"
JAR_DIR="${HOME}/.m2/repository/sciens/cyrodracs/0.0.1-SNAPSHOT"

framework_key() {
  { git -C "$REPO" rev-parse HEAD
    git -C "$REPO" diff HEAD
    git -C "$REPO" ls-files --others --exclude-standard -z | (cd "$REPO" && xargs -0 -r sha256sum)
  } | sha256sum | cut -c1-16
}

mkdir -p "$CACHE"
key="$(framework_key)" || { echo "ensure-framework: cannot read git state of $REPO" >&2; exit 1; }
if [ "${1:-}" != --force ] && [ "$(cat "$KEY_FILE" 2>/dev/null)" = "$key" ] \
   && ls "$JAR_DIR"/cyrodracs-0.0.1-SNAPSHOT.jar > /dev/null 2>&1; then
  exit 0
fi
echo "framework: installing the cyrodracs jar (framework code changed) ..."
if (cd "$REPO" && ./mvnw -q install -DskipTests) > "$LOG" 2>&1; then
  echo "$key" > "$KEY_FILE"
  echo "framework: installed (key $key)"
else
  echo "ensure-framework: ./mvnw install at $REPO failed (see $LOG)" >&2
  exit 1
fi
