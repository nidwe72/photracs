#!/usr/bin/env bash
# side: app
# Compares the configuration rows (app_config_object) of two databases by
# code path, not by id: ids differ between dev and the snapshot
# (framework phase A0b). Report only; changes nothing.
#
#   photracs/tools/config-diff.sh               dev DB vs UI-test snapshot
#   photracs/tools/config-diff.sh <db-a> <db-b>
#
# A row's path is the chain of its parents' codes with the type in
# brackets, e.g. "cameras[ViewNode]/cameraList[DataForm]/name[DataFormElement]".
# Test rows (id >= 100000, test-config.sql) are left out. Exit 0 = no drift.
# Runs from any working directory; the default databases come from the
# workspace (dev/howtos.md, "Find the workspace from a script or test").
set -euo pipefail
find_workspace() {
  if [ -n "${CYRODRACS_WORKSPACE:-}" ]; then
    (CDPATH= cd -- "$CYRODRACS_WORKSPACE" && pwd) && return
    echo "config-diff: CYRODRACS_WORKSPACE=$CYRODRACS_WORKSPACE is not a folder" >&2; return 1
  fi
  local d; d="$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
  while [ "$d" != / ]; do
    [ -d "$d/cyrodracs_db" ] && { echo "$d"; return 0; }
    d="$(dirname "$d")"
  done
  echo "config-diff: workspace not found (no cyrodracs_db/ above this script; set CYRODRACS_WORKSPACE)" >&2; return 1
}
if [ $# -lt 2 ]; then WS="$(find_workspace)" || exit 2; fi
a="${1:-$WS/cyrodracs_db/appConfig.db}"
b="${2:-$WS/photracs_tests_ui/snapshot/photracs.db}"
exec python3 - "$a" "$b" <<'PY'
import sqlite3, sys
def rows(path):
    c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    t = dict(c.execute("select id, code from app_config_type"))
    objs = {i: (code, ev, p, tid) for i, code, ev, p, tid in
            c.execute("select id, code, enum_value, parent_object_id, type_id from app_config_object where id < 100000")}
    def path(i, seen=()):
        code, ev, p, tid = objs[i]
        me = f"{code}[{t.get(tid, tid)}]"
        return me if p in (None, -1) or p not in objs or i in seen else path(p, seen + (i,)) + "/" + me
    out = {}
    for i, (code, ev, p, tid) in objs.items():
        k = path(i)
        out.setdefault(k, []).append(ev)
    types = {code: dict(zip(("coll", "enum", "field", "java", "parent"), r)) for code, *r in
             c.execute("select t.code, t.is_collection, t.is_enum, t.field_name, t.java_type, p.code from app_config_type t left join app_config_type p on p.id = t.parent_type_id")}
    return out, types
(ra, ta), (rb, tb) = rows(sys.argv[1]), rows(sys.argv[2])
n = 0
def say(s):
    global n; n += 1; print(s)
for k in sorted(set(ta) | set(tb)):
    if k not in tb: say(f"type only in A: {k}")
    elif k not in ta: say(f"type only in B: {k}")
    elif ta[k] != tb[k]: say(f"type differs: {k}: A {ta[k]} / B {tb[k]}")
for k in sorted(set(ra) | set(rb)):
    if k not in rb: say(f"row only in A: {k} = {ra[k]}")
    elif k not in ra: say(f"row only in B: {k} = {rb[k]}")
    elif sorted(map(str, ra[k])) != sorted(map(str, rb[k])): say(f"value differs: {k}: A {ra[k]} / B {rb[k]}")
print(f"A = {sys.argv[1]}\nB = {sys.argv[2]}\n{n} difference(s); {len(ra)} paths in A, {len(rb)} in B")
sys.exit(1 if n else 0)
PY
