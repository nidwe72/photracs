#!/usr/bin/env python3
"""V0058 Contract: drop the model's element and group counts and its design
text (lens model update, phase B8; 2026-12-18; lenses.md L18.10, L18.19 B8,
L18.32 NH, L18.33 NHD, DTX).

  python3 V0058__drop_model_counts_and_design.py <db> [--dry-run]

NH: element and group counts live only on the construction. V0056 gave
every model with counts (4,861 with elements, 4,796 with groups) an own
construction (the export's, or a bare one, EG), listed the 22 models whose
counts differ from all their own constructions and kept their old numbers
in the note of their links ("Old photracs counts of the model: e/g", NHD);
it put the 93 real design texts into the note of the model's own
construction ("Old photracs design text: ...", DTX). V0057 took the three
fields off the model form. This script drops the three columns of
camera_lens_model that are left: element_count, group_count and
elements_groups (the Java field `design`). One transaction:

 1. Checks that nothing is lost (the state after V0057, the same in both
    DBs): 7,999 models; every model with counts has an own construction;
    4,839 models hold the counts of one of them, and each of the other 22
    has its old numbers in the note of every own link; the 227 design texts
    are 65 "n/?" (each "n" equals the model's element count, the construction
    has it), 69 "unknown" ("unbekannt", "?", "None") and 93 real texts, each
    in the note of an own construction. No index, view or trigger names the
    columns, and no stored config row names them: a binding of a lens model
    form, a column or sort key of a list showing one, a part of a lens model
    renderer, a dotted path model.elements / model.groups / model.design, an
    expression body calling getElements / getGroups / getDesign of
    CameraLensModel.
 2. ALTER TABLE camera_lens_model DROP COLUMN for the three columns.
 3. Checks the result: the three columns are gone, 22 columns are left,
    7,999 models and 5,421 constructions with their 5,633 model links
    unchanged, PRAGMA foreign_key_check and integrity_check clean.

Any difference stops it with nothing written. A real run is refused when
the ledger already holds V0058; the ledger row is written in the same
transaction. No config rows are touched, so V0019's Db helper is not copied
(as V0034). Undo only by the `_pre_V0056` backups (L18.19, rollback).
"""
import hashlib
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0058'
NAME = 'drop_model_counts_and_design'

TABLE = 'camera_lens_model'
DROPPED = ('element_count', 'group_count', 'elements_groups')
COLUMNS_LEFT = 22
MODEL_FIELDS = ('elements', 'groups', 'design')
GETTER = re.compile(r'get(Elements|Groups|Design)\(')
DOTTED = re.compile(r'\bmodel\.(' + '|'.join(MODEL_FIELDS) + r')\b')
TEXT_TYPES = ('ExpressionDescription', 'DataFormLabel', 'ViewNodeLabel', 'TableColumnHeader',
              'GridTableColumnHeader')

MODELS = 7999
CONSTRUCTIONS, MODEL_LINKS = 5421, 5633
WITH_ELEMENTS, WITH_GROUPS = 4861, 4796
SAME, DIFFERING = 4839, 22
TEXTS = {'n/?': 65, 'unknown': 69, 'real': 93}
UNKNOWN_TEXTS = ('unbekannt', '?', 'None')
OWN = """SELECT c.id, c.element_count, c.group_count, c.note, l.note FROM camera_lens_model_construction l
         JOIN camera_lens_construction c ON c.id = l.construction_id WHERE l.model_id = ? AND l.kind = 'OWN_DESIGN'"""


class Stop(Exception):
    pass


def one(conn, sql, args=()):
    return conn.execute(sql, args).fetchone()[0]


def columns(conn, table=TABLE):
    return [r[1] for r in conn.execute(f'PRAGMA table_info({table})')]


def expect(what, got, want):
    if got != want:
        raise Stop(f'{what}: expected {want}, found {got}')


def text_kind(t):
    t = t.strip()
    if re.fullmatch(r'\d+/\?', t):
        return 'n/?'
    if t in UNKNOWN_TEXTS:
        return 'unknown'
    return 'real'


def subtree(conn, root):
    return conn.execute(
        """WITH RECURSIVE sub(id) AS (SELECT ? UNION ALL
               SELECT o.id FROM app_config_object o JOIN sub ON o.parent_object_id = sub.id)
           SELECT o.id, t.code, o.code FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
           WHERE o.id IN (SELECT id FROM sub)""", (root,)).fetchall()


def leftovers(conn):
    """Stored config rows that still name a model count field (as V0034)."""
    out = []
    model_forms = conn.execute(
        """SELECT f.id, f.code FROM app_config_object fe JOIN app_config_type t ON t.id = fe.type_id
           JOIN app_config_object f ON f.id = fe.parent_object_id
           WHERE t.code = 'DataFormEntityType' AND fe.enum_value = 'CAMERA_LENS_MODEL'""").fetchall()
    if not model_forms:
        raise Stop('no lens model form found')
    for form_id, form_code in model_forms:
        for bid, code in conn.execute(
                """SELECT b.id, b.code FROM app_config_object e JOIN app_config_type et ON et.id = e.type_id
                   JOIN app_config_object b ON b.parent_object_id = e.id
                   JOIN app_config_type bt ON bt.id = b.type_id
                   WHERE e.parent_object_id = ? AND et.code = 'DataFormElement'
                     AND bt.code IN ('DataBinding', 'ReloadOnChangeOf')""", (form_id,)):
            if code in MODEL_FIELDS:
                out.append(f'{form_code}: binding {bid} {code}')
        for (view_id,) in conn.execute(
                """SELECT r.parent_object_id FROM app_config_object r JOIN app_config_type t ON t.id = r.type_id
                   WHERE t.code = 'ViewNodeDataFormRef' AND r.code = ?""", (form_code,)):
            for kid, kt, code in conn.execute(
                    """SELECT k.id, kt.code, k.code FROM app_config_object c
                       JOIN app_config_object k ON k.parent_object_id = c.id
                       JOIN app_config_type kt ON kt.id = k.type_id
                       WHERE c.parent_object_id = ? AND kt.code IN ('TableColumnKey', 'SortFieldField')""",
                    (view_id,)):
                if code in MODEL_FIELDS:
                    out.append(f'view {view_id}: {kt} {kid} {code}')
    for (renderer,) in conn.execute(
            """SELECT r.parent_object_id FROM app_config_object r JOIN app_config_type t ON t.id = r.type_id
               WHERE t.code = 'EntityRendererEntityType' AND r.enum_value = 'CAMERA_LENS_MODEL'"""):
        for i, t, code in subtree(conn, renderer):
            if t not in ('EntityRenderer', 'EntityRendererEntityType') + TEXT_TYPES \
                    and re.search(r'\b(' + '|'.join(MODEL_FIELDS) + r')\b', code or ''):
                out.append(f'renderer {renderer}: {t} {i} {code}')
    for i, t, code in conn.execute(
            """SELECT o.id, t.code, o.code FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id"""):
        text = code or ''
        if t not in TEXT_TYPES and DOTTED.search(text):
            out.append(f'{t} {i} names {text[:60]}')
        if t == 'ExpressionBody' and (('CameraLensModel' in text and GETTER.search(text))
                                      or re.search(r'getModel\(\)\s*\.\s*' + GETTER.pattern, text)):
            out.append(f'ExpressionBody {i} calls a count getter of CameraLensModel')
    return out


def check_before(conn):
    cols = columns(conn)
    expect('columns of the model before', [c for c in DROPPED if c not in cols], [])
    expect('models', one(conn, f'SELECT count(*) FROM {TABLE}'), MODELS)
    expect('constructions / model links', (one(conn, 'SELECT count(*) FROM camera_lens_construction'),
                                           one(conn, 'SELECT count(*) FROM camera_lens_model_construction')),
           (CONSTRUCTIONS, MODEL_LINKS))
    expect('models with elements / groups', (one(conn, f'SELECT count(element_count) FROM {TABLE}'),
                                             one(conn, f'SELECT count(group_count) FROM {TABLE}')),
           (WITH_ELEMENTS, WITH_GROUPS))
    same, differing, no_home, not_kept = 0, 0, [], []
    for mid, e, g in conn.execute(f"""SELECT id, element_count, group_count FROM {TABLE}
                                      WHERE element_count IS NOT NULL OR group_count IS NOT NULL"""):
        owns = conn.execute(OWN, (mid,)).fetchall()
        if not owns:
            no_home.append(mid)
        elif any(o[1] == e and o[2] == g for o in owns):
            same += 1
        else:
            differing += 1
            text = f'Old photracs counts of the model: {"?" if e is None else e}/{"?" if g is None else g}'
            if not all(o[4] and text in o[4] for o in owns):
                not_kept.append(mid)
    expect('models with counts and no own construction', no_home, [])
    expect('models holding the counts of an own construction / differing (NH)', (same, differing),
           (SAME, DIFFERING))
    expect('differing models whose old counts are not in the note of every own link (NHD)', not_kept, [])
    kinds, lost = {}, []
    for mid, e, t in conn.execute(f'SELECT id, element_count, elements_groups FROM {TABLE} '
                                  f'WHERE elements_groups IS NOT NULL'):
        k = text_kind(t)
        kinds[k] = kinds.get(k, 0) + 1
        if k == 'n/?' and int(t.strip()[:-2]) != e:
            lost.append(mid)
        if k == 'real' and not any(o[3] and f'Old photracs design text: {t.strip()}' in o[3]
                                   for o in conn.execute(OWN, (mid,)).fetchall()):
            lost.append(mid)
    expect('design texts by kind', kinds, TEXTS)
    expect('design texts whose content has no other home (DTX)', lost, [])
    used = conn.execute(
        """SELECT type, name, sql FROM sqlite_master WHERE type IN ('index', 'view', 'trigger') AND sql IS NOT NULL
           AND (tbl_name = ? OR type = 'view')""", (TABLE,)).fetchall()
    named = [(t, n) for t, n, sql in used if re.search(r'\b(' + '|'.join(DROPPED) + r')\b', sql)]
    expect('indexes, views, triggers naming the columns', named, [])
    expect('config rows naming a model count field', leftovers(conn), [])


def drop(conn):
    for c in DROPPED:
        conn.execute(f'ALTER TABLE {TABLE} DROP COLUMN {c}')


def check_after(conn):
    cols = columns(conn)
    expect('dropped columns left', [c for c in DROPPED if c in cols], [])
    expect('columns left', len(cols), COLUMNS_LEFT)
    expect('models after', one(conn, f'SELECT count(*) FROM {TABLE}'), MODELS)
    expect('constructions / model links after', (one(conn, 'SELECT count(*) FROM camera_lens_construction'),
                                                 one(conn, 'SELECT count(*) FROM camera_lens_model_construction')),
           (CONSTRUCTIONS, MODEL_LINKS))
    expect('foreign key check', conn.execute('PRAGMA foreign_key_check').fetchall(), [])
    expect('integrity check', [r[0] for r in conn.execute('PRAGMA integrity_check')], ['ok'])


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0057'").fetchone():
        raise Stop('needs V0057')
    conn.execute('BEGIN')
    try:
        check_before(conn)
        drop(conn)
        check_after(conn)
        if dry:
            conn.execute('ROLLBACK')
        else:
            with open(os.path.abspath(__file__), 'rb') as f:
                digest = hashlib.sha256(f.read()).hexdigest()
            conn.execute('INSERT INTO db_migration(version, name, sha256, applied_at) VALUES (?, ?, ?, ?)',
                         (VERSION, NAME, digest, datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')))
            conn.execute('COMMIT')
    except BaseException:
        conn.execute('ROLLBACK')
        raise
    print(f'  {TABLE}: dropped {", ".join(DROPPED)} ({MODELS:,} models; nothing lost: every model with counts '
          f'has an own construction, {SAME:,} hold its counts, the {DIFFERING} others keep theirs in the link note '
          f'(NHD); the {TEXTS["real"]} real design texts are in the construction notes, {TEXTS["n/?"]} "n/?" and '
          f'{TEXTS["unknown"]} "unknown" dropped)')
    print('  no index, view, trigger or stored configuration names a model count field')
    print(f'{"DRY RUN (nothing written)" if dry else "applied"}: {path}')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv))
    except Stop as e:
        print(f'{VERSION}: {e}', file=sys.stderr)
        sys.exit(2)
