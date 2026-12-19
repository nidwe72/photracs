#!/usr/bin/env bash
# side: app
# Installs the framework jar (the cyrodracs repo root) into ~/.m2 when the
# framework code changed since the last install, so photracs/ (a standalone
# Maven project on that jar) builds against the current framework
# (separation phase S4c1; guide: cyrodracs_docs dev/testing.md).
#
#   photracs/tools/ensure-framework.sh          install if stale, else nothing
#   photracs/tools/ensure-framework.sh --force  install anyway
#
# Key: the repo's HEAD tree without photracs/ + the uncommitted diff outside
# photracs/ + the untracked files outside photracs/; stored in
# photracs/.cache/framework.key. A change inside photracs/ never reinstalls.
# The install is "./mvnw -q install -DskipTests" at the repo root (the gate
# runs the framework's unit tests itself). Log: photracs/.cache/framework-install.log.
# Used by photracs/dev-app.sh, photracs_tests_ui/run.sh, tools/gate.sh and
# photracs/tools/apply-migrations.sh (which needs no jar, but keeps the rule
# in one place for the scripts that build). Exit 0 = up to date, 1 = install failed.
set -uo pipefail

HERE="$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
APP="$(dirname "$HERE")"           # cyrodracs/photracs
REPO="$(dirname "$APP")"           # cyrodracs (the framework at the root)
CACHE="$APP/.cache"
KEY_FILE="$CACHE/framework.key"
LOG="$CACHE/framework-install.log"
JAR_DIR="${HOME}/.m2/repository/sciens/cyrodracs/0.0.1-SNAPSHOT"

framework_key() {
  { git -C "$REPO" ls-tree HEAD | awk -F'\t' '$2 != "photracs"'
    git -C "$REPO" diff HEAD -- . ':(exclude)photracs'
    git -C "$REPO" ls-files --others --exclude-standard -z -- . ':(exclude)photracs' \
      | (cd "$REPO" && xargs -0 -r sha256sum)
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
