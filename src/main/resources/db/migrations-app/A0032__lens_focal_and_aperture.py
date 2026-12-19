#!/usr/bin/env python3
"""V0032 Focal and aperture on the lens: data and key (lens model update,
phase A3b-1; 2026-12-17; lenses.md L18.4, L18.5, L18.19; decisions KF,
FK, AN, KN, VK, UA, FK2; review 9 mapping, review 11 F7).

  python3 V0032__lens_focal_and_aperture.py <db> [--dry-run]

Focal and aperture move from the model to the lens (KF); the user sees
nothing yet (the screens move in A3b-2, V0033). One transaction:

 1. camera_lens gets focal_min, focal_max, largest_aperture_wide,
    largest_aperture_tele (float, as Hibernate exports a Double) and
    focal_kind (varchar with the CHECK UNIFOCAL, VARIOFOCAL, RANGE,
    UNKNOWN, as on the model; FK) (PRAGMA guard: only when missing; an
    existing one must be as intended and empty).
 2. Every lens gets its model's values (mapping of review 9, AN):
    model focal_min / focal_max -> lens focal_min / focal_max,
    model aperture_min -> largest_aperture_wide, model aperture_max ->
    largest_aperture_tele, focal_kind -> focal_kind. For UNIFOCAL the
    model's focal_max and aperture_max are empty, and so are the lens's
    focal_max and largest_aperture_tele (not copied from the min values).
 3. The lens key (VK, KF, UA, KN, FK2): the VIRTUAL generated column
    focal_key = ifnull(focal_min,-1) (PRAGMA guard on table_xinfo); drop
    uk_camera_lens_model_mount_area (A1a, V0024) and create
    uk_camera_lens_key on (version_id, mount_id, generation_id,
    focal_key, application_area). An empty focal counts as one value
    (SQLite treats NULLs as distinct in a unique index); the generation
    needs no ifnull: every lens has one (A3a-1, A3a-2). Not an index on
    the expression ifnull(focal_min,-1) itself, as first planned: SQLite
    reports an expression column without a name, and Hibernate's schema
    update (ddl-auto=update) then stops the start (decision FK2).

The script checks the frozen state first (11,296 lenses, 7,789 models,
focal kinds of the lenses' models UNIFOCAL 6,793 / VARIOFOCAL 2,767 /
RANGE 847 / UNKNOWN 889, no UNIFOCAL model with a focal_max or
aperture_max, every lens with a version and a generation, no two lenses
on the new key, the old index there; V0031 applied) and the result:
every lens's five values equal its model's by the mapping, the focal
kind counts, the UNIFOCAL lenses with empty focal_max and
largest_aperture_tele, the old index gone and the new one with its
definition, focal_key equal to ifnull(focal_min,-1) on every lens; in
savepoints that are rolled back, that a second lens on the key of a lens with an empty focal and of one with a focal is
refused, that the same lens with another focal is accepted and that a
wrong focal kind is refused; PRAGMA foreign_key_check and
integrity_check clean. Any difference stops it with nothing written. A
real run is refused when the ledger already holds V0032; the ledger row
is written in the same transaction. No config rows are touched, so
V0019's Db helper is not copied (as V0024, V0027, V0029, V0030). Undo
only by the `_pre_V0032` backups (L18.19, rollback).
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0032'
NAME = 'lens_focal_and_aperture'

FOCAL_KINDS = ('UNIFOCAL', 'VARIOFOCAL', 'RANGE', 'UNKNOWN')
FOCAL_KIND_DDL = ('varchar(255) check ((focal_kind in ('
                  + ','.join(f"'{k}'" for k in FOCAL_KINDS) + ')))')

# lens column, DDL, model column it is copied from (review 9, AN)
LENS_COLUMNS = [
    ('focal_kind', FOCAL_KIND_DDL, 'focal_kind'),
    ('focal_min', 'float', 'focal_min'),
    ('focal_max', 'float', 'focal_max'),
    ('largest_aperture_wide', 'float', 'aperture_min'),
    ('largest_aperture_tele', 'float', 'aperture_max'),
]

OLD_KEY = 'uk_camera_lens_model_mount_area'
OLD_KEY_SQL = 'CREATE UNIQUE INDEX uk_camera_lens_model_mount_area ON camera_lens (model_id, mount_id, application_area)'
NEW_KEY = 'uk_camera_lens_key'
NEW_KEY_SQL = ('CREATE UNIQUE INDEX uk_camera_lens_key ON camera_lens '
               '(version_id, mount_id, generation_id, focal_key, application_area)')
NEW_KEY_INFO = [(0, 'version_id'), (1, 'mount_id'), (2, 'generation_id'), (3, 'focal_key'), (4, 'application_area')]
# FK2: a VIRTUAL generated column can be added by ALTER TABLE (a STORED one cannot)
FOCAL_KEY = 'focal_key'
FOCAL_KEY_DDL = 'float GENERATED ALWAYS AS (ifnull(focal_min,-1)) VIRTUAL'

LENSES = 11296
MODELS = 7789
KINDS = {'UNIFOCAL': 6793, 'VARIOFOCAL': 2767, 'RANGE': 847, 'UNKNOWN': 889}

KEY = 'version_id, mount_id, generation_id, focal_key = ifnull(focal_min,-1), application_area'


class Stop(Exception):
    pass


def one(conn, sql, args=()):
    return conn.execute(sql, args).fetchone()[0]


def expect(what, got, want):
    if got != want:
        raise Stop(f'{what}: expected {want}, found {got}')


def kinds_of(conn, sql):
    return {k: n for k, n in conn.execute(sql)}


def check_before(conn):
    expect('lenses', one(conn, 'SELECT count(*) FROM camera_lens'), LENSES)
    expect('models', one(conn, 'SELECT count(*) FROM camera_lens_model'), MODELS)
    expect('focal kinds of the lenses\' models', kinds_of(conn, """
        SELECT m.focal_kind, count(*) FROM camera_lens l JOIN camera_lens_model m ON m.id = l.model_id
        GROUP BY m.focal_kind"""), KINDS)
    expect('UNIFOCAL models with a focal_max or aperture_max', one(conn, """
        SELECT count(*) FROM camera_lens_model
        WHERE focal_kind = 'UNIFOCAL' AND (focal_max IS NOT NULL OR aperture_max IS NOT NULL)"""), 0)
    expect('lenses without a version, generation or mount', one(conn, """
        SELECT count(*) FROM camera_lens WHERE version_id IS NULL OR generation_id IS NULL OR mount_id IS NULL"""), 0)
    expect('lenses whose version belongs to another model', one(conn, """
        SELECT count(*) FROM camera_lens l LEFT JOIN camera_lens_version v ON v.id = l.version_id
        WHERE v.model_id IS NOT l.model_id"""), 0)
    expect('pairs of lenses on the new key (from the models\' focal_min)', one(conn, """
        SELECT count(*) FROM (SELECT 1 FROM camera_lens l JOIN camera_lens_model m ON m.id = l.model_id
                              GROUP BY l.version_id, l.mount_id, l.generation_id, ifnull(m.focal_min, -1),
                                       l.application_area
                              HAVING count(*) > 1)"""), 0)
    expect(f'index {OLD_KEY}', one(conn, "SELECT sql FROM sqlite_master WHERE type = 'index' AND name = ?",
                                   (OLD_KEY,)), OLD_KEY_SQL)
    expect(f'index {NEW_KEY} already there',
           one(conn, "SELECT count(*) FROM sqlite_master WHERE type = 'index' AND name = ?", (NEW_KEY,)), 0)


def add_columns(conn, report):
    have = {r[1]: r for r in conn.execute('PRAGMA table_info(camera_lens)')}
    for name, ddl, _ in LENS_COLUMNS:
        if name in have:
            col = have[name]
            if col[2].lower() != ddl.split(' ')[0] or col[3] != 0 or col[4] is not None:
                raise Stop(f'camera_lens.{name} exists but is not as intended: {col}')
            expect(f'lenses with a value in the existing camera_lens.{name}',
                   one(conn, f'SELECT count(*) FROM camera_lens WHERE {name} IS NOT NULL'), 0)
            report.append(f'camera_lens.{name}: already there (empty)')
            continue
        conn.execute(f'ALTER TABLE camera_lens ADD COLUMN {name} {ddl}')
    xinfo = {r[1]: r for r in conn.execute('PRAGMA table_xinfo(camera_lens)')}
    if FOCAL_KEY in xinfo:
        # hidden 2 = a VIRTUAL generated column
        if xinfo[FOCAL_KEY][2].lower() != 'float' or xinfo[FOCAL_KEY][6] != 2:
            raise Stop(f'camera_lens.{FOCAL_KEY} exists but is not as intended: {xinfo[FOCAL_KEY]}')
        report.append(f'camera_lens.{FOCAL_KEY}: already there')
    else:
        conn.execute(f'ALTER TABLE camera_lens ADD COLUMN {FOCAL_KEY} {FOCAL_KEY_DDL}')


def fill(conn):
    conn.execute('UPDATE camera_lens SET '
                 + ', '.join(f'{lens} = (SELECT m.{model} FROM camera_lens_model m WHERE m.id = camera_lens.model_id)'
                             for lens, _, model in LENS_COLUMNS))
    conn.execute(f'DROP INDEX {OLD_KEY}')
    conn.execute(NEW_KEY_SQL)


def refused(conn, sql, args=()):
    conn.execute('SAVEPOINT probe')
    try:
        conn.execute(sql, args)
        return False
    except sqlite3.IntegrityError:
        return True
    finally:
        conn.execute('ROLLBACK TO probe')
        conn.execute('RELEASE probe')


def copy_of(lens_id, focal='focal_min'):
    """A second lens on the key of lens <lens_id>, with the given focal expression."""
    return (f"""INSERT INTO camera_lens (model_id, mount_id, version_id, generation_id, application_area, focal_min)
                SELECT model_id, mount_id, version_id, generation_id, application_area, {focal}
                FROM camera_lens WHERE id = {lens_id}""")


def check_after(conn):
    expect('lenses', one(conn, 'SELECT count(*) FROM camera_lens'), LENSES)
    expect('lenses whose values differ from their model\'s (mapping)', one(conn, """
        SELECT count(*) FROM camera_lens l JOIN camera_lens_model m ON m.id = l.model_id
        WHERE l.focal_kind IS NOT m.focal_kind OR l.focal_min IS NOT m.focal_min OR l.focal_max IS NOT m.focal_max
           OR l.largest_aperture_wide IS NOT m.aperture_min OR l.largest_aperture_tele IS NOT m.aperture_max"""), 0)
    expect('focal kinds of the lenses', kinds_of(conn, """
        SELECT focal_kind, count(*) FROM camera_lens GROUP BY focal_kind"""), KINDS)
    expect('UNIFOCAL lenses with a focal_max or largest_aperture_tele', one(conn, """
        SELECT count(*) FROM camera_lens
        WHERE focal_kind = 'UNIFOCAL' AND (focal_max IS NOT NULL OR largest_aperture_tele IS NOT NULL)"""), 0)
    expect(f'index {OLD_KEY} gone',
           one(conn, "SELECT count(*) FROM sqlite_master WHERE type = 'index' AND name = ?", (OLD_KEY,)), 0)
    expect(f'index {NEW_KEY}', one(conn, "SELECT sql FROM sqlite_master WHERE type = 'index' AND name = ?",
                                   (NEW_KEY,)), NEW_KEY_SQL)
    expect(f'columns of {NEW_KEY}',
           [(r[0], r[1]) for r in conn.execute('SELECT seqno, name FROM pragma_index_info(?) ORDER BY seqno',
                                               (NEW_KEY,))], NEW_KEY_INFO)
    expect(f'{FOCAL_KEY} = ifnull(focal_min,-1) on every lens', one(conn, f"""
        SELECT count(*) FROM camera_lens WHERE {FOCAL_KEY} IS NOT ifnull(focal_min, -1)"""), 0)
    expect(f'{FOCAL_KEY} a VIRTUAL generated column', [tuple(r) for r in conn.execute(
        "SELECT type, hidden FROM pragma_table_xinfo('camera_lens') WHERE name = ?", (FOCAL_KEY,))], [('float', 2)])
    expect(f'{NEW_KEY} unique',
           one(conn, 'SELECT "unique" FROM pragma_index_list(\'camera_lens\') WHERE name = ?', (NEW_KEY,)), 1)
    no_focal = one(conn, 'SELECT min(id) FROM camera_lens WHERE focal_min IS NULL')
    with_focal = one(conn, 'SELECT min(id) FROM camera_lens WHERE focal_min IS NOT NULL')
    expect('a second lens on the key of a lens with an empty focal refused', refused(conn, copy_of(no_focal)), True)
    expect('a second lens on the key of a lens with a focal refused', refused(conn, copy_of(with_focal)), True)
    expect('the same lens with another focal accepted',
           refused(conn, copy_of(with_focal, 'focal_min + 1000')), False)
    expect('the lens with an empty focal and a focal accepted', refused(conn, copy_of(no_focal, '1')), False)
    expect('a wrong focal kind refused',
           refused(conn, "UPDATE camera_lens SET focal_kind = 'ZOOM' WHERE id = ?", (with_focal,)), True)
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
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0031'").fetchone():
        raise Stop('needs V0031')
    report = []
    conn.execute('BEGIN')
    try:
        check_before(conn)
        add_columns(conn, report)
        fill(conn)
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
    for line in report:
        print(f'  {line}')
    print(f'  camera_lens: {LENSES:,} lenses got their model\'s focal kind, focal and largest apertures '
          f'({", ".join(f"{k} {n:,}" for k, n in KINDS.items())})')
    print(f'  {OLD_KEY} dropped; {NEW_KEY} on ({KEY})')
    print(f'{"DRY RUN (nothing written)" if dry else "applied"}: {path}')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv))
    except Stop as e:
        print(f'{VERSION}: {e}', file=sys.stderr)
        sys.exit(2)
