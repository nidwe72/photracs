#!/usr/bin/env bash
# side: app
# Installs the framework jar (the cyrodracs repo, a sibling of this repo in
# the workspace) into ~/.m2 when the framework code changed since the last
# install, so photracs (a standalone Maven project on that jar) builds
# against the current framework (separation phases S4c1, E2; guide:
# cyrodracs_docs dev/testing.md).
#
# The private switch (decision VM = A, phase VR1): pom.xml names the released
# framework (com.github.nidwe72.cyrodracs:cyrodracs:vX.Y.Z and the test
# support cyrodracs-test-support from JitPack; up to v0.1.0
# com.github.nidwe72:cyrodracs); this script writes the git-ignored
# .mvn/maven.config, which Maven reads on every build in this repo (./mvnw,
# IDE), with the coordinates of the local install instead (both artifacts): -Dcyrodracs.groupId=sciens -Dcyrodracs.version=<version in
# ../cyrodracs/pom.xml>. Without the file (a clone of photracs alone) the
# build uses the release. Same idea as the web app's pubspec_overrides.yaml.
# The UI tests ../photracs_tests_ui have their own switch of the same content
# (their testkit cyrodracs-testkit, a framework module since 0.3.0, phase
# D8b): this script writes it too when that repo is there; run.sh calls it.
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
SWITCH="$APP/.mvn/maven.config"
UI_SWITCH="$WS/photracs_tests_ui/.mvn/maven.config"   # the UI tests' own switch
# the framework's own version (project.version of cyrodracs/pom.xml)
VERSION="$(python3 - "$REPO/pom.xml" <<'PY'
import sys, xml.etree.ElementTree as ET
ns = {"m": "http://maven.apache.org/POM/4.0.0"}
v = ET.parse(sys.argv[1]).getroot().find("m:version", ns)
print(v.text.strip() if v is not None and v.text else "")
PY
)"
[ -n "$VERSION" ] || { echo "ensure-framework: no <version> in $REPO/pom.xml" >&2; exit 1; }
JAR_DIR="${HOME}/.m2/repository/sciens/cyrodracs/$VERSION"

# the private switch: local install instead of the release (kept up to date
# even when no install is needed)
write_switch() {  # file what
  local want; want="$(printf '%s\n' "-Dcyrodracs.groupId=sciens" "-Dcyrodracs.version=$VERSION")"
  if [ "$(cat "$1" 2>/dev/null)" != "$want" ]; then
    mkdir -p "$(dirname "$1")" && printf '%s\n' "$want" > "$1" \
      && echo "framework: private switch $2 -> sciens:$VERSION (local install)"
  fi
}
write_switch "$SWITCH" "photracs/.mvn/maven.config" || { echo "ensure-framework: cannot write $SWITCH" >&2; exit 1; }
if [ -d "$WS/photracs_tests_ui/.git" ]; then
  write_switch "$UI_SWITCH" "photracs_tests_ui/.mvn/maven.config" \
    || { echo "ensure-framework: cannot write $UI_SWITCH" >&2; exit 1; }
fi

framework_key() {
  { git -C "$REPO" rev-parse HEAD
    git -C "$REPO" diff HEAD
    git -C "$REPO" ls-files --others --exclude-standard -z | (cd "$REPO" && xargs -0 -r sha256sum)
  } | sha256sum | cut -c1-16
}

mkdir -p "$CACHE"
key="$(framework_key)" || { echo "ensure-framework: cannot read git state of $REPO" >&2; exit 1; }
if [ "${1:-}" != --force ] && [ "$(cat "$KEY_FILE" 2>/dev/null)" = "$key" ] \
   && ls "$JAR_DIR/cyrodracs-$VERSION.jar" \
         "$HOME/.m2/repository/sciens/cyrodracs-testkit/$VERSION/cyrodracs-testkit-$VERSION.jar" > /dev/null 2>&1; then
  exit 0
fi
echo "framework: installing the cyrodracs jars $VERSION (framework code changed) ..."
if (cd "$REPO" && ./mvnw -q install -DskipTests) > "$LOG" 2>&1; then
  echo "$key" > "$KEY_FILE"
  echo "framework: installed (key $key)"
else
  echo "ensure-framework: ./mvnw install at $REPO failed (see $LOG)" >&2
  exit 1
fi
