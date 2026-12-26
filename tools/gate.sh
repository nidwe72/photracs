#!/usr/bin/env bash
# side: app
# The full gate: one command for every check of a phase, over the framework
# and the application (separation phase S0b, decision R5-Q5; since the repo
# split phase E3 in the photracs repo; guide: cyrodracs_docs dev/testing.md,
# "The gate"). Since playground D5 (model v5 4.6, QG = A) it first runs the
# framework gate cyrodracs/tools/gate.sh in the same mode, which does
# everything the framework repos hold (framework unit tests, schema, library
# flutter tests, the demo's tests and release check, the cyrodracs_docs
# build and check); this gate then runs only photracs' part.
# No check may pass silently: a missing folder or repo, a skipped suite or a
# pending migration is red.
#
#   tools/gate.sh fast [--strict] [--no-skip] [--plan] [--serial] [--fail-fast]
#                                   during the work (about 2-3 min, less when
#                                   suites are skipped as unchanged)
#   tools/gate.sh full [--strict] […]  at the end of a phase: fast + flutter test
#                                   + UI tests (about 16 min); docs check
#                                   always strict; an explicit --strict also
#                                   fails a library ahead of its release tag
#   tools/gate.sh start <phase>     append a start record (HEADs, DB hashes,
#                                   newest backup, last test counts of both
#                                   gates) to parley
#                                   .../application-framework-separation/start-records.md
#
# fast:
#   1. port 8090: refuse when a backend runs there from target/classes or
#      Maven (spring-boot:run would be rebuilt under it); a jar is fine
#   2. the framework gate: cyrodracs/tools/gate.sh fast|full (the mode of
#      this run; --strict only when given here: its full is docs-strict by
#      itself but leaves "ahead of the tag" a note). Its PASS/FAIL/SKIP lines
#      become this gate's, prefixed "framework gate:"; its logs and counts
#      stay in cyrodracs/.cache/ (suites framework, flutter, demo)
#  2b. backend tests of photracs: photracs/tools/ensure-framework.sh
#      (install the framework jar when stale) and the Spring tests in
#      photracs (./mvnw test; decision FT; suite backend)
#   3. flutter test in photracs_frontend (app, after tools/prepare-build.sh;
#      suite webapp; the library's own tests run in step 2), when the
#      library, the app, the override or the release tag changed since the
#      last green gate; after the app's tests its lock is the committed one
#      again (prepare-build.sh --restore)
#  3r. the release check of photracs: cyrodracs/tools/app-release-check.sh
#      (shared with the framework gate, playground D2c): frontend version
#      rule (ED, DP = A: override not tracked, lock committed and resolved
#      against the library tag vX.Y.Z, the app built offline on the tag,
#      library ahead of the tag) and backend version rule (VM, VN: switch not
#      tracked, pom.xml names the release coordinates of the tag's shape,
#      single jar com.github.nidwe72 up to v0.1.0 or reactor
#      com.github.nidwe72.cyrodracs from v0.2.0, the same version as the
#      library tag; the tag with its versions; framework ahead of the tag in
#      every module's src/main and pom.xml; photracs built without the
#      switch, offline); the UI tests (photracs_tests_ui, from 0.3.0 on the
#      framework's testkit): switch not tracked, the same release as
#      photracs, compiled without the switch, offline. Ahead of a tag: a note, red with an explicit
#      --strict. Its builds when their key changed (always with --strict or
#      --no-skip)
#  3p. pushed state (network): once photracs_frontend is pushed, its tag is
#      on the library's remote; once photracs is pushed naming a release,
#      that tag is on the framework's remote and JitPack serves it (a note)
#   4. importer tests (photracs/tools/importer/tests)
#   5. photracs/tools/apply-migrations.sh --check on the dev DB and the
#      snapshot: "0 pending"
#   6. migration ledger (version, sha256) identical in both DBs
#   7. photracs/tools/config-diff.sh: no configuration drift
#   8. snapshot unchanged in git (photracs_tests_ui/snapshot/)
#   9. docs: photracs_docs build.sh build and check (on the tools of
#      cyrodracs_docs; its guide pages by the drift check per site, F4);
#      cyrodracs_docs itself and the schema snapshot are checked in step 2
# full adds: the framework gate's full (the demo's browser tests),
# photracs_tests_ui/run.sh (both under the skip rule), the backend.log of that run says
# "Database migrations: up to date (", and check --strict. The UI tests run
# as two shards at the same time (impl-speed GS4): run.sh --no-build
# --shard 1/2 (8181/8282) and --shard 2/2 (8183/8283); counts summed into
# the suite ui, every test class in exactly one shard ("UI shards: …"),
# every shard's backend.log checked; GATE_UI_SHARDS=1 runs one run.sh.
#
# Stages (impl-speed GS6, plan 4.2): stage 0 = gate lock, keys of every
# repo, port check (step 1); stage A (serial) = the framework gate's
# --stage prepare (framework verify + schema, the demo's framework install
# and UI build), photracs/tools/ensure-framework.sh, and in full run.sh
# --build-only per shard port pair (jar, web builds, test-compile); a red
# build stops the gate. Stage B = parallel lanes, the longest first: ui
# (both shards), framework-gate (the framework gate's --stage run: its
# own lanes demo-ui, demo -> demo-release, flutter, docs side by side),
# backend, webapp -> release (one after the other: both use
# photracs_frontend's lock), importer, appdocs, pushed, migrations, ledger,
# config-diff, snapshot; framework-gate starts only after ui (G6 = A: the
# demo's browser tests never run beside the UI shards). GATE_JOBS=<n> caps
# the lanes of this gate (and, separately, the framework gate's; default
# in full: 2 here (ui and one short lane), 2 there (demo-ui and one other
# lane); fast: no cap);
# --serial runs everything one after another. Stage C = the summary: every line in the order of the steps
# below, the timing table (lane, seconds, state, start), the framework
# gate's lanes as fw:<lane>. About 16 min when everything runs (GS7: 958-965 s; the old serial gate 1744 s).
# Test counts: FAIL 0 and PASS > 0 per suite; SKIP must equal the newest
# start record (never fixed numbers; the framework gate judges its own).
#
# Skip rule (impl-speed GS2, cyrodracs/tools/gate-lib.sh): the suites
# backend, webapp, release, importer and ui each have a key over their input
# repos (plan table: e.g. ui = photracs_tests_ui, cyrodracs,
# cyrodracs_frontend, photracs, photracs_frontend), the tools and the
# private switches / override / tags; a suite green in a run writes it to
# photracs/.cache/gate.suites (also when the gate is red); an equal key
# skips it: "SKIP  <suite>: skipped: unchanged since <hash> (…)". A full
# record counts for fast, not the other way. --strict and --no-skip never
# skip; --plan prints RUN/SKIP per suite with the reason (this gate's and
# the framework gate's) and runs nothing. The checks of steps 1, 3p and 5-9
# always run.
# --serial: lanes one after another; --fail-fast: the
# first FAIL stops the gate (the rest is listed as not run); --no-skip,
# --plan, --serial and --fail-fast are passed on to the framework gate.
# Every step runs as a lane of the framework's job runner
# cyrodracs/tools/gate-lib.sh (impl-speed GS1): result lines in
# <run>/results/, times in <run>/timings.tsv (a timing table under the
# summary, with the framework gate's lanes as fw:<lane>), a failed lane's
# last 15 log lines under it. One gate at a time: the gate lock
# cyrodracs/.cache/gate.lock (a second gate refuses with exit 2; this gate
# holds it for the framework gate it runs).
# Exit 0 = all green, 1 = a check failed, 2 = usage / refused to run.
# Logs: photracs/.cache/gate/<run>/ (the framework gate's output in
# framework-gate.log), counts: photracs/.cache/gate.counts (the framework
# gate's: cyrodracs/.cache/gate.counts). Environment: CYRODRACS_WORKSPACE,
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
FRONTEND="$WS/cyrodracs_frontend"   # the frontend library
APPFRONT="$WS/photracs_frontend"   # the web app on it
DOCS="$WS/cyrodracs_docs"
APPDOCS="$WS/photracs_docs"   # the app's docs site on the tools of $DOCS
UITESTS="$WS/photracs_tests_ui"
DEV_DB="${GATE_DEV_DB:-$WS/cyrodracs_db/appConfig.db}"
SNAP_DB="${GATE_SNAPSHOT_DB:-$UITESTS/snapshot/photracs.db}"
START_RECORDS="${GATE_START_RECORDS:-$WS/../parley/projects/cyrodracs/application-framework-separation/start-records.md}"
FLUTTER="${FLUTTER:-$WS/../flutter/bin/flutter}"
[ -x "$FLUTTER" ] || FLUTTER="$(command -v flutter || true)"
CACHE="$APP/.cache"
COUNTS="$CACHE/gate.counts"
DEV_PORT="${GATE_DEV_PORT:-8090}"
# Required repos, explicit (plan-ef.md section 8): grows with the split,
# photracs_frontend since E5a, photracs_docs since F1.
REPOS=(cyrodracs cyrodracs_frontend cyrodracs_docs photracs_tests_ui photracs photracs_frontend photracs_docs)

usage() { sed -n '3,17p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }

MODE="${1:-}"; shift || true
STRICT=0; STRICT_GIVEN=0; NO_SKIP=0; PLAN=0; PHASE=""; PASS_ON=()
case "$MODE" in
  fast|full)
    for a in "$@"; do
      case "$a" in
        --strict) STRICT=1; STRICT_GIVEN=1 ;;
        --no-skip) NO_SKIP=1; PASS_ON+=(--no-skip) ;;
        --plan) PLAN=1; PASS_ON+=(--plan) ;;
        --serial) export GL_SERIAL=1; PASS_ON+=(--serial) ;;
        --fail-fast) export GL_FAIL_FAST=1; PASS_ON+=(--fail-fast) ;;
        *) echo "gate: unknown option $a" >&2; usage; exit 2 ;;
      esac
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


# counts file: one line "<suite> <pass> <fail> <skip> <date>" per suite
count_get() { awk -v s="$1" '$1 == s { print $2 "/" $3 "/" $4 }' "$COUNTS" 2>/dev/null; }
count_set() {  # suite pass fail skip (lanes run in parallel: under a lock)
  (
    flock 8
    _c_tmp="$(mktemp "$COUNTS.XXXXXX")"
    { grep -v "^$1 " "$COUNTS" 2>/dev/null; echo "$1 $2 $3 $4 $(date '+%Y-%m-%d %H:%M')"; } > "$_c_tmp"
    mv "$_c_tmp" "$COUNTS"
  ) 8> "$COUNTS.lock"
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
    # this gate's suites (since playground D5 backend = the photracs Spring
    # tests only; the framework's unit tests and the library's flutter tests
    # are the framework gate's, next line)
    line=""
    for s in backend webapp importer ui; do
      c="$(count_get $s)"; [ -n "$c" ] && line="$line $s $c,"
    done
    if [ -n "$line" ]; then
      echo "- counts (pass/fail/skip, last gate run $(awk '{print $5" "$6}' "$COUNTS" | sort | tail -1)):${line%,}"
    else
      echo "- counts: none yet (no gate run)"
    fi
    FW_COUNTS="$BACKEND/.cache/gate.counts"
    line=""
    for s in framework flutter demo; do
      c="$(awk -v s="$s" '$1 == s { print $2 "/" $3 "/" $4 }' "$FW_COUNTS" 2>/dev/null)"
      [ -n "$c" ] && line="$line $s $c,"
    done
    if [ -n "$line" ]; then
      echo "- framework gate counts (cyrodracs/tools/gate.sh, last green run $(awk '{print $5" "$6}' "$FW_COUNTS" | sort | tail -1)):${line%,}"
    else
      echo "- framework gate counts: none yet (no green framework gate run)"
    fi
  } >> "$START_RECORDS"
  echo "gate: start record for $PHASE appended to $START_RECORDS"
  tail -n 12 "$START_RECORDS"
  exit 0
fi

# ============================================================================
# shellcheck source=../../cyrodracs/tools/gate-lib.sh
. "$BACKEND/tools/gate-lib.sh"
SUITES="$CACHE/gate.suites"   # records of the green suites (skip rule)
[ $NO_SKIP = 1 ] && GL_NO_SKIP="--no-skip"
[ $STRICT_GIVEN = 1 ] && GL_NO_SKIP="--strict"
gl_keys_snapshot "$WS" "$FLUTTER"   # stage 0: every key before any lane runs
if [ $PLAN = 1 ]; then
  echo "gate $MODE --plan (runs nothing; always run: port check, pushed state, migrations, ledger, config-diff, snapshot, photracs_docs)"
  for su in backend webapp release importer; do gl_plan_line "$SUITES" $su "$MODE"; done
  if [ "$MODE" = full ]; then gl_plan_line "$SUITES" ui "$MODE"
  else printf 'PLAN  %-4s  %-13s %s\n' "-" ui "full only"; fi
  fw_args=("$MODE" "${PASS_ON[@]}"); [ $STRICT_GIVEN = 1 ] && fw_args+=(--strict)
  CYRODRACS_WORKSPACE="$WS" FLUTTER="$FLUTTER" "$BACKEND/tools/gate.sh" "${fw_args[@]}" | sed 's/^/framework gate: /'
  exit "${PIPESTATUS[0]}"
fi
gl_lock "$BACKEND/.cache/gate.lock" "gate $MODE ($0)"
RUN="$CACHE/gate/$(date +%Y-%m-%dT%H-%M-%S)"
mkdir -p "$RUN"
MARK="$RUN/.started"; touch "$MARK"
gl_init "$RUN"
# the UI runners' ports (photracs shards 1-3, the demo): after Ctrl-C the
# runner looks for listeners left on them
GL_PORTS="8181 8183 8185 8191 8282 8283 8285 8292"
gl_parley_start "$MODE$([ $STRICT_GIVEN = 1 ] && echo ' --strict')"   # PARLEY_CHECKPOINT set: report to parley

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
  gl_counts "$name" "$p" "$f" "$s"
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

# --- 2. the framework gate ----------------------------------------------------
# cyrodracs/tools/gate.sh in this run's mode (playground D5, model v5 4.6):
# framework unit tests of the reactor, schema snapshot, the library's flutter
# tests, the demo's tests and release check, cyrodracs_docs build and check.
# --strict only when given here (its full alone keeps "ahead of the tag" a
# note). Exit 2 (refused, e.g. a demo repo missing) is red here.
fw_args=("$MODE" "${PASS_ON[@]}"); [ $STRICT_GIVEN = 1 ] && fw_args+=(--strict)
fw_lane() {  # stage log runfile: the framework gate's stage, its lines become ours
  local _f_stage="$1" _f_log="$2" _f_runfile="$3" _f_rc _f_l _f_logs
  CYRODRACS_WORKSPACE="$WS" FLUTTER="$FLUTTER" "$BACKEND/tools/gate.sh" "${fw_args[@]}" --stage "$_f_stage" \
    > "$_f_log" 2>&1; _f_rc=$?
  # its lines from its summary (the order of its steps; the live lines come
  # in the order its parallel lanes ended), else the live lines
  if grep -qE '^small framework gate .* summary  \(' "$_f_log"; then
    sed -n '/^small framework gate .* summary  (/,$ { s/^  \(\(PASS\|FAIL\|SKIP\)  \)/\1/p }' "$_f_log"
  else
    grep -E '^(PASS|FAIL|SKIP)  ' "$_f_log"
  fi > "$_f_log.lines"
  while IFS= read -r _f_l; do
    case "$_f_l" in
      "PASS  "*) ok "framework gate: ${_f_l#PASS  }" ;;
      "FAIL  "*) bad "framework gate: ${_f_l#FAIL  }" ;;
      "SKIP  "*) note "framework gate: ${_f_l#SKIP  }" ;;
    esac
  done < "$_f_log.lines"
  if [ $_f_rc != 0 ] && ! grep -q '^FAIL  ' "$_f_log"; then
    bad "framework gate: cyrodracs/tools/gate.sh $MODE --stage $_f_stage failed or refused (rc $_f_rc, see $(basename "$_f_log"))"
  fi
  _f_logs="$(grep -oE 'logs [^ ]+' "$_f_log" | head -1 | cut -d' ' -f2)"
  [ -n "$_f_logs" ] && echo "      framework gate logs ($_f_stage): $_f_logs"
  [ -n "$_f_logs" ] && echo "$_f_logs" > "$_f_runfile"
  return 0
}
step_framework_prepare() { fw_lane prepare "$RUN/framework-gate-prepare.log" "$RUN/framework-gate-prepare.run"; }
step_framework_gate() { fw_lane run "$RUN/framework-gate.log" "$RUN/framework-gate.run"; }

# --- stage A (serial, GS6): builds that share folders ------------------------------
# the framework gate's prepare stage (verify + schema, the demo's install and
# UI build), photracs' framework install (its own key: a second mvn install
# when stale) and the UI builds of photracs (run.sh --build-only per shard
# port pair: backend jar from photracs/target, the web builds from
# photracs_frontend, whose lock they rewrite and restore, mvn test-compile).
# After stage A nothing writes cyrodracs/*/target, ~/.m2's framework,
# photracs/target, cyrodracs_demo/target or a web app's lock except the lane
# that owns it (webapp -> release for photracs_frontend). A red build stops
# the gate: stage B is listed as not run.
UI_SHARDS="${GATE_UI_SHARDS:-2}"
UI_BPORTS=(8181 8183 8185); UI_WPORTS=(8282 8283 8285)
UI_ID="$(date +%Y-%m-%dT%H-%M-%S)"   # one --run-id for the builds and the shards
step_photracs_install() {
  "$APP/tools/ensure-framework.sh" > "$RUN/photracs-install.log" 2>&1 \
    || bad "backend: tools/ensure-framework.sh failed in stage A (see photracs-install.log)"
}
step_ui_build() {  # run.sh --build-only once per port pair (serial)
  local _u_k _u_i _u_args
  if ! [[ "$UI_SHARDS" =~ ^[1-3]$ ]]; then bad "UI tests: GATE_UI_SHARDS=$UI_SHARDS (1, 2 or 3)"; return; fi
  for ((_u_k = 1; _u_k <= UI_SHARDS; _u_k++)); do
    _u_i=$((_u_k - 1)); _u_args=(--build-only --run-id "$UI_ID")
    [ $_u_k = 1 ] || _u_args+=(--ports "${UI_BPORTS[$_u_i]}" "${UI_WPORTS[$_u_i]}")
    if ! "$UITESTS/run.sh" "${_u_args[@]}" >> "$RUN/ui-build.log" 2>&1; then
      bad "UI tests: run.sh ${_u_args[*]} failed (see ui-build.log)"; return
    fi
  done
}
GL_PARALLEL=0
job framework-prepare "$RUN/framework-gate-prepare.log" step_framework_prepare
gl_decide "$SUITES" backend "$MODE"; backend_do="$GL_DO"; ui_do=SKIP
if [ "$MODE" = full ]; then gl_decide "$SUITES" ui "$MODE"; ui_do="$GL_DO"; fi
[ "$backend_do" = RUN ] || [ "$ui_do" = RUN ] && job photracs-install "$RUN/photracs-install.log" step_photracs_install
[ "$ui_do" = RUN ] && job ui-build "$RUN/ui-build.log" step_ui_build
wait_jobs
if grep -q '^prepare: red' "$RUN/framework-gate-prepare.log" 2>/dev/null \
   || cat "$RUN/results/photracs-install.txt" "$RUN/results/ui-build.txt" 2>/dev/null | grep -q '^FAIL  '; then
  echo "stage A: red, stage B does not start"
  GL_STOP=1; GL_STOP_WHY="stage A is red"
fi

# --- stage B (parallel lanes, GS6) ----------------------------------------------
# the framework gate's run stage as one lane (its own lanes side by side),
# the UI shards (lane ui), backend, webapp -> release, importer and the cheap
# checks; ui first (gl_first at the end), framework-gate only after ui
# (gl_after). --serial: one after another.
[ "${GL_SERIAL:-0}" = 1 ] || GL_PARALLEL=1
# full: at most 2 lanes at once unless GATE_JOBS says otherwise: ui (the
# shards) and one short lane at a time; framework-gate (with the demo's
# browser tests) only after ui (G6 = A, gl_after below): a third browser
# suite beside the two shards made heavy UI steps miss their 15 s timeout
# (GCP3: three red runs, even at load 10.5). About 16 min.
[ "$MODE" = full ] && GATE_JOBS="${GATE_JOBS:-2}"
job framework-gate "$RUN/framework-gate.log" step_framework_gate

# --- 2b. backend tests of photracs (Spring tests) ---------------------------
surefire_counts() {  # reports folder(s) as glob patterns -> "pass fail skip"
  python3 - "$@" <<'PY'
import glob, os, sys, xml.etree.ElementTree as ET
t = f = s = 0
for x in [x for d in sys.argv[1:] for x in glob.glob(os.path.join(d, "TEST-*.xml"))]:
    r = ET.parse(x).getroot()
    t += int(r.get("tests", 0)); s += int(r.get("skipped", 0))
    f += int(r.get("failures", 0)) + int(r.get("errors", 0))
print(t - f - s, f, s)
PY
}
# The framework's unit tests ran in step 2 (framework gate); the suite
# backend is photracs alone since playground D5.
step_backend() {
rm -rf "$APP/target/surefire-reports"
"$APP/tools/ensure-framework.sh" > "$RUN/photracs-tests.log" 2>&1; rc0=$?
rc2=1; p2=0; f2=0; s2=0
if [ $rc0 = 0 ]; then
  (cd "$APP" && ./mvnw -q test) >> "$RUN/photracs-tests.log" 2>&1
  rc2=$?
  read -r p2 f2 s2 <<< "$(surefire_counts "$APP/target/surefire-reports")"
fi
if [ $rc0 != 0 ]; then
  bad "backend tests: framework install failed (see photracs-tests.log)"
elif [ $rc2 != 0 ] && [ "${f2:-0}" = 0 ]; then
  bad "backend tests: maven failed before or outside the tests (rc $rc2; see photracs-tests.log)"
else
  judge_counts backend "${p2:-0}" "${f2:-0}" "${s2:-0}"
fi
}
gl_suite "$SUITES" backend "$MODE" "backend tests" backend "$RUN/photracs-tests.log" step_backend

# --- 3. flutter tests of the web app -------------------------------------------
# Skip rule (GS2; before: its own key file gate.frontend.key): the suite
# webapp runs when the library, the app, the override or the tags changed
# since its last green run (it builds on the library's working copy). The
# release check is step 3r.
# pubspec helper: "ref <pubspec>", "url <pubspec>" (of the cyrodracs_frontend
# git dependency)
pub_py() {
  python3 - "$@" <<'PY'
import sys, yaml
cmd, path = sys.argv[1], sys.argv[2]
d = (yaml.safe_load(open(path)).get("dependencies") or {}).get("cyrodracs_frontend")
if not isinstance(d, dict) or not isinstance(d.get("git"), dict):
    sys.exit("no git dependency cyrodracs_frontend")
print(d["git"].get(cmd, ""))
PY
}
flutter_suite() {  # suite folder log -> judge the counts of "flutter test" in folder
  local suite="$1" dir="$2" log="$3" rc last p s f
  (cd "$dir" && "$FLUTTER" test --reporter expanded) >> "$log" 2>&1
  rc=$?
  last="$(grep -oE '\+[0-9]+( ~[0-9]+)?( -[0-9]+)?: ' "$log" | tail -1)"
  p="$(echo "$last" | grep -oE '\+[0-9]+' | tr -d +)"
  s="$(echo "$last" | grep -oE '~[0-9]+' | tr -d '~')"
  f="$(echo "$last" | grep -oE ' -[0-9]+' | tr -d ' -')"
  if [ $rc != 0 ] && [ -z "$f" ]; then
    bad "$suite tests: failed (rc $rc, see $(basename "$log"))"
  else
    judge_counts "$suite" "${p:-0}" "${f:-0}" "${s:-0}"
  fi
}
step_webapp() {
  if [ -z "$FLUTTER" ]; then
    bad "webapp tests: flutter not found (set FLUTTER)"
  else
    # the app on the library's working copy through the override (suite
    # webapp; prepare-build.sh as for dev-app.sh and run.sh: override if
    # missing, lock from library HEAD). The library's own tests (suite
    # flutter) are the framework gate's (step 2).
    if FLUTTER="$FLUTTER" "$APPFRONT/tools/prepare-build.sh" > "$RUN/webapp-tests.log" 2>&1; then
      flutter_suite webapp "$APPFRONT" "$RUN/webapp-tests.log"
    else
      bad "webapp tests: prepare-build.sh failed (see webapp-tests.log)"
    fi
    # the override build rewrote the app's lock: put back the committed one (DP1)
    "$APPFRONT/tools/prepare-build.sh" --restore >> "$RUN/webapp-tests.log" 2>&1 \
      || bad "webapp: prepare-build.sh --restore failed (see webapp-tests.log)"
  fi
}
gl_suite "$SUITES" webapp "$MODE" "webapp tests" webapp "$RUN/webapp-tests.log" step_webapp

# --- 3r. the release check of photracs (the framework's shared check) -------
# cyrodracs/tools/app-release-check.sh (playground D2c; model v5 4.6, review5
# S1/S2): frontend F1-F5 (override not tracked, lock committed and resolved
# against the library tag, the app's build on the tag offline, library ahead
# of the tag) and backend B1-B5 (switch not tracked, pom.xml names the
# release coordinates of the tag's shape, single jar or reactor; the same
# version on both sides (VN); the tag with its versions; framework ahead of
# the tag in every module's src/main and pom.xml; the build without the
# switch, offline) and U1-U3 for photracs_tests_ui (its switch, the same
# release, compiled on the released testkit). Its PASS/FAIL/SKIP lines become this gate's. "Ahead of
# the tag" is red only with an explicit --strict. A build only when its key
# (in photracs/.cache) changed; always with --strict or --no-skip (GS2).
step_release() {
release_args=(--logs "$RUN/release" --keys "$CACHE")
[ -z "$GL_NO_SKIP" ] && release_args+=(--fast)
[ $STRICT_GIVEN = 1 ] && release_args+=(--strict)
FLUTTER="$FLUTTER" "$BACKEND/tools/app-release-check.sh" "$APP" "$APPFRONT" "$UITESTS" "${release_args[@]}" \
  > "$RUN/app-release-check.log" 2>&1; rc=$?
while IFS= read -r l; do
  case "$l" in
    "PASS  "*) ok "${l#PASS  }" ;;
    "FAIL  "*) bad "${l#FAIL  }" ;;
    "SKIP  "*) note "${l#SKIP  }" ;;
  esac
done < "$RUN/app-release-check.log"
if [ $rc != 0 ] && ! grep -q '^FAIL  ' "$RUN/app-release-check.log"; then
  bad "release check: cyrodracs/tools/app-release-check.sh failed (rc $rc, see app-release-check.log)"
fi
}
gl_suite "$SUITES" release "$MODE" "release check" release "$RUN/app-release-check.log" step_release

# --- 3p. pushed state (needs the network; not in the shared check) ---------
# 3p.1 once photracs_frontend is pushed: the ref of origin/main exists as a tag
#    on the library's remote (needs the network). A clone of a local folder
#    (origin = a path, as in a fresh-clone trial) is not a push.
step_pushed() {
origin="$(git -C "$APPFRONT" remote get-url origin 2>/dev/null)"
if [[ "$origin" =~ ^[a-z+]+:// || "$origin" =~ ^[^/]+@[^/:]+: ]] && [[ "$origin" != file://* ]] \
   && git -C "$APPFRONT" rev-parse -q --verify refs/remotes/origin/main > /dev/null; then
  git -C "$APPFRONT" show origin/main:pubspec.yaml > "$RUN/origin-pubspec.yaml"
  pref="$(pub_py ref "$RUN/origin-pubspec.yaml" 2>/dev/null)"
  purl="$(pub_py url "$RUN/origin-pubspec.yaml" 2>/dev/null)"
  if out="$(git ls-remote --tags "$purl" "refs/tags/$pref" 2>&1)" && [ -n "$out" ]; then
    ok "frontend: tag $pref of the pushed app exists on $purl"
  else
    bad "frontend: tag $pref of the pushed app not found on $purl (${out:-no such tag}); push it: git push origin $pref"
  fi
else
  note "frontend: photracs_frontend not pushed yet (no remote origin/main${origin:+, origin $origin}); tag on GitHub not checked"
fi

# 3p.2 the pushed photracs names a release whose tag is on the framework's
#    remote, and JitPack serves it (JitPack only a note). The group says the
#    shape: com.github.nidwe72 (single jar, up to v0.1.0) or
#    com.github.nidwe72.cyrodracs (reactor, from v0.2.0)
pom_cyro() {  # pom -> "groupId version" of the cyrodracs properties
  python3 - "$1" <<'PY2'
import sys, xml.etree.ElementTree as ET
ns = {"m": "http://maven.apache.org/POM/4.0.0"}
pr = ET.parse(sys.argv[1]).getroot().find("m:properties", ns)
g = pr.find("m:cyrodracs.groupId", ns) if pr is not None else None
v = pr.find("m:cyrodracs.version", ns) if pr is not None else None
print(g.text.strip() if g is not None else "-", v.text.strip() if v is not None else "-")
PY2
}
if git -C "$APP" rev-parse -q --verify refs/remotes/origin/main > /dev/null \
   && git -C "$APP" show origin/main:pom.xml > "$RUN/origin-pom.xml" 2>/dev/null; then
  read -r og oref <<< "$(pom_cyro "$RUN/origin-pom.xml" 2>/dev/null)"
  if [ "$og" != com.github.nidwe72 ] && [ "$og" != com.github.nidwe72.cyrodracs ]; then
    note "backend: the pushed photracs (origin/main) names no framework release yet ($og:$oref); tag on GitHub not checked"
  elif out="$(git -C "$BACKEND" ls-remote --tags origin "refs/tags/$oref" 2>&1)" && [ -n "$out" ]; then
    ok "backend: tag $oref of the pushed photracs exists on the framework's remote"
    code="$(curl -s -o /dev/null -w '%{http_code}' -m 60 \
            "https://jitpack.io/${og//.//}/cyrodracs/$oref/cyrodracs-$oref.pom" 2>/dev/null)"
    [ "$code" = 200 ] && ok "backend: JitPack serves $og:cyrodracs:$oref" \
                      || note "backend: JitPack does not serve $og:cyrodracs:$oref yet (HTTP ${code:-none}; first build after the tag push takes minutes)"
  else
    bad "backend: tag $oref of the pushed photracs not found on the framework's remote (${out:-no such tag}); push it: git -C cyrodracs push origin $oref"
  fi
else
  note "backend: photracs not pushed (no origin/main); framework tag on GitHub not checked"
fi
}

job pushed - step_pushed

# --- 4. importer tests --------------------------------------------------------
step_importer() {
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
}
gl_suite "$SUITES" importer "$MODE" "importer tests" importer "$RUN/importer-tests.log" step_importer

# The release gap (coordination G4 A, T0 WG4): versions of the framework V
# scripts in the working copy that the framework tag photracs/pom.xml names
# does not hold yet. They reach the dev DB and the snapshot in the release
# phase, so a pending script of the gap is a note, not red. Empty without
# the tag or git (the checks stay strict).
release_gap() {
  local _g_tag _g_rel _g_f _g_b
  _g_tag="$(sed -n 's:.*<cyrodracs\.version>[[:space:]]*\([^<[:space:]]*\).*:\1:p' "$APP/pom.xml" 2>/dev/null | head -1)"
  { [ -n "$_g_tag" ] && [ "$_g_tag" != - ]; } || return 0
  _g_rel="$(git -C "$WS/cyrodracs" ls-tree --name-only "$_g_tag:framework/src/main/resources/db/migrations" 2>/dev/null)" || return 0
  for _g_f in "$WS"/cyrodracs/framework/src/main/resources/db/migrations/V*; do
    _g_b="$(basename "$_g_f")"
    echo "$_g_rel" | grep -qxF "$_g_b" || printf '%s\n' "${_g_b%%__*}"
  done
}
# only_gap <text>: prints the script versions named in <text> if there is at
# least one and every one is in the release gap; prints nothing otherwise.
only_gap() {
  local _o_named _o_gap _o_v
  _o_named="$(echo "$1" | grep -oE '\b[VA][0-9]{4}__' | tr -d _ | sort -u)"
  [ -n "$_o_named" ] || return 0
  _o_gap="$(release_gap)"
  for _o_v in $_o_named; do echo "$_o_gap" | grep -qxF "$_o_v" || return 0; done
  echo $_o_named
}

# --- 5. pending migrations (on copies: --check creates the ledger table) ----
step_migrations() {
for db in "$DEV_DB" "$SNAP_DB"; do
  name="$(basename "$db")"
  if [ ! -f "$db" ]; then bad "migrations $name: database $db not found"; continue; fi
  copy="$RUN/check-$name"
  sqlite3 "$db" ".backup '$copy'" 2>> "$RUN/migrations.log"
  out="$("$APP/tools/apply-migrations.sh" "$copy" --check 2>&1)"; rc=$?
  echo "== $db" >> "$RUN/migrations.log"; echo "$out" >> "$RUN/migrations.log"
  rm -f "$copy"
  last="$(echo "$out" | tail -1)"
  gap=""
  [ $rc = 0 ] && gap="$(only_gap "$(echo "$out" | grep '^pending')")"
  if [ $rc = 0 ] && [ "$last" = "0 pending" ]; then
    ok "migrations $name: $(echo "$out" | grep -c '^applied') applied, 0 pending"
  elif [ -n "$gap" ]; then
    note "migrations $name: '$last': $gap newer than the framework release photracs names, applied by that release (G4 A)"
  else
    bad "migrations $name: '$last' (rc $rc, see migrations.log)"
  fi
done
}
job migrations "$RUN/migrations.log" step_migrations

# --- 6. ledgers identical -----------------------------------------------------
step_ledger() {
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
}
job ledger - step_ledger

# --- 7. configuration drift ---------------------------------------------------
step_config_diff() {
"$APP/tools/config-diff.sh" "$DEV_DB" "$SNAP_DB" > "$RUN/config-diff.log" 2>&1
[ $? = 0 ] && ok "config-diff: $(tail -1 "$RUN/config-diff.log")" \
           || bad "config-diff: $(tail -1 "$RUN/config-diff.log") (see config-diff.log)"
}
job config-diff "$RUN/config-diff.log" step_config_diff

# --- 8. snapshot unchanged ----------------------------------------------------
step_snapshot() {
if git -C "$UITESTS" diff --quiet -- snapshot/ && git -C "$UITESTS" diff --cached --quiet -- snapshot/; then
  ok "snapshot: unchanged in git"
else
  bad "snapshot: photracs_tests_ui/snapshot/ has uncommitted changes"
fi
}
job snapshot - step_snapshot

# --- 9. docs of photracs -------------------------------------------------------
# cyrodracs_docs (build, check, the schema snapshot) is the framework gate's
# (step 2); photracs_docs is built and checked here with its tools.
step_appdocs() {
(cd "$APPDOCS" && CYRODRACS_WORKSPACE="$WS" ./build.sh build) > "$RUN/appdocs-build.log" 2>&1 \
  && ok "docs build (photracs_docs)" || bad "docs build (photracs_docs; see appdocs-build.log)"
# the app site's guide pages (drift per site, F4; its check repeats check_refs)
(cd "$APPDOCS" && CYRODRACS_WORKSPACE="$WS" ./build.sh check $([ $STRICT = 1 ] && echo --strict)) \
  > "$RUN/appdocs-check.log" 2>&1; rc=$?
summary="$(grep -E '^drift: (OK|FAILED)' "$RUN/appdocs-check.log" | tr '\n' ' ')"
stale="$(grep -c '^  STALE' "$RUN/appdocs-check.log")"
[ $rc = 0 ] && ok "docs check photracs_docs$([ $STRICT = 1 ] && echo ' --strict'): $summary" \
            || bad "docs check photracs_docs$([ $STRICT = 1 ] && echo ' --strict'): $summary (see appdocs-check.log)"
[ $rc = 0 ] && [ "$stale" != 0 ] && echo "      note: $stale STALE page(s) in photracs_docs; fine during the work, red in full"
}
job appdocs "$RUN/appdocs-check.log" step_appdocs

# --- full: UI tests -----------------------------------------------------------
# GATE_UI_SHARDS=1: one run.sh --no-build (built in stage A); 2 (default):
# the shards of shards.txt at the same time, each with run.sh --no-build
# --shard k/n on its own ports, DB copy, reports and artifacts folder
# (impl-speed GS4, testing.md T11; the builds per port pair are stage A's
# lane ui-build, GS6). Their counts are summed into the suite ui (one
# judge_counts), and every test class must have run in exactly one shard.
# The lane ui runs beside the other lanes of stage B; its shards run in
# parallel inside it. CPU load and free memory: ui-load.log.
ui_backend_log() {  # run.sh log -> "OK <text>" | "BAD <text>" for its backend.log
  local _u_art _u_log _u_lag _u_gap
  _u_art="$(sed -n 's/^artifacts: \(.*\)  reports: .*/\1/p' "$1" | tail -1)"
  [ -n "$_u_art" ] || _u_art="$(ls -1d "$UITESTS"/artifacts/*/ 2>/dev/null | sort | tail -1)"
  _u_log="${_u_art%/}/backend.log"
  if [ -z "$_u_art" ] || [ ! -f "$_u_log" ] || [ ! "$_u_log" -nt "$MARK" ]; then
    echo "BAD none from this run"
  elif grep -q 'lags behind' "$_u_log"; then
    _u_lag="$(grep -o 'lags behind.*' "$_u_log" | head -1)"
    _u_gap=""
    echo "$_u_lag" | grep -q 'is pending' && ! echo "$_u_lag" | grep -qE 'changed|two ledger|not in the folder|no ledger' \
      && _u_gap="$(only_gap "$_u_lag")"
    if [ -n "$_u_gap" ]; then
      echo "OK lags behind only by $_u_gap, newer than the framework release (G4 A)"
    else
      echo "BAD 'lags behind' ($_u_log)"
    fi
  elif grep -q 'Database migrations: up to date (' "$_u_log"; then
    echo "OK $(grep -o 'Database migrations: up to date ([^)]*)' "$_u_log" | head -1)"
  else
    echo "BAD no 'Database migrations: up to date (' line ($_u_log)"
  fi
}

step_ui() {
  if [ "$UI_SHARDS" = 1 ]; then step_ui_single; else step_ui_shards; fi
}

step_ui_single() {
  local _u_b
  "$UITESTS/run.sh" --no-build --run-id "$UI_ID" > "$RUN/ui-tests.log" 2>&1; rc=$?
  line="$(grep -E '^PASS [0-9]+  FAIL [0-9]+  SKIP [0-9]+' "$RUN/ui-tests.log" | tail -1)"
  read -r _ p _ f _ s _ <<< "$line"
  if [ -z "$line" ]; then
    bad "UI tests: no summary (rc $rc, see ui-tests.log)"
  elif [ $rc != 0 ] && [ "$f" = 0 ]; then
    bad "UI tests: run.sh failed (rc $rc, see ui-tests.log)"
  else
    judge_counts ui "$p" "$f" "$s"
  fi
  _u_b="$(ui_backend_log "$RUN/ui-tests.log")"
  case "$_u_b" in OK*) ok "UI backend.log: ${_u_b#OK }" ;; *) bad "UI backend.log: ${_u_b#BAD }" ;; esac
}

step_ui_shards() {
  local _u_n="$UI_SHARDS" _u_id _u_k _u_i _u_args _u_pid _u_rc _u_l _u_ok=1 _u_sum_p=0 _u_sum_f=0 _u_sum_s=0
  local _u_sampler _u_b _u_bmsg="" _u_bbad="" _u_info="" _u_union
  local -a _u_pids=() _u_rcs=()
  _u_id="$UI_ID"   # built in stage A (lane ui-build)
  : > "$RUN/ui-tests.log"
  # one line every 10 s: load average and available memory
  ( while :; do
      echo "$(date +%H:%M:%S) load $(cut -d' ' -f1-3 /proc/loadavg) mem_avail_mb $(awk '/MemAvailable/ { printf "%d", $2 / 1024 }' /proc/meminfo)"
      sleep 10
    done ) > "$RUN/ui-load.log" 2>&1 &
  _u_sampler=$!
  for ((_u_k = 1; _u_k <= _u_n; _u_k++)); do
    _u_i=$((_u_k - 1)); _u_args=(--no-build --shard "$_u_k/$_u_n" --run-id "$_u_id")
    [ $_u_k = 1 ] || _u_args+=(--ports "${UI_BPORTS[$_u_i]}" "${UI_WPORTS[$_u_i]}")
    "$UITESTS/run.sh" "${_u_args[@]}" > "$RUN/ui-tests-s$_u_k.log" 2>&1 &
    _u_pids+=($!)
  done
  for ((_u_k = 1; _u_k <= _u_n; _u_k++)); do
    wait "${_u_pids[$((_u_k - 1))]}"; _u_rcs+=($?)
  done
  kill "$_u_sampler" 2>/dev/null; wait "$_u_sampler" 2>/dev/null
  for ((_u_k = 1; _u_k <= _u_n; _u_k++)); do
    _u_rc="${_u_rcs[$((_u_k - 1))]}"
    { echo "=== shard $_u_k/$_u_n (rc $_u_rc): ui-tests-s$_u_k.log"; cat "$RUN/ui-tests-s$_u_k.log"; } >> "$RUN/ui-tests.log"
    _u_l="$(grep -E '^PASS [0-9]+  FAIL [0-9]+  SKIP [0-9]+' "$RUN/ui-tests-s$_u_k.log" | tail -1)"
    read -r _ p _ f _ s _ <<< "$_u_l"
    if [ -z "$_u_l" ]; then
      bad "UI tests shard $_u_k/$_u_n: no summary (rc $_u_rc, see ui-tests-s$_u_k.log)"; _u_ok=0; continue
    elif [ "$_u_rc" != 0 ] && [ "$f" = 0 ]; then
      bad "UI tests shard $_u_k/$_u_n: run.sh failed (rc $_u_rc, see ui-tests-s$_u_k.log)"; _u_ok=0
    fi
    _u_sum_p=$((_u_sum_p + p)); _u_sum_f=$((_u_sum_f + f)); _u_sum_s=$((_u_sum_s + s))
    _u_info="$_u_info, s$_u_k $p/$f/$s in $(echo "$_u_l" | grep -oE '[0-9]+ s$')"
    _u_b="$(ui_backend_log "$RUN/ui-tests-s$_u_k.log")"
    case "$_u_b" in
      OK*) _u_bmsg="${_u_b#OK }" ;;
      *) _u_bbad="$_u_bbad; shard $_u_k: ${_u_b#BAD }" ;;
    esac
  done
  # every test class in exactly one shard's reports
  _u_union="$(python3 - "$UITESTS/suite/src/test/java" "$UITESTS/suite/target" "$_u_n" <<'PY'
import glob, os, re, sys, xml.etree.ElementTree as ET
src, target, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
pat = re.compile(r"^(Test.*|.*Test|.*Tests|.*TestCase)\.java$")
want = {os.path.basename(f)[:-5] for f in glob.glob(os.path.join(src, "**", "*.java"), recursive=True) if pat.match(os.path.basename(f))}
seen = {}
for k in range(1, n + 1):
    for f in glob.glob(os.path.join(target, f"surefire-reports-s{k}", "TEST-*.xml")):
        c = (ET.parse(f).getroot().get("name") or "").rsplit(".", 1)[-1]
        seen.setdefault(c, []).append(k)
missing = sorted(want - set(seen)); twice = sorted(c for c, ks in seen.items() if len(ks) > 1)
extra = sorted(set(seen) - want)
if missing or twice or extra:
    print("BAD " + "; ".join(x for x in [missing and "not run: " + " ".join(missing), twice and "in two shards: " + " ".join(twice), extra and "unknown: " + " ".join(extra)] if x))
else:
    print(f"OK {len(want)}")
PY
)"
  case "$_u_union" in
    OK*) ok "UI shards: $_u_n shards at the same time (${_u_info#, }), each of the ${_u_union#OK } test classes ran in one shard" ;;
    *) bad "UI shards: ${_u_union#BAD }" ;;
  esac
  [ $_u_ok = 1 ] && judge_counts ui "$_u_sum_p" "$_u_sum_f" "$_u_sum_s"
  if [ -n "$_u_bbad" ]; then bad "UI backend.log: ${_u_bbad#; }"
  else ok "UI backend.log: $_u_bmsg ($_u_n shards)"; fi
}
[ "$MODE" = full ] && gl_suite "$SUITES" ui "$MODE" "UI tests" ui "$RUN/ui-tests.log" step_ui
gl_after release webapp   # both use photracs_frontend's lock (webapp rewrites, then restores it)
gl_after framework-gate ui   # G6 = A: no third browser suite beside the UI shards (fast: no ui lane)
gl_first ui backend webapp release importer appdocs
wait_jobs

# --- summary ------------------------------------------------------------------
echo
echo "gate $MODE summary  ($(date '+%Y-%m-%d %H:%M'))"
for r in "${REPOS[@]}"; do
  printf '  %-20s %s%s\n' "$r" "$(git -C "$WS/$r" rev-parse --short HEAD)" \
    "$([ -n "$(git -C "$WS/$r" status --porcelain)" ] && echo ' +changes')"
done
gl_results | sed 's/^/  /'
gl_timings
for fwf in framework-gate-prepare framework-gate; do
  fwrun="$(cat "$RUN/$fwf.run" 2>/dev/null)"
  if [ -n "$fwrun" ] && [ -f "$fwrun/timings.tsv" ]; then
    echo "framework gate lanes ($fwrun/timings.tsv):"
    awk -F'\t' -v t0="$GL_T0" 'NR > 1 { printf "  fw:%-19s %7s  %-4s  start %5s\n", $1, $4, $6, sprintf("+%.0f", $2 - t0) }' "$fwrun/timings.tsv"
  fi
done
if ! gl_failed; then
  echo "gate $MODE: GREEN"
  exit 0
fi
gl_fail_report
echo "gate $MODE: RED (logs: $RUN)"
exit 1
