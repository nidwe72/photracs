#!/usr/bin/env python3
"""V0034 Contract: drop the model's focal fields and focal / aperture text
(lens model update, phase A3c-1; 2026-12-17; lenses.md L18.3, L18.4,
L18.19; decisions KF, FT; review 10 F14).

  python3 V0034__drop_model_focal_fields.py <db> [--dry-run]

V0032 copied the model's focal kind, focal and apertures onto its lenses
(review 9 mapping) and V0033 moved the form, the lists and the rules onto
the lens; this script drops the seven columns of camera_lens_model that
are left: focal_kind, focal_min, focal_max, aperture_min, aperture_max and
the text columns focal and aperture (FT: not mapped since L17.8; they only
repeat the name and the numbers, e.g. model 1491 "Vario-Sonnar T* 28-56 mm
f/3.5-6.5 (Contax TVS)" with "28-56" next to 28 / 56; what they said beyond
the numbers is in the note since V0018). One transaction:

 1. Checks that nothing is lost (frozen state after V0033, same in both
    DBs): 7,789 models, 11,296 lenses, every model has a lens, and every
    lens holds its model's five values by the mapping (focal_kind,
    focal_min, focal_max; aperture_min -> largest_aperture_wide,
    aperture_max -> largest_aperture_tele); the texts are counted (focal
    7,165, aperture 7,338). No index, view or trigger names the columns,
    and no stored config row names a model focal field: a binding of a
    lens model form, a column or sort key of a list showing one, a part of
    a lens model renderer, a dotted path model.focal... / model.aperture...
    anywhere, an expression body calling a focal getter of CameraLensModel
    (as V0033 asserted).
 2. ALTER TABLE camera_lens_model DROP COLUMN for the seven columns.
 3. Checks the result: the seven columns are gone, 18 columns are left,
    7,789 models and 11,296 lenses, the lenses' focal kinds (UNIFOCAL
    6,793, VARIOFOCAL 2,767, RANGE 847, UNKNOWN 889) and filled values
    (focal_min 10,407, focal_max 3,614, largest_aperture_wide 10,781,
    largest_aperture_tele 3,569) unchanged, PRAGMA foreign_key_check and
    integrity_check clean.

Any difference stops it with nothing written. A real run is refused when
the ledger already holds V0034; the ledger row is written in the same
transaction. No config rows are touched, so V0019's Db helper is not
copied (as V0024, V0027, V0029). Undo only by the `_pre_V0034` backups
(L18.19, rollback).
"""
import hashlib
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0034'
NAME = 'drop_model_focal_fields'

TABLE = 'camera_lens_model'
DROPPED = ('focal_kind', 'focal_min', 'focal_max', 'aperture_min', 'aperture_max', 'focal', 'aperture')
COLUMNS_LEFT = 18
# lens column <- model column (review 9 mapping, V0032)
MAPPING = [('focal_kind', 'focal_kind'), ('focal_min', 'focal_min'), ('focal_max', 'focal_max'),
           ('largest_aperture_wide', 'aperture_min'), ('largest_aperture_tele', 'aperture_max')]
MODEL_FIELDS = ('focalKind', 'focalMin', 'focalMax', 'apertureMin', 'apertureMax', 'focal', 'aperture')
GETTER = re.compile(r'get(FocalKind|FocalMin|FocalMax|ApertureMin|ApertureMax)\(')
DOTTED = re.compile(r'\bmodel\.(' + '|'.join(MODEL_FIELDS) + r')\b')
FIELD = re.compile(r'\b(' + '|'.join(MODEL_FIELDS) + r')\b')
TEXT_TYPES = ('ExpressionDescription', 'DataFormLabel', 'ViewNodeLabel', 'TableColumnHeader',
              'GridTableColumnHeader')

MODELS = 7789
LENSES = 11296
FOCAL_TEXTS = 7165
APERTURE_TEXTS = 7338
LENS_KINDS = {'UNIFOCAL': 6793, 'VARIOFOCAL': 2767, 'RANGE': 847, 'UNKNOWN': 889}
LENS_FILLED = {'focal_min': 10407, 'focal_max': 3614, 'largest_aperture_wide': 10781,
               'largest_aperture_tele': 3569}


class Stop(Exception):
    pass


def one(conn, sql, args=()):
    return conn.execute(sql, args).fetchone()[0]


def columns(conn, table=TABLE):
    return [r[1] for r in conn.execute(f'PRAGMA table_info({table})')]


def expect(what, got, want):
    if got != want:
        raise Stop(f'{what}: expected {want}, found {got}')


def lens_state(conn):
    kinds = dict(conn.execute('SELECT focal_kind, count(*) FROM camera_lens GROUP BY 1').fetchall())
    filled = {c: one(conn, f'SELECT count(*) FROM camera_lens WHERE {c} IS NOT NULL') for c in LENS_FILLED}
    return kinds, filled


def subtree(conn, root):
    return conn.execute(
        """WITH RECURSIVE sub(id) AS (SELECT ? UNION ALL
               SELECT o.id FROM app_config_object o JOIN sub ON o.parent_object_id = sub.id)
           SELECT o.id, t.code, o.code FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
           WHERE o.id IN (SELECT id FROM sub)""", (root,)).fetchall()


def leftovers(conn):
    """Stored config rows that still name a model focal field."""
    out = []
    model_forms = conn.execute(
        """SELECT f.id, f.code FROM app_config_object fe JOIN app_config_type t ON t.id = fe.type_id
           JOIN app_config_object f ON f.id = fe.parent_object_id
           WHERE t.code = 'DataFormEntityType' AND fe.enum_value = 'CAMERA_LENS_MODEL'""").fetchall()
    if not model_forms:
        raise Stop('no lens model form found')
    for form_id, form_code in model_forms:
        # the form's own bindings (not those of its grids, which name lens fields)
        for bid, code in conn.execute(
                """SELECT b.id, b.code FROM app_config_object e JOIN app_config_type et ON et.id = e.type_id
                   JOIN app_config_object b ON b.parent_object_id = e.id
                   JOIN app_config_type bt ON bt.id = b.type_id
                   WHERE e.parent_object_id = ? AND et.code = 'DataFormElement'
                     AND bt.code IN ('DataBinding', 'ReloadOnChangeOf')""", (form_id,)):
            if code in MODEL_FIELDS:
                out.append(f'{form_code}: binding {bid} {code}')
        # lists showing the form: column keys and sort fields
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
            if t not in ('EntityRenderer', 'EntityRendererEntityType') + TEXT_TYPES and FIELD.search(code or ''):
                out.append(f'renderer {renderer}: {t} {i} {code}')
    for i, t, code in conn.execute(
            """SELECT o.id, t.code, o.code FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id"""):
        text = code or ''
        if t not in TEXT_TYPES and DOTTED.search(text):
            out.append(f'{t} {i} names {text[:60]}')
        if t == 'ExpressionBody' and (('CameraLensModel' in text and GETTER.search(text))
                                      or re.search(r'getModel\(\)\s*\.\s*' + GETTER.pattern, text)):
            out.append(f'ExpressionBody {i} calls a focal getter of CameraLensModel')
    return out


def check_before(conn):
    cols = columns(conn)
    expect('columns of the model before', [c for c in DROPPED if c not in cols], [])
    expect('models', one(conn, f'SELECT count(*) FROM {TABLE}'), MODELS)
    expect('lenses', one(conn, 'SELECT count(*) FROM camera_lens'), LENSES)
    expect('models without a lens', one(conn, f"""SELECT count(*) FROM {TABLE} m
        WHERE NOT EXISTS (SELECT 1 FROM camera_lens l WHERE l.model_id = m.id)"""), 0)
    differ = ' OR '.join(f'l.{lc} IS NOT m.{mc}' for lc, mc in MAPPING)
    expect('lenses not holding their model\'s focal and apertures (review 9 mapping)',
           one(conn, f'SELECT count(*) FROM camera_lens l JOIN {TABLE} m ON m.id = l.model_id WHERE {differ}'), 0)
    expect('focal texts', one(conn, f'SELECT count(*) FROM {TABLE} WHERE focal IS NOT NULL'), FOCAL_TEXTS)
    expect('aperture texts', one(conn, f'SELECT count(*) FROM {TABLE} WHERE aperture IS NOT NULL'), APERTURE_TEXTS)
    expect('lens focal kinds', lens_state(conn)[0], LENS_KINDS)
    expect('lens values filled', lens_state(conn)[1], LENS_FILLED)
    used = conn.execute(
        """SELECT type, name, sql FROM sqlite_master WHERE type IN ('index', 'view', 'trigger') AND sql IS NOT NULL
           AND (tbl_name = ? OR type = 'view')""", (TABLE,)).fetchall()
    named = [(t, n) for t, n, sql in used if re.search(r'\b(' + '|'.join(DROPPED) + r')\b', sql)]
    expect('indexes, views, triggers naming the columns', named, [])
    expect('config rows naming a model focal field', leftovers(conn), [])


def drop(conn):
    for c in DROPPED:
        conn.execute(f'ALTER TABLE {TABLE} DROP COLUMN {c}')


def check_after(conn):
    cols = columns(conn)
    expect('dropped columns left', [c for c in DROPPED if c in cols], [])
    expect('columns left', len(cols), COLUMNS_LEFT)
    expect('models after', one(conn, f'SELECT count(*) FROM {TABLE}'), MODELS)
    expect('lenses after', one(conn, 'SELECT count(*) FROM camera_lens'), LENSES)
    expect('lens focal kinds after', lens_state(conn)[0], LENS_KINDS)
    expect('lens values filled after', lens_state(conn)[1], LENS_FILLED)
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
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0033'").fetchone():
        raise Stop('needs V0033')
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
    print(f'  {TABLE}: dropped {", ".join(DROPPED)} ({MODELS:,} models; nothing lost: all {LENSES:,} lenses '
          f'hold their model\'s focal kind, focal and apertures; {FOCAL_TEXTS:,} focal and {APERTURE_TEXTS:,} '
          f'aperture texts dropped, FT)')
    print('  no index, view, trigger or stored configuration names a model focal field')
    print(f'{"DRY RUN (nothing written)" if dry else "applied"}: {path}')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv))
    except Stop as e:
        print(f'{VERSION}: {e}', file=sys.stderr)
        sys.exit(2)
