#!/usr/bin/env python3
"""V0038 The lens key columns become NOT NULL in the database (lens model
update, review fixes after track A; 2026-12-17; lenses.md L18.19, review
finding F2).

  python3 V0038__lens_key_not_null.py <db> [--dry-run]

CameraLens declares version and generation as required
(@JoinColumn(nullable = false), A3a-2) and the forms make focal kind
mandatory (A3b-2), but V0030 / V0032 added camera_lens.version_id,
generation_id and focal_kind as plain nullable columns. A row written
outside Hibernate (an import script, a hand fix) could leave one empty;
SQLite treats NULLs as distinct in uk_camera_lens_key, so duplicates would
get past the key. SQLite cannot add NOT NULL to a column, so the table is
rebuilt. One transaction:

 1. Checks the state as V0037 left it: camera_lens has exactly the DDL of
    V0032 (columns, CHECKs, defaults, the VIRTUAL generated focal_key) and
    its five indexes; 11,296 lenses; 0 NULLs in version_id, generation_id
    and focal_kind.
 2. Copies the rows to a scratch table, drops camera_lens (and with it its
    indexes), creates it again with the same DDL plus NOT NULL on the three
    columns, copies the rows back (every column but the generated
    focal_key, ids kept), drops the scratch table and creates the five
    indexes with their stored SQL (idx_camera_lens_mount,
    uk_camera_lens_source_key, idx_camera_lens_version,
    idx_camera_lens_generation, uk_camera_lens_key on the generated
    focal_key, FK2). No table has a foreign key to camera_lens and
    camera_lens has none itself (checked), and no view or trigger names it.
 3. Checks the result: the new DDL, the three columns NOT NULL, the other
    columns unchanged (PRAGMA table_xinfo), the five indexes with the same
    SQL, the same count and the same md5 over all rows (focal_key
    included); in savepoints that are rolled back an empty version,
    generation and focal kind are refused, as is a wrong focal kind and a
    second lens on the key of a lens; PRAGMA foreign_key_check and
    integrity_check clean.

Any difference stops it with nothing written. A real run is refused when
the ledger already holds V0038; the ledger row is written in the same
transaction. No config rows are touched, so V0019's Db helper is not
copied (as V0029, V0030, V0032). Undo only by the `_pre_V0038` backups
(L18.19, rollback).
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0038'
NAME = 'lens_key_not_null'

TABLE = 'camera_lens'
SCRATCH = 'camera_lens_v0038_copy'
LENSES = 11296
NOT_NULL = ('version_id', 'generation_id', 'focal_kind')

OLD_DDL = (
    "CREATE TABLE camera_lens (id integer, from_year integer, to_year integer, mount_id bigint, "
    "source_key varchar(255), application_area varchar(255) not null default 'CAMERA' check "
    "((application_area in ('CAMERA','ENLARGER','CINE','PROJECTION'))), mount_certainty varchar(255) not null "
    "default 'UNKNOWN' check ((mount_certainty in ('SURE','PROBABLE','GUESSED','UNKNOWN'))), version_id bigint, "
    "generation_id bigint, name_addition varchar(255), focal_kind varchar(255) check ((focal_kind in "
    "('UNIFOCAL','VARIOFOCAL','RANGE','UNKNOWN'))), focal_min float, focal_max float, largest_aperture_wide float, "
    "largest_aperture_tele float, focal_key float GENERATED ALWAYS AS (ifnull(focal_min,-1)) VIRTUAL, "
    "primary key (id))")
NEW_DDL = (OLD_DDL
           .replace('version_id bigint,', 'version_id bigint not null,')
           .replace('generation_id bigint,', 'generation_id bigint not null,')
           .replace('focal_kind varchar(255) check', 'focal_kind varchar(255) not null check'))

INDEXES = {
    'idx_camera_lens_mount': 'CREATE INDEX idx_camera_lens_mount on camera_lens (mount_id)',
    'uk_camera_lens_source_key': 'CREATE UNIQUE INDEX uk_camera_lens_source_key on camera_lens (source_key)',
    'idx_camera_lens_version': 'CREATE INDEX idx_camera_lens_version ON camera_lens (version_id)',
    'idx_camera_lens_generation': 'CREATE INDEX idx_camera_lens_generation ON camera_lens (generation_id)',
    'uk_camera_lens_key': ('CREATE UNIQUE INDEX uk_camera_lens_key ON camera_lens '
                           '(version_id, mount_id, generation_id, focal_key, application_area)'),
}

# every stored column, in table order (focal_key is generated)
COLUMNS = ('id', 'from_year', 'to_year', 'mount_id', 'source_key', 'application_area', 'mount_certainty',
           'version_id', 'generation_id', 'name_addition', 'focal_kind', 'focal_min', 'focal_max',
           'largest_aperture_wide', 'largest_aperture_tele')
ALL = COLUMNS + ('focal_key',)


class Stop(Exception):
    pass


def one(conn, sql, args=()):
    return conn.execute(sql, args).fetchone()[0]


def expect(what, got, want):
    if got != want:
        raise Stop(f'{what}: expected {want}, found {got}')


def ddl(conn):
    return one(conn, "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (TABLE,))


def indexes(conn):
    return dict(conn.execute("SELECT name, sql FROM sqlite_master WHERE type = 'index' AND tbl_name = ?",
                             (TABLE,)).fetchall())


def xinfo(conn):
    return [tuple(r) for r in conn.execute(f"SELECT cid, name, type, \"notnull\", dflt_value, pk, hidden "
                                           f"FROM pragma_table_xinfo('{TABLE}')")]


def digest(conn):
    """count and md5 over every row (all columns, focal_key included), by id."""
    h = hashlib.md5()
    n = 0
    for row in conn.execute(f'SELECT {", ".join(ALL)} FROM {TABLE} ORDER BY id'):
        h.update(repr(tuple(row)).encode())
        n += 1
    return n, h.hexdigest()


def references(conn):
    """Foreign keys to or from camera_lens, views and triggers naming it."""
    out = []
    for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"):
        for fk in conn.execute(f"SELECT \"table\" FROM pragma_foreign_key_list('{name}')"):
            if name == TABLE or fk[0] == TABLE:
                out.append(f'foreign key {name} -> {fk[0]}')
    for t, name in conn.execute("SELECT type, name FROM sqlite_master WHERE type IN ('view', 'trigger') "
                                "AND (tbl_name = ? OR sql LIKE '%camera_lens %' OR sql LIKE '%camera_lens(%')",
                                (TABLE,)):
        out.append(f'{t} {name}')
    return out


def check_before(conn):
    expect(f'DDL of {TABLE} (as V0032 left it)', ddl(conn), OLD_DDL)
    expect(f'indexes of {TABLE}', indexes(conn), INDEXES)
    expect('lenses', one(conn, f'SELECT count(*) FROM {TABLE}'), LENSES)
    for c in NOT_NULL:
        expect(f'lenses with an empty {c}', one(conn, f'SELECT count(*) FROM {TABLE} WHERE {c} IS NULL'), 0)
    expect('foreign keys, views and triggers on camera_lens', references(conn), [])
    expect(f'scratch table {SCRATCH}',
           one(conn, "SELECT count(*) FROM sqlite_master WHERE name = ?", (SCRATCH,)), 0)


def rebuild(conn):
    cols = ', '.join(COLUMNS)
    conn.execute(f'CREATE TABLE {SCRATCH} AS SELECT {cols} FROM {TABLE}')
    conn.execute(f'DROP TABLE {TABLE}')
    conn.execute(NEW_DDL)
    conn.execute(f'INSERT INTO {TABLE} ({cols}) SELECT {cols} FROM {SCRATCH} ORDER BY id')
    conn.execute(f'DROP TABLE {SCRATCH}')
    for sql in INDEXES.values():
        conn.execute(sql)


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


def copy_of(lens_id, **override):
    """A second lens like lens <lens_id> (no source key), with some columns replaced by SQL expressions."""
    cols = [c for c in COLUMNS if c not in ('id', 'source_key')]
    return (f'INSERT INTO {TABLE} ({", ".join(cols)}) SELECT {", ".join(override.get(c, c) for c in cols)} '
            f'FROM {TABLE} WHERE id = {lens_id}')


def check_after(conn, before_xinfo, before_digest):
    expect(f'DDL of {TABLE}', ddl(conn), NEW_DDL)
    want = [r[:3] + ((1,) if r[1] in NOT_NULL else (r[3],)) + r[4:] for r in before_xinfo]
    expect(f'columns of {TABLE}', xinfo(conn), want)
    expect(f'indexes of {TABLE}', indexes(conn), INDEXES)
    expect('uk_camera_lens_key columns', [r[0] for r in conn.execute(
        "SELECT name FROM pragma_index_info('uk_camera_lens_key') ORDER BY seqno")],
        ['version_id', 'mount_id', 'generation_id', 'focal_key', 'application_area'])
    expect('count and md5 of the rows', digest(conn), before_digest)
    expect(f'scratch table {SCRATCH} gone',
           one(conn, "SELECT count(*) FROM sqlite_master WHERE name = ?", (SCRATCH,)), 0)
    lens = one(conn, f'SELECT min(id) FROM {TABLE}')
    distinct = "coalesce(focal_min, 0) + 1000"   # another focal: off the lens's key
    for c in NOT_NULL:
        expect(f'a lens with an empty {c} refused',
               refused(conn, copy_of(lens, **{c: 'NULL', 'focal_min': distinct})), True)
    expect('a wrong focal kind refused',
           refused(conn, f"UPDATE {TABLE} SET focal_kind = 'ZOOM' WHERE id = ?", (lens,)), True)
    expect('a second lens on the key of a lens refused', refused(conn, copy_of(lens)), True)
    expect('the same lens with another focal accepted',
           refused(conn, copy_of(lens, focal_min=distinct)), False)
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
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0037'").fetchone():
        raise Stop('needs V0037')
    conn.execute('BEGIN')
    try:
        check_before(conn)
        before_xinfo, before_digest = xinfo(conn), digest(conn)
        rebuild(conn)
        check_after(conn, before_xinfo, before_digest)
        if dry:
            conn.execute('ROLLBACK')
        else:
            with open(os.path.abspath(__file__), 'rb') as f:
                sha = hashlib.sha256(f.read()).hexdigest()
            conn.execute('INSERT INTO db_migration(version, name, sha256, applied_at) VALUES (?, ?, ?, ?)',
                         (VERSION, NAME, sha, datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')))
            conn.execute('COMMIT')
    except BaseException:
        conn.execute('ROLLBACK')
        raise
    print(f'  {TABLE}: rebuilt with {", ".join(NOT_NULL)} NOT NULL; {before_digest[0]:,} lenses, '
          f'md5 {before_digest[1]} unchanged; {len(INDEXES)} indexes kept (uk_camera_lens_key on focal_key)')
    print(f'{"DRY RUN (nothing written)" if dry else "applied"}: {path}')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv))
    except Stop as e:
        print(f'{VERSION}: {e}', file=sys.stderr)
        sys.exit(2)
