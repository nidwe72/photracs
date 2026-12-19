#!/usr/bin/env python3
"""V0029 Contract: drop the model's year, year_to and doubtful (lens model
update, phase A2d; 2026-12-17; lenses.md L18.12, L18.19; decisions DC, DF,
MDT, IB).

  python3 V0029__drop_model_year_and_doubtful.py <db> [--dry-run]

V0027 copied the old values into the dating fields of MDT and V0028 moved
the form, the lists and the caption onto them; this script drops the
three old columns of camera_lens_model. One transaction:

 1. Checks that nothing is lost (frozen state after V0028, same in both
    DBs): 7,789 models; every exact year (6,062) is from_earliest =
    from_latest = year; every year_to (1,639) is to_earliest = to_latest =
    year_to, and no model without year_to has to years; doubtful is never
    empty, not doubtful (2,661) is exactly dating certainty SURE, and all
    1,727 models without an exact year are doubtful. No index, view or
    trigger names the columns, and no stored config row (form binding of
    a lens model form, list key, caption part, expression body) names the
    model's year, yearTo or doubtful (as V0028 asserted).
 2. ALTER TABLE camera_lens_model DROP COLUMN year, year_to, doubtful.
 3. Checks the result: the three columns are gone, the eight dating
    columns are still there, 7,789 models with the same counts per dating
    certainty (SURE 2,661, PROBABLE 3,401, GUESSED 1,691, UNKNOWN 36),
    and PRAGMA foreign_key_check / integrity_check are clean.

Any difference stops it with nothing written. A real run is refused when
the ledger already holds V0029; the ledger row is written in the same
transaction. No config rows are touched, so V0019's Db helper is not
copied (as V0024, V0027). Undo only by the `_pre_V0029` backups
(L18.19, rollback).
"""
import hashlib
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0029'
NAME = 'drop_model_year_and_doubtful'

TABLE = 'camera_lens_model'
DROPPED = ('year', 'year_to', 'doubtful')
DATING = ('from_earliest', 'from_latest', 'from_circa', 'to_earliest', 'to_latest', 'to_ongoing',
          'dating_certainty', 'dating_reason')

MODELS = 7789
EXACT = 6062
YEAR_TO = 1639
NOT_DOUBTFUL = 2661
WITHOUT_YEAR = 1727
CERTAINTIES = {'SURE': 2661, 'PROBABLE': 3401, 'GUESSED': 1691, 'UNKNOWN': 36}

MODELS_VIEW = 'lensModels'
CAPTION = 'lensModelCaption'


class Stop(Exception):
    pass


def one(conn, sql, args=()):
    return conn.execute(sql, args).fetchone()[0]


def count(conn, where):
    return one(conn, f'SELECT count(*) FROM {TABLE} WHERE {where}')


def columns(conn):
    return [r[1] for r in conn.execute(f'PRAGMA table_info({TABLE})')]


def certainties(conn):
    return dict(conn.execute(f'SELECT dating_certainty, count(*) FROM {TABLE} GROUP BY 1').fetchall())


def leftovers(conn):
    """Stored config rows that still name the model's year, yearTo or doubtful (copy of V0028's)."""
    out = []
    model_types = ('DataBinding', 'TableColumnKey', 'GridTableColumnKey', 'EntityRendererSortFieldField',
                   'EntityRendererSearchField')
    form_ids = {r[0] for r in conn.execute(
        """SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
           JOIN app_config_object e ON e.id = o.parent_object_id JOIN app_config_object f ON f.id = e.parent_object_id
           JOIN app_config_object fe ON fe.parent_object_id = f.id JOIN app_config_type fet ON fet.id = fe.type_id
           WHERE t.code = 'DataBinding' AND fet.code = 'DataFormEntityType' AND fe.enum_value = 'CAMERA_LENS_MODEL'
             AND o.code IN ('year', 'yearTo', 'doubtful')""")}
    for i in sorted(form_ids):
        out.append(f'binding {i}')
    for i, t, code in conn.execute(
            f"""SELECT o.id, t.code, o.code FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                WHERE t.code IN ({','.join('?' * len(model_types))})
                  AND o.code IN ('model.year', 'model.yearTo', 'model.doubtful')""", model_types):
        out.append(f'{t} {i} {code}')
    for i, t in conn.execute(
            """SELECT o.id, t.code FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
               WHERE t.code = 'ExpressionBody'
                 AND (o.code LIKE '%getYear()%' OR o.code LIKE '%getYearTo()%' OR o.code LIKE '%getDoubtful()%')"""):
        out.append(f'{t} {i}')
    renderer = conn.execute(
        """SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
           WHERE t.code = 'EntityRenderer' AND o.code = ?""", (CAPTION,)).fetchone()
    if renderer:
        for i, t, code in conn.execute(
                """WITH RECURSIVE sub(id) AS (SELECT ? UNION ALL
                       SELECT o.id FROM app_config_object o JOIN sub ON o.parent_object_id = sub.id)
                   SELECT o.id, t.code, o.code FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                   WHERE o.id IN (SELECT id FROM sub)""", (renderer[0],)):
            if re.search(r'\b(year|yearTo|doubtful)\b', code or '') and t != 'EntityRendererEntityType':
                out.append(f'{t} {i} {code}')
    for i, code in conn.execute(
            """SELECT k.id, k.code FROM app_config_object k JOIN app_config_type t ON t.id = k.type_id
               JOIN app_config_object c ON c.id = k.parent_object_id
               JOIN app_config_object v ON v.id = c.parent_object_id
               JOIN app_config_type vt ON vt.id = v.type_id
               WHERE t.code = 'TableColumnKey' AND vt.code = 'ViewNode' AND v.code = ?
                 AND k.code IN ('year', 'yearTo', 'doubtful')""", (MODELS_VIEW,)):
        out.append(f'TableColumnKey {i} {code}')
    return out


def expect(what, got, want):
    if got != want:
        raise Stop(f'{what}: expected {want}, found {got}')


def check_before(conn):
    cols = columns(conn)
    missing = [c for c in DROPPED + DATING if c not in cols]
    if missing:
        raise Stop(f'{TABLE} is not as V0027 left it, missing {missing}')
    expect('models', one(conn, f'SELECT count(*) FROM {TABLE}'), MODELS)
    expect('exact years', count(conn, 'year IS NOT NULL'), EXACT)
    expect('exact years kept as from_earliest = from_latest = year',
           count(conn, 'year IS NOT NULL AND from_earliest = year AND from_latest = year'), EXACT)
    expect('year_to', count(conn, 'year_to IS NOT NULL'), YEAR_TO)
    expect('year_to kept as to_earliest = to_latest = year_to',
           count(conn, 'year_to IS NOT NULL AND to_earliest = year_to AND to_latest = year_to'), YEAR_TO)
    expect('to years without year_to',
           count(conn, 'year_to IS NULL AND (to_earliest IS NOT NULL OR to_latest IS NOT NULL)'), 0)
    expect('empty doubtful', count(conn, 'doubtful IS NULL'), 0)
    expect('not doubtful', count(conn, 'doubtful = 0'), NOT_DOUBTFUL)
    expect('not doubtful = SURE', count(conn, "(doubtful = 0) <> (dating_certainty = 'SURE')"), 0)
    expect('without an exact year', count(conn, 'year IS NULL'), WITHOUT_YEAR)
    expect('without an exact year and not doubtful', count(conn, 'year IS NULL AND doubtful = 0'), 0)
    expect('dating certainties', certainties(conn), CERTAINTIES)
    used = conn.execute(
        """SELECT type, name FROM sqlite_master WHERE type IN ('index', 'view', 'trigger') AND sql IS NOT NULL
           AND (tbl_name = ? OR type = 'view')""", (TABLE,)).fetchall()
    named = [u for u in used
             if re.search(r'\b(year|year_to|doubtful)\b',
                          one(conn, 'SELECT sql FROM sqlite_master WHERE type = ? AND name = ?', u))]
    expect('indexes, views, triggers naming the columns', named, [])
    expect('config rows naming the model\'s year, yearTo or doubtful', leftovers(conn), [])


def drop(conn):
    for c in DROPPED:
        conn.execute(f'ALTER TABLE {TABLE} DROP COLUMN {c}')


def check_after(conn):
    cols = columns(conn)
    expect('dropped columns left', [c for c in DROPPED if c in cols], [])
    expect('dating columns missing', [c for c in DATING if c not in cols], [])
    expect('models after', one(conn, f'SELECT count(*) FROM {TABLE}'), MODELS)
    expect('dating certainties after', certainties(conn), CERTAINTIES)
    expect('exact years after', count(conn, "from_earliest = from_latest AND dating_certainty IN ('SURE', 'PROBABLE')"),
           EXACT)
    expect('to years after', count(conn, 'to_earliest IS NOT NULL AND to_earliest = to_latest'), YEAR_TO)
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
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0028'").fetchone():
        raise Stop('needs V0028')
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
    print(f'  {TABLE}: dropped {", ".join(DROPPED)} ({MODELS:,} models; nothing lost: {EXACT:,} exact years '
          f'and {YEAR_TO:,} to years are in the dating fields, not doubtful = SURE {NOT_DOUBTFUL:,})')
    print(f'{"DRY RUN (nothing written)" if dry else "applied"}: {path}')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv))
    except Stop as e:
        print(f'{VERSION}: {e}', file=sys.stderr)
        sys.exit(2)
