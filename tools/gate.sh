#!/usr/bin/env bash
# side: app
# The full gate: one command for every check of a phase, over the framework
# and the application (separation phase S0b, decision R5-Q5; since the repo
# split phase E3 in the photracs repo, the framework keeps a small gate in
# cyrodracs/tools/gate.sh; guide: cyrodracs_docs dev/testing.md, "The gate").
# No check may pass silently: a missing folder or repo, a skipped suite or a
# pending migration is red.
#
#   tools/gate.sh fast [--strict]   during the work (about 1.5-2 min)
#   tools/gate.sh full [--strict]   at the end of a phase: fast + flutter test
#                                   + UI tests (about 25-30 min); docs check
#                                   always strict here
#   tools/gate.sh start <phase>     append a start record (HEADs, DB hashes,
#                                   newest backup, last test counts) to
#                                   parley .../application-framework-separation/start-records.md
#
# fast:
#   1. port 8090: refuse when a backend runs there from target/classes or
#      Maven (spring-boot:run would be rebuilt under it); a jar is fine
#   2. backend tests (two Maven projects, counted together): the
#      framework's unit tests in cyrodracs (./mvnw test, also writing the
#      GraphQL schema to a scratch file), then
#      photracs/tools/ensure-framework.sh (install the framework jar when
#      stale) and the Spring tests in photracs (./mvnw test; decision FT)
#   3. flutter test, when the frontend code changed since the last green gate
#   4. importer tests (photracs/tools/importer/tests)
#   5. photracs/tools/apply-migrations.sh --check on the dev DB and the
#      snapshot: "0 pending"
#   6. migration ledger (version, sha256) identical in both DBs
#   7. photracs/tools/config-diff.sh: no configuration drift
#   8. snapshot unchanged in git (photracs_tests_ui/snapshot/)
#   9. schema from step 2 equals docs/reference/_generated/schema.graphqls
#  10. cyrodracs_docs build.sh build and check (--strict with --strict)
# full adds: flutter test always, photracs_tests_ui/run.sh, the backend.log
# of that run says "Database migrations: up to date (", and check --strict.
# Test counts: FAIL 0 and PASS > 0 per suite; SKIP must equal the newest
# start record (never fixed numbers).
#
# Exit 0 = all green, 1 = a check failed, 2 = usage / refused to run.
# Logs: photracs/.cache/gate/<run>/,
# counts: photracs/.cache/gate.counts. Environment: CYRODRACS_WORKSPACE,
# FLUTTER, GATE_START_RECORDS (other start-records file, for trials),
# GATE_DEV_PORT (other dev backend port, for trials),
# GATE_DEV_DB / GATE_SNAPSHOT_DB (other databases, for trials).
set -uo pipefail

# --- workspace (dev/howtos.md, "Find the workspace from a script or test") --
find_workspace() {
  if [ -n "${CYRODRACS_WORKSPACE:-}" ]; then
    (CDPATH= cd -- "$CYRODRACS_WORKSPACE" && pwd) && return
    echo "gate: CYRODRACS_WORKSPACE=$CYRODRACS_WORKSPACE is not a folder" >&2; return 1
  fi
  local d; d="$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
  while [ "$d" != / ]; do
    [ -d "$d/cyrodracs_db" ] && { echo "$d"; return 0; }
    d="$(dirname "$d")"
  done
  echo "gate: workspace not found (no cyrodracs_db/ above this script; set CYRODRACS_WORKSPACE)" >&2; return 1
}
WS="$(find_workspace)" || exit 2
BACKEND="$WS/cyrodracs"   # the framework
APP="$WS/photracs"        # the application (this repo)
FRONTEND="$WS/cyrodracs_frontend"
DOCS="$WS/cyrodracs_docs"
UITESTS="$WS/photracs_tests_ui"
DEV_DB="${GATE_DEV_DB:-$WS/cyrodracs_db/appConfig.db}"
SNAP_DB="${GATE_SNAPSHOT_DB:-$UITESTS/snapshot/photracs.db}"
SCHEMA_DOC="$DOCS/docs/reference/_generated/schema.graphqls"
START_RECORDS="${GATE_START_RECORDS:-$WS/../parley/projects/cyrodracs/application-framework-separation/start-records.md}"
FLUTTER="${FLUTTER:-$WS/../flutter/bin/flutter}"
[ -x "$FLUTTER" ] || FLUTTER="$(command -v flutter || true)"
CACHE="$APP/.cache"
COUNTS="$CACHE/gate.counts"
FRONT_KEY="$CACHE/gate.frontend.key"
DEV_PORT="${GATE_DEV_PORT:-8090}"
# Required repos, explicit (plan-ef.md section 8): grows with the split,
# photracs_frontend since E5a, + photracs_docs (F1).
REPOS=(cyrodracs cyrodracs_frontend cyrodracs_docs photracs_tests_ui photracs photracs_frontend)

usage() { sed -n '3,16p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }

MODE="${1:-}"; shift || true
STRICT=0; PHASE=""
case "$MODE" in
  fast|full)
    for a in "$@"; do
      case "$a" in --strict) STRICT=1 ;; *) echo "gate: unknown option $a" >&2; usage; exit 2 ;; esac
    done
    [ "$MODE" = full ] && STRICT=1 ;;
  start)
    PHASE="${1:-}"; [ -n "$PHASE" ] || { usage; exit 2; } ;;
  -h|--help|help) usage; exit 0 ;;
  *) usage; exit 2 ;;
esac

mkdir -p "$CACHE"
for r in "${REPOS[@]}"; do
  [ -d "$WS/$r/.git" ] || { echo "gate: repo $WS/$r not found" >&2; exit 2; }
done

# Same key as photracs_tests_ui/run.sh: HEAD + uncommitted diff + untracked files.
code_key() {
  { git -C "$1" rev-parse HEAD
    git -C "$1" diff HEAD
    git -C "$1" ls-files --others --exclude-standard -z | (cd "$1" && xargs -0 -r sha256sum)
  } | sha256sum | cut -c1-16
}

# counts file: one line "<suite> <pass> <fail> <skip> <date>" per suite
count_get() { awk -v s="$1" '$1 == s { print $2 "/" $3 "/" $4 }' "$COUNTS" 2>/dev/null; }
count_set() {  # suite pass fail skip
  local tmp; tmp="$(mktemp)"
  { grep -v "^$1 " "$COUNTS" 2>/dev/null; echo "$1 $2 $3 $4 $(date '+%Y-%m-%d %H:%M')"; } > "$tmp"
  mv "$tmp" "$COUNTS"
}

# ============================================================================
if [ "$MODE" = start ]; then
  mkdir -p "$(dirname "$START_RECORDS")"
  {
    echo
    echo "## $PHASE: $(date '+%Y-%m-%d %H:%M')"
    echo
    for r in "${REPOS[@]}"; do
      dirty="clean"; [ -n "$(git -C "$WS/$r" status --porcelain)" ] && dirty="DIRTY"
      echo "- $r: $(git -C "$WS/$r" rev-parse --short HEAD) $dirty"
    done
    echo "- dev DB sha256: $(sha256sum "$DEV_DB" | cut -d' ' -f1)"
    echo "- snapshot sha256: $(sha256sum "$SNAP_DB" | cut -d' ' -f1)"
    newest="$(ls -t "$WS/cyrodracs_db/backups" 2>/dev/null | head -1)"
    echo "- newest backup: ${newest:-none}"
    line=""
    for s in backend flutter importer ui; do
      c="$(count_get $s)"; [ -n "$c" ] && line="$line $s $c,"
    done
    if [ -n "$line" ]; then
      echo "- counts (pass/fail/skip, last gate run $(awk '{print $5" "$6}' "$COUNTS" | sort | tail -1)):${line%,}"
    else
      echo "- counts: none yet (no gate run)"
    fi
  } >> "$START_RECORDS"
  echo "gate: start record for $PHASE appended to $START_RECORDS"
  tail -n 11 "$START_RECORDS"
  exit 0
fi

# ============================================================================
RUN="$CACHE/gate/$(date +%Y-%m-%dT%H-%M-%S)"
mkdir -p "$RUN"
MARK="$RUN/.started"; touch "$MARK"
RESULTS=()
FAILED=0
ok()   { RESULTS+=("PASS  $1"); echo "PASS  $1"; }
bad()  { RESULTS+=("FAIL  $1"); echo "FAIL  $1"; FAILED=1; }
note() { RESULTS+=("SKIP  $1"); echo "SKIP  $1"; }

# skipped tests compared with the newest start record (if it has counts)
start_skip() {  # suite -> skip count of the newest start record, or empty
  [ -f "$START_RECORDS" ] || return 0
  awk '/^## /{line=""} /^- counts \(/{line=$0} END{print line}' "$START_RECORDS" \
    | grep -oE "$1 [0-9]+/[0-9]+/[0-9]+" | cut -d/ -f3
}
judge_counts() {  # name pass fail skip
  local name="$1" p="$2" f="$3" s="$4" want
  want="$(start_skip "$name")"
  if [ "$f" != 0 ]; then bad "$name tests: $p passed, $f failed, $s skipped"; return 1; fi
  if [ "$p" -le 0 ] 2>/dev/null; then bad "$name tests: none passed (ran nothing?)"; return 1; fi
  if [ -n "$want" ] && [ "$s" != "$want" ]; then
    bad "$name tests: $s skipped, start record has $want"; return 1
  fi
  ok "$name tests: $p passed, 0 failed, $s skipped${want:+ (as at start)}"
  count_set "$name" "$p" "$f" "$s"
}

echo "gate $MODE$([ $STRICT = 1 ] && echo ' (strict)')  workspace $WS  logs $RUN"

# --- 1. dev backend on 8090 -------------------------------------------------
if ss -ltn "sport = :$DEV_PORT" | grep -q LISTEN; then
  pid="$(ss -ltnpH "sport = :$DEV_PORT" | grep -oE 'pid=[0-9]+' | head -1 | cut -d= -f2)"
  cmd="$( [ -n "$pid" ] && tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null )"
  if [ -z "$cmd" ]; then
    echo "REFUSED  port $DEV_PORT is in use by a process the gate cannot inspect; stop it first"; exit 2
  fi
  case "$cmd" in
    *target/classes*|*spring-boot:run*|*plexus-classworlds*)
      echo "REFUSED  a dev backend runs on $DEV_PORT from target/classes (pid $pid);"
      echo "         the backend tests would rebuild its classes. Stop it and use photracs/dev-app.sh start (jar copy)."
      exit 2 ;;
  esac
  ok "port $DEV_PORT: jar backend (pid $pid), not touched by builds"
else
  ok "port $DEV_PORT: free"
fi

# --- 2. backend tests (+ schema to a scratch file) --------------------------
# framework unit tests in cyrodracs, then the photracs project (Spring tests)
SCHEMA_TMP="$RUN/schema.graphqls"
surefire_counts() {  # reports folder -> "pass fail skip"
  python3 - "$1" <<'PY'
import glob, os, sys, xml.etree.ElementTree as ET
t = f = s = 0
for x in glob.glob(os.path.join(sys.argv[1], "TEST-*.xml")):
    r = ET.parse(x).getroot()
    t += int(r.get("tests", 0)); s += int(r.get("skipped", 0))
    f += int(r.get("failures", 0)) + int(r.get("errors", 0))
print(t - f - s, f, s)
PY
}
rm -rf "$BACKEND/target/surefire-reports" "$APP/target/surefire-reports"
(cd "$BACKEND" && ./mvnw -q test "-Dschema.snapshot=$SCHEMA_TMP") > "$RUN/backend-tests.log" 2>&1
rc1=$?
read -r p1 f1 s1 <<< "$(surefire_counts "$BACKEND/target/surefire-reports")"
"$APP/tools/ensure-framework.sh" > "$RUN/photracs-tests.log" 2>&1; rc0=$?
rc2=1; p2=0; f2=0; s2=0
if [ $rc0 = 0 ]; then
  (cd "$APP" && ./mvnw -q test) >> "$RUN/photracs-tests.log" 2>&1
  rc2=$?
  read -r p2 f2 s2 <<< "$(surefire_counts "$APP/target/surefire-reports")"
fi
p=$(( ${p1:-0} + ${p2:-0} )); f=$(( ${f1:-0} + ${f2:-0} )); s=$(( ${s1:-0} + ${s2:-0} ))
echo "      framework (cyrodracs): ${p1:-0} passed, ${f1:-0} failed, ${s1:-0} skipped; photracs: ${p2:-0} passed, ${f2:-0} failed, ${s2:-0} skipped"
if [ $rc0 != 0 ]; then
  bad "backend tests: framework install failed (see photracs-tests.log)"
elif { [ $rc1 != 0 ] && [ "${f1:-0}" = 0 ]; } || { [ $rc2 != 0 ] && [ "${f2:-0}" = 0 ]; }; then
  bad "backend tests: maven failed before or outside the tests (cyrodracs rc $rc1, photracs rc $rc2; see backend-tests.log, photracs-tests.log)"
elif [ "${p1:-0}" -le 0 ] || [ "${p2:-0}" -le 0 ]; then
  bad "backend tests: one project ran nothing (cyrodracs ${p1:-0}, photracs ${p2:-0} passed)"
else
  judge_counts backend "$p" "$f" "$s"
fi

# --- 3. flutter test --------------------------------------------------------
fkey="$(code_key "$FRONTEND")"
FLUTTER_RAN=0
if [ "$MODE" = full ] || [ "$(cat "$FRONT_KEY" 2>/dev/null)" != "$fkey" ]; then
  FLUTTER_RAN=1
  if [ -z "$FLUTTER" ]; then
    bad "flutter tests: flutter not found (set FLUTTER)"
  else
    (cd "$FRONTEND" && "$FLUTTER" test --reporter expanded) > "$RUN/flutter-tests.log" 2>&1
    rc=$?
    last="$(grep -oE '\+[0-9]+( ~[0-9]+)?( -[0-9]+)?: ' "$RUN/flutter-tests.log" | tail -1)"
    p="$(echo "$last" | grep -oE '\+[0-9]+' | tr -d +)"
    s="$(echo "$last" | grep -oE '~[0-9]+' | tr -d '~')"
    f="$(echo "$last" | grep -oE ' -[0-9]+' | tr -d ' -')"
    if [ $rc != 0 ] && [ -z "$f" ]; then
      bad "flutter tests: failed (rc $rc, see flutter-tests.log)"
    else
      judge_counts flutter "${p:-0}" "${f:-0}" "${s:-0}"
    fi
  fi
else
  note "flutter tests: frontend unchanged since the last green gate (key $fkey; full always runs them)"
fi

# --- 4. importer tests --------------------------------------------------------
(cd "$APP/tools/importer/tests" && python3 -m unittest -q) > "$RUN/importer-tests.log" 2>&1
rc=$?
n="$(grep -oE '^Ran [0-9]+ tests?' "$RUN/importer-tests.log" | grep -oE '[0-9]+')"
s="$(grep -oE 'skipped=[0-9]+' "$RUN/importer-tests.log" | grep -oE '[0-9]+')"
f=0
for k in failures errors; do
  v="$(grep -oE "$k=[0-9]+" "$RUN/importer-tests.log" | grep -oE '[0-9]+')"; f=$((f + ${v:-0}))
done
if [ $rc != 0 ] && [ $f = 0 ]; then
  bad "importer tests: failed to run (rc $rc, see importer-tests.log)"
else
  judge_counts importer "$(( ${n:-0} - f - ${s:-0} ))" "$f" "${s:-0}"
fi

# --- 5. pending migrations (on copies: --check creates the ledger table) ----
for db in "$DEV_DB" "$SNAP_DB"; do
  name="$(basename "$db")"
  if [ ! -f "$db" ]; then bad "migrations $name: database $db not found"; continue; fi
  copy="$RUN/check-$name"
  sqlite3 "$db" ".backup '$copy'" 2>> "$RUN/migrations.log"
  out="$("$APP/tools/apply-migrations.sh" "$copy" --check 2>&1)"; rc=$?
  echo "== $db" >> "$RUN/migrations.log"; echo "$out" >> "$RUN/migrations.log"
  rm -f "$copy"
  last="$(echo "$out" | tail -1)"
  if [ $rc = 0 ] && [ "$last" = "0 pending" ]; then
    ok "migrations $name: $(echo "$out" | grep -c '^applied') applied, 0 pending"
  else
    bad "migrations $name: '$last' (rc $rc, see migrations.log)"
  fi
done

# --- 6. ledgers identical -----------------------------------------------------
out="$(python3 - "$DEV_DB" "$SNAP_DB" <<'PY' 2>&1
import sqlite3, sys
def ledger(p):
    c = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    return set(c.execute("select version, sha256 from db_migration"))
a, b = ledger(sys.argv[1]), ledger(sys.argv[2])
for v, h in sorted(a - b): print(f"only in dev DB: {v} {h[:12]}")
for v, h in sorted(b - a): print(f"only in snapshot: {v} {h[:12]}")
print(f"{len(a)} rows")
sys.exit(1 if a != b else 0)
PY
)"; rc=$?
[ $rc = 0 ] && ok "ledger: dev DB and snapshot identical ($(echo "$out" | tail -1))" \
            || bad "ledger: dev DB and snapshot differ: $(echo "$out" | head -3 | tr '\n' ';')"

# --- 7. configuration drift ---------------------------------------------------
"$APP/tools/config-diff.sh" "$DEV_DB" "$SNAP_DB" > "$RUN/config-diff.log" 2>&1
[ $? = 0 ] && ok "config-diff: $(tail -1 "$RUN/config-diff.log")" \
           || bad "config-diff: $(tail -1 "$RUN/config-diff.log") (see config-diff.log)"

# --- 8. snapshot unchanged ----------------------------------------------------
if git -C "$UITESTS" diff --quiet -- snapshot/ && git -C "$UITESTS" diff --cached --quiet -- snapshot/; then
  ok "snapshot: unchanged in git"
else
  bad "snapshot: photracs_tests_ui/snapshot/ has uncommitted changes"
fi

# --- 9. schema snapshot up to date ------------------------------------------
if [ ! -s "$SCHEMA_TMP" ]; then
  bad "schema: SchemaSnapshotTest wrote nothing (see backend-tests.log)"
elif diff -u "$SCHEMA_DOC" "$SCHEMA_TMP" > "$RUN/schema.diff"; then
  ok "schema: equals docs/reference/_generated/schema.graphqls"
else
  bad "schema: differs from the docs snapshot (run cyrodracs_docs/build.sh schema; see schema.diff)"
fi

# --- 10. docs -----------------------------------------------------------------
(cd "$DOCS" && ./build.sh build) > "$RUN/docs-build.log" 2>&1 \
  && ok "docs build" || bad "docs build (see docs-build.log)"
if [ $STRICT = 1 ]; then
  (cd "$DOCS" && CYRODRACS_WORKSPACE="$WS" ./build.sh check --strict) > "$RUN/docs-check.log" 2>&1; rc=$?
else
  (cd "$DOCS" && CYRODRACS_WORKSPACE="$WS" ./build.sh check) > "$RUN/docs-check.log" 2>&1; rc=$?
fi
summary="$(grep -E '^(check|drift): (OK|FAILED)' "$RUN/docs-check.log" | tr '\n' ' ')"
stale="$(grep -c '^  STALE' "$RUN/docs-check.log")"
[ $rc = 0 ] && ok "docs check$([ $STRICT = 1 ] && echo ' --strict'): $summary" \
            || bad "docs check$([ $STRICT = 1 ] && echo ' --strict'): $summary (see docs-check.log)"
[ $rc = 0 ] && [ "$stale" != 0 ] && echo "      note: $stale STALE page(s); fine during the work, red in full"

# --- full: UI tests -----------------------------------------------------------
if [ "$MODE" = full ]; then
  "$UITESTS/run.sh" > "$RUN/ui-tests.log" 2>&1; rc=$?
  line="$(grep -E '^PASS [0-9]+  FAIL [0-9]+  SKIP [0-9]+' "$RUN/ui-tests.log" | tail -1)"
  read -r _ p _ f _ s _ <<< "$line"
  if [ -z "$line" ]; then
    bad "UI tests: no summary (rc $rc, see ui-tests.log)"
  elif [ $rc != 0 ] && [ "$f" = 0 ]; then
    bad "UI tests: run.sh failed (rc $rc, see ui-tests.log)"
  else
    judge_counts ui "$p" "$f" "$s"
  fi
  art="$(ls -1d "$UITESTS"/artifacts/*/ 2>/dev/null | sort | tail -1)"
  log="${art}backend.log"
  if [ -z "$art" ] || [ ! -f "$log" ] || [ ! "$log" -nt "$MARK" ]; then
    bad "UI backend.log: none from this run"
  elif grep -q 'lags behind' "$log"; then
    bad "UI backend.log: 'lags behind' ($log)"
  elif grep -q 'Database migrations: up to date (' "$log"; then
    ok "UI backend.log: $(grep -o 'Database migrations: up to date ([^)]*)' "$log" | head -1)"
  else
    bad "UI backend.log: no 'Database migrations: up to date (' line ($log)"
  fi
fi

# --- summary ------------------------------------------------------------------
echo
echo "gate $MODE summary  ($(date '+%Y-%m-%d %H:%M'))"
for r in "${REPOS[@]}"; do
  printf '  %-20s %s%s\n' "$r" "$(git -C "$WS/$r" rev-parse --short HEAD)" \
    "$([ -n "$(git -C "$WS/$r" status --porcelain)" ] && echo ' +changes')"
done
printf '  %s\n' "${RESULTS[@]}"
if [ $FAILED = 0 ]; then
  [ $FLUTTER_RAN = 1 ] && echo "$fkey" > "$FRONT_KEY"
  echo "gate $MODE: GREEN"
  exit 0
fi
echo "gate $MODE: RED (logs: $RUN)"
exit 1
