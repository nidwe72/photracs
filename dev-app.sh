#!/usr/bin/env bash
# side: app
# The development app in one command (separation phase S0c, decisions QF3,
# PL, J; in the photracs repo since E2; guide: cyrodracs_docs admin/setup.md,
# "Starting"):
#
#   photracs/dev-app.sh start    (re)start backend on 8090 and web app on 8383
#   photracs/dev-app.sh status   what listens on 8090 / 8383, backend ready?
#   photracs/dev-app.sh stop     stop both
#
# start:
#   1. stop whatever listens on 8090 and 8383
#   2. back up the dev databases (photracs/tools/backup.sh, R5-Q4, BS)
#   3. install the framework jar when the framework changed
#      (tools/ensure-framework.sh), build the photracs jar only when the
#      cyrodracs or the photracs repo changed (one key over both, same as
#      photracs_tests_ui/run.sh) and run it from its own copy
#      photracs/.cache/dev-backend.jar: tests, run.sh
#      and gate.sh rebuild target/ but never touch this copy (J); log:
#      photracs/backend.log
#   4. wait until POST /graphql {__typename} answers
#   5. build the web app photracs_frontend (BACKEND_URL=http://localhost:8090)
#      into photracs/.cache/dev-web only when the app, the library
#      cyrodracs_frontend or the app's pubspec_overrides.yaml changed (one
#      key, E5a); before the build photracs_frontend/tools/prepare-build.sh
#      writes the override if missing (only when the library exists) and
#      copies the library HEAD's pubspec.lock; after the build
#      prepare-build.sh --restore puts back the app's committed lock (DP1),
#      so git status stays clean; serve it with
#      python3 -m http.server on 127.0.0.1:8383; log: .cache/dev-web.log
#   6. register both with parley (parley.sh service), if parley is installed
# start refuses while a gate holds the gate lock cyrodracs/.cache/gate.lock
# (impl-speed GS6: the gate builds the same folders).
# status and stop find the processes by their port, never by class name.
# A code change needs "photracs/dev-app.sh start" again (no hot reload).
#
# Environment: CYRODRACS_WORKSPACE, FLUTTER, DEV_BACKEND_PORT (8090),
# DEV_WEB_PORT (8383), DEV_APP_NO_BACKUP=1 (skip step 2, for trials only),
# PARLEY (path of parley.sh; empty = do not register).
# Exit 0 = ok, 1 = failed, 2 = usage.
set -uo pipefail

# --- workspace (dev/howtos.md, "Find the workspace from a script or test") --
find_workspace() {
  if [ -n "${CYRODRACS_WORKSPACE:-}" ]; then
    (CDPATH= cd -- "$CYRODRACS_WORKSPACE" && pwd) && return
    echo "dev-app: CYRODRACS_WORKSPACE=$CYRODRACS_WORKSPACE is not a folder" >&2; return 1
  fi
  local d; d="$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
  while [ "$d" != / ]; do
    [ -d "$d/cyrodracs_db" ] && { echo "$d"; return 0; }
    d="$(dirname "$d")"
  done
  echo "dev-app: workspace not found (no cyrodracs_db/ above this script; set CYRODRACS_WORKSPACE)" >&2; return 1
}
WS="$(find_workspace)" || exit 2
FRAMEWORK="$WS/cyrodracs"
APP="$WS/photracs"
FRONTEND_APP="$WS/photracs_frontend"   # the web app (E5a)
FRONTEND_LIB="$WS/cyrodracs_frontend"   # the framework library it builds on
CACHE="$APP/.cache"
BACKEND_PORT="${DEV_BACKEND_PORT:-8090}"
WEB_PORT="${DEV_WEB_PORT:-8383}"
BACKEND_URL="http://localhost:$BACKEND_PORT"
APP_URL="http://localhost:$WEB_PORT"
DART_DEFINES=("--dart-define=BACKEND_URL=$BACKEND_URL")
JAR="$CACHE/dev-backend.jar"
WEB_DIR="$CACHE/dev-web"
BACKEND_LOG="$APP/backend.log"
WEB_LOG="$CACHE/dev-web.log"
BUILD_LOG="$CACHE/dev-build.log"
FLUTTER="${FLUTTER:-$WS/../flutter/bin/flutter}"
[ -x "$FLUTTER" ] || FLUTTER="$(command -v flutter || true)"
PARLEY="${PARLEY-$WS/../parley/parley.sh}"

usage() { sed -n '3,9p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }
die() { echo "dev-app: $*" >&2; exit 1; }

# pid listening on a TCP port (empty when the port is free)
port_pid() { ss -ltnpH "sport = :$1" 2>/dev/null | grep -oE 'pid=[0-9]+' | head -1 | cut -d= -f2; }
port_busy() { ss -ltnH "sport = :$1" 2>/dev/null | grep -q .; }
pid_cmd() { tr '\0' ' ' < "/proc/$1/cmdline" 2>/dev/null; }

backend_ready() {
  [ "$(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'Content-Type: application/json' \
        -d '{"query":"{__typename}"}' "$BACKEND_URL/graphql" 2>/dev/null)" = 200 ]
}

parley_service() {  # start|stop name [text]
  [ -n "$PARLEY" ] && [ -x "$PARLEY" ] || return 0
  if [ "$1" = stop ]; then  # "no service <name>" when it was not registered: fine
    "$PARLEY" service list 2>/dev/null | grep -q "^$2"$'\t' || return 0
  fi
  "$PARLEY" service "$@" > /dev/null 2>&1 || echo "dev-app: note: parley.sh service $1 $2 failed" >&2
}

stop_port() {  # port label
  local port="$1" label="$2" pid
  port_busy "$port" || { echo "$label ($port): not running"; return 0; }
  pid="$(port_pid "$port")"
  [ -n "$pid" ] || die "$label: port $port is in use by a process of another user; stop it by hand"
  kill "$pid" 2>/dev/null
  for _ in $(seq 1 30); do port_busy "$port" || break; sleep 0.5; done
  if port_busy "$port"; then kill -9 "$pid" 2>/dev/null; sleep 1; fi
  port_busy "$port" && die "$label: port $port still in use (pid $pid)"
  echo "$label ($port): stopped (pid $pid)"
}

# Same key as photracs_tests_ui/run.sh: HEAD + uncommitted diff + untracked files + extra.
code_key() {
  { git -C "$1" rev-parse HEAD
    git -C "$1" diff HEAD
    git -C "$1" ls-files --others --exclude-standard -z | (cd "$1" && xargs -0 -r sha256sum)
    echo "${2:-}"
  } | sha256sum | cut -c1-16
}

# The backend jar holds framework and app: one key over both repos (E2) and
# the hash of the installed framework jar (BF1a = A, taken after
# ensure-framework.sh; ../cyrodracs/tools/app-jar.sh package deletes an old
# target jar holding another framework jar and checks the new one).
APP_JAR="$FRAMEWORK/tools/app-jar.sh"
backend_key() { echo "$(code_key "$FRAMEWORK") $(code_key "$APP") fw-jar $("$APP_JAR" hash "$APP")" | sha256sum | cut -c1-16; }
# The web build holds app and library (through the ignored override, whose
# content code_key misses): one key over both + the override + the defines (E5a).
web_key() {
  echo "$(code_key "$FRONTEND_APP") $(code_key "$FRONTEND_LIB")" \
    "$(cat "$FRONTEND_APP/pubspec_overrides.yaml" 2>/dev/null || echo no-override)" \
    "${DART_DEFINES[*]}" | sha256sum | cut -c1-16
}

do_stop() {
  stop_port "$WEB_PORT" "web app"; parley_service stop webapp
  stop_port "$BACKEND_PORT" "backend"; parley_service stop backend
}

do_status() {
  local port label pid rc=0
  for port in "$BACKEND_PORT" "$WEB_PORT"; do
    label="web app"; [ "$port" = "$BACKEND_PORT" ] && label="backend"
    if port_busy "$port"; then
      pid="$(port_pid "$port")"
      echo "$label ($port): running, pid ${pid:-?}: $( [ -n "$pid" ] && pid_cmd "$pid" | cut -c1-120 )"
    else
      echo "$label ($port): not running"; rc=1
    fi
  done
  if port_busy "$BACKEND_PORT"; then
    if backend_ready; then echo "backend: answers on $BACKEND_URL/graphql"; else echo "backend: not answering (yet); see $BACKEND_LOG"; rc=1; fi
  fi
  [ "$(cat "$CACHE/dev-backend.key" 2>/dev/null)" = "$(backend_key)" ] \
    || echo "note: backend code changed since the last build; photracs/dev-app.sh start rebuilds"
  [ "$(cat "$CACHE/dev-web.key" 2>/dev/null)" = "$(web_key)" ] \
    || echo "note: frontend code changed since the last build; photracs/dev-app.sh start rebuilds"
  [ $rc = 0 ] && echo "app: $APP_URL"
  return $rc
}

do_start() {
  mkdir -p "$CACHE"
  [ -d "$FRAMEWORK/.git" ] || die "framework repo $FRAMEWORK not found"
  [ -d "$FRONTEND_APP/.git" ] || die "web app repo $FRONTEND_APP not found"
  [ -n "$FLUTTER" ] || die "flutter not found (set FLUTTER)"
  # a gate runs (impl-speed GS6): it installs the framework and builds
  # photracs/target and the web app in its stage A; never at the same time
  local lock="$FRAMEWORK/.cache/gate.lock"
  if [ -f "$lock" ] && ! flock -n "$lock" true 2>/dev/null; then
    die "a gate runs and holds the gate lock ($(cat "$lock" 2>/dev/null)); start the dev app when it has finished"
  fi
  do_stop

  if [ "${DEV_APP_NO_BACKUP:-}" = 1 ]; then
    echo "backup: skipped (DEV_APP_NO_BACKUP=1)"
  else
    "$APP/tools/backup.sh" | grep '^Backed up' || die "backup of the dev databases failed"
  fi

  : > "$BUILD_LOG"
  local key
  "$APP/tools/ensure-framework.sh" || die "framework install failed"
  key="$(backend_key)"
  if [ ! -f "$JAR" ] || [ "$(cat "$CACHE/dev-backend.key" 2>/dev/null)" != "$key" ]; then
    echo "building backend ..."
    "$APP_JAR" package "$APP" photracs >> "$BUILD_LOG" 2>&1 \
      || die "backend build failed (see $BUILD_LOG)"
    local jar; jar="$(ls "$APP"/target/photracs-*.jar 2>/dev/null | grep -v plain | head -1)"
    [ -n "$jar" ] || die "backend build produced no jar"
    cp "$jar" "$JAR.tmp" && mv "$JAR.tmp" "$JAR" && echo "$key" > "$CACHE/dev-backend.key"
  else
    echo "backend: code unchanged, using $JAR"
  fi

  key="$(web_key)"
  if [ ! -f "$WEB_DIR/index.html" ] || [ "$(cat "$CACHE/dev-web.key" 2>/dev/null)" != "$key" ]; then
    echo "building web app ..."
    FLUTTER="$FLUTTER" "$FRONTEND_APP/tools/prepare-build.sh" 2>&1 | tee -a "$BUILD_LOG" | grep '^prepare-build:'
    if [ "${PIPESTATUS[0]}" != 0 ]; then
      "$FRONTEND_APP/tools/prepare-build.sh" --restore >> "$BUILD_LOG" 2>&1
      die "web app preparation failed (see $BUILD_LOG)"
    fi
    (cd "$FRONTEND_APP" && "$FLUTTER" build web --release "${DART_DEFINES[@]}" --output "$WEB_DIR") \
      >> "$BUILD_LOG" 2>&1
    local wrc=$?
    # put back the app's committed pubspec.lock before the key is taken (DP1)
    "$FRONTEND_APP/tools/prepare-build.sh" --restore 2>&1 | tee -a "$BUILD_LOG" | grep '^prepare-build:'
    [ "${PIPESTATUS[0]}" = 0 ] || die "could not restore photracs_frontend/pubspec.lock (see $BUILD_LOG)"
    [ $wrc = 0 ] || die "web build failed (see $BUILD_LOG)"
    web_key > "$CACHE/dev-web.key"
  else
    echo "web app: code unchanged, using $WEB_DIR"
  fi

  # detached: both keep running after this script ends
  setsid nohup java -jar "$JAR" "--server.port=$BACKEND_PORT" \
    > "$BACKEND_LOG" 2>&1 < /dev/null &
  local bpid=$!
  echo "backend: starting on $BACKEND_PORT (log $BACKEND_LOG) ..."
  local ready=0
  for _ in $(seq 1 120); do
    backend_ready && { ready=1; break; }
    kill -0 "$bpid" 2>/dev/null || break
    sleep 1
  done
  [ $ready = 1 ] || die "backend did not answer on $BACKEND_URL/graphql (see $BACKEND_LOG)"
  echo "backend: ready on $BACKEND_URL/graphql"
  parley_service start backend "backend $BACKEND_PORT"

  setsid nohup python3 -m http.server "$WEB_PORT" --bind 127.0.0.1 --directory "$WEB_DIR" \
    > "$WEB_LOG" 2>&1 < /dev/null &
  local ok=0
  for _ in $(seq 1 20); do
    [ "$(curl -s -o /dev/null -w '%{http_code}' "$APP_URL/" 2>/dev/null)" = 200 ] && { ok=1; break; }
    sleep 0.5
  done
  [ $ok = 1 ] || die "web server did not answer on $APP_URL (see $WEB_LOG)"
  parley_service start webapp "web app $WEB_PORT"
  echo "app: $APP_URL"
}

case "${1:-}" in
  start)  do_start ;;
  stop)   do_stop ;;
  status) do_status ;;
  -h|--help|help) usage ;;
  *) usage; exit 2 ;;
esac
