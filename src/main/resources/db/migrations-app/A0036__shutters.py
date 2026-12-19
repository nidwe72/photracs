#!/usr/bin/env python3
"""V0036 Shutters: schema and data (lens model update, phase A4a;
2026-12-17; lenses.md L18.8, L18.18, L18.19; decisions SH, US, SR, USP,
KN, WM).

  python3 V0036__shutters.py <db> [--dry-run]

The user sees nothing yet (the screens come in A4b). One transaction:

 1. Tables as Hibernate exports them for the four shutter entities
    (CREATE ... IF NOT EXISTS, the V0007 way; an existing table must be
    empty and have the intended columns):
    camera_lens_shutter_producer (the role "makes shutters" of a company,
    like the camera and lens producer roles, WM: company, from / to year),
    camera_lens_shutter (producer required, USP; name, from / to year,
    source key), camera_lens_shutter_size (shutter, size, cell thread,
    source key) and camera_lens_shutter_option (lens, size, from / to
    year, certainty NOT NULL DEFAULT 'UNKNOWN' with the Certainty CHECK);
    an index on every parent column and a unique source-key index on
    shutter and size (L16, script only).
 2. A company "unknown" (USP): photo_equipment_company with source key
    `maker:unknown` (like `mount:unknown`, XU), one company name
    "unknown" without years, and the shutter-producer role without years.
 3. It owns one shutter "unknown" (`shutter:unknown`) with one size
    "unknown" (`shutter:unknown:unknown`; key format L18.18; unknown
    values are real rows, KN).
 4. One option row per lens on the mount Shutter (`mount:shutter`, kind
    SHUTTER): 625 rows to the size "unknown", certainty UNKNOWN, years
    empty (SR, USP: no shutter is named today; the export's shutters
    replace "unknown" where known in B4).

The script checks the frozen state first (325 companies, 581 company
names, no company "unknown" or key `maker:unknown`, 11,296 lenses, the
Shutter mount with kind SHUTTER and 625 lenses; V0035 applied) and the
result: 326 companies, 582 names, one shutter producer, shutter and size,
625 options, exactly one per Shutter lens and none on another lens, all
to the size "unknown" with certainty UNKNOWN and empty years; the
indexes; in savepoints that are rolled back, that a shutter without a
producer, a size without a shutter, an option without a lens or size and
an old certainty value are refused, a second shutter with the same key is
refused, and a new option gets UNKNOWN; PRAGMA foreign_key_check and
integrity_check clean. Any difference stops it with nothing written. A
real run is refused when the ledger already holds V0036; the ledger row
is written in the same transaction. No config rows are touched, so
V0019's Db helper is not copied (as V0024, V0027, V0029, V0030). Undo
only by the `_pre_V0036` backups (L18.19, rollback).
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0036'
NAME = 'shutters'

CERTAINTIES = ('SURE', 'PROBABLE', 'GUESSED', 'UNKNOWN')
CERTAINTY_DDL = ("varchar(255) not null default 'UNKNOWN' check ((certainty in ("
                 + ','.join(f"'{c}'" for c in CERTAINTIES) + ')))')

PRODUCER_TABLE = 'camera_lens_shutter_producer'
SHUTTER_TABLE = 'camera_lens_shutter'
SIZE_TABLE = 'camera_lens_shutter_size'
OPTION_TABLE = 'camera_lens_shutter_option'

# name, DDL (as Hibernate exports the entity)
TABLES = [
    (PRODUCER_TABLE, [
        ('id', 'integer'),
        ('company_id', 'bigint not null'),
        ('from_year', 'integer'),
        ('to_year', 'integer'),
    ]),
    (SHUTTER_TABLE, [
        ('id', 'integer'),
        ('producer_id', 'bigint not null'),
        ('name', 'varchar(255)'),
        ('from_year', 'integer'),
        ('to_year', 'integer'),
        ('source_key', 'varchar(255)'),
    ]),
    (SIZE_TABLE, [
        ('id', 'integer'),
        ('shutter_id', 'bigint not null'),
        ('size', 'varchar(255)'),
        ('cell_thread', 'varchar(255)'),
        ('source_key', 'varchar(255)'),
    ]),
    (OPTION_TABLE, [
        ('id', 'integer'),
        ('lens_id', 'bigint not null'),
        ('size_id', 'bigint not null'),
        ('from_year', 'integer'),
        ('to_year', 'integer'),
        ('certainty', CERTAINTY_DDL),
    ]),
]
INDEXES = [  # name, table, column, unique
    ('idx_camera_lens_shutter_producer_company', PRODUCER_TABLE, 'company_id', False),
    ('idx_camera_lens_shutter_producer', SHUTTER_TABLE, 'producer_id', False),
    ('uk_camera_lens_shutter_source_key', SHUTTER_TABLE, 'source_key', True),
    ('idx_camera_lens_shutter_size_shutter', SIZE_TABLE, 'shutter_id', False),
    ('uk_camera_lens_shutter_size_source_key', SIZE_TABLE, 'source_key', True),
    ('idx_camera_lens_shutter_option_lens', OPTION_TABLE, 'lens_id', False),
    ('idx_camera_lens_shutter_option_size', OPTION_TABLE, 'size_id', False),
]

UNKNOWN = 'unknown'
COMPANY_KEY = 'maker:unknown'
SHUTTER_KEY = 'shutter:unknown'
SIZE_KEY = 'shutter:unknown:unknown'
SHUTTER_MOUNT_KEY = 'mount:shutter'

COMPANIES = 325
COMPANY_NAMES = 581
LENSES = 11296
SHUTTER_LENSES = 625


class Stop(Exception):
    pass


def one(conn, sql, args=()):
    return conn.execute(sql, args).fetchone()[0]


def expect(what, got, want):
    if got != want:
        raise Stop(f'{what}: expected {want}, found {got}')


def shutter_mount(conn):
    rows = conn.execute('SELECT id, kind FROM camera_lens_mount WHERE source_key = ?', (SHUTTER_MOUNT_KEY,)).fetchall()
    expect(f'mounts with the key {SHUTTER_MOUNT_KEY}', len(rows), 1)
    expect('kind of the Shutter mount', rows[0][1], 'SHUTTER')
    return rows[0][0]


def check_before(conn, mount_id):
    expect('companies', one(conn, 'SELECT count(*) FROM photo_equipment_company'), COMPANIES)
    expect('company names', one(conn, 'SELECT count(*) FROM company_name'), COMPANY_NAMES)
    expect('companies named "unknown" or keyed maker:unknown', one(conn, """
        SELECT count(*) FROM photo_equipment_company
        WHERE lower(name) = ? OR lower(full_name) = ? OR source_key = ?""", (UNKNOWN, UNKNOWN, COMPANY_KEY)), 0)
    expect('lenses', one(conn, 'SELECT count(*) FROM camera_lens'), LENSES)
    expect('lenses on the Shutter mount', one(conn, 'SELECT count(*) FROM camera_lens WHERE mount_id = ?',
                                              (mount_id,)), SHUTTER_LENSES)
    expect('lenses on another mount of kind SHUTTER', one(conn, """
        SELECT count(*) FROM camera_lens l JOIN camera_lens_mount m ON m.id = l.mount_id
        WHERE m.kind = 'SHUTTER' AND m.id <> ?""", (mount_id,)), 0)


def table_columns(conn, table):
    return [r[1] for r in conn.execute(f'PRAGMA table_info({table})')]


def create_tables(conn, report):
    for table, cols in TABLES:
        have = table_columns(conn, table)
        if have:
            expect(f'columns of the existing {table}', sorted(have), sorted(c for c, _ in cols))
            expect(f'rows in the existing {table}', one(conn, f'SELECT count(*) FROM {table}'), 0)
            report.append(f'{table}: already there (empty)')
        conn.execute(f'CREATE TABLE IF NOT EXISTS {table} ('
                     + ', '.join(f'{c} {d}' for c, d in cols) + ', primary key (id))')
    for name, table, column, unique in INDEXES:
        conn.execute(f'CREATE {"UNIQUE " if unique else ""}INDEX IF NOT EXISTS {name} ON {table} ({column})')


def fill(conn, mount_id):
    company = conn.execute("""INSERT INTO photo_equipment_company (name, full_name, source_key)
                              VALUES (?, ?, ?)""", (UNKNOWN, UNKNOWN, COMPANY_KEY)).lastrowid
    conn.execute('INSERT INTO company_name (company_id, name) VALUES (?, ?)', (company, UNKNOWN))
    producer = conn.execute(f'INSERT INTO {PRODUCER_TABLE} (company_id) VALUES (?)', (company,)).lastrowid
    shutter = conn.execute(f'INSERT INTO {SHUTTER_TABLE} (producer_id, name, source_key) VALUES (?, ?, ?)',
                           (producer, UNKNOWN, SHUTTER_KEY)).lastrowid
    size = conn.execute(f'INSERT INTO {SIZE_TABLE} (shutter_id, size, source_key) VALUES (?, ?, ?)',
                        (shutter, UNKNOWN, SIZE_KEY)).lastrowid
    conn.execute(f"""INSERT INTO {OPTION_TABLE} (lens_id, size_id)
                     SELECT id, ? FROM camera_lens WHERE mount_id = ? ORDER BY id""", (size, mount_id))
    return company, size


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


def check_after(conn, mount_id, company, size):
    expect('companies', one(conn, 'SELECT count(*) FROM photo_equipment_company'), COMPANIES + 1)
    expect('company names', one(conn, 'SELECT count(*) FROM company_name'), COMPANY_NAMES + 1)
    expect('the company "unknown"', conn.execute("""
        SELECT name, full_name, founded_year, closed_year, source_key FROM photo_equipment_company WHERE id = ?""",
        (company,)).fetchone(), (UNKNOWN, UNKNOWN, None, None, COMPANY_KEY))
    expect('names of the company "unknown"', conn.execute(
        'SELECT name, from_year, to_year FROM company_name WHERE company_id = ?', (company,)).fetchall(),
        [(UNKNOWN, None, None)])
    expect('shutter producers', conn.execute(f'SELECT company_id, from_year, to_year FROM {PRODUCER_TABLE}').fetchall(),
           [(company, None, None)])
    expect('shutters', conn.execute(f"""
        SELECT c.source_key, s.name, s.from_year, s.to_year, s.source_key FROM {SHUTTER_TABLE} s
        JOIN {PRODUCER_TABLE} p ON p.id = s.producer_id JOIN photo_equipment_company c ON c.id = p.company_id""")
        .fetchall(), [(COMPANY_KEY, UNKNOWN, None, None, SHUTTER_KEY)])
    expect('sizes', conn.execute(f"""
        SELECT s.source_key, z.id, z.size, z.cell_thread, z.source_key FROM {SIZE_TABLE} z
        JOIN {SHUTTER_TABLE} s ON s.id = z.shutter_id""").fetchall(), [(SHUTTER_KEY, size, UNKNOWN, None, SIZE_KEY)])
    expect('options', one(conn, f'SELECT count(*) FROM {OPTION_TABLE}'), SHUTTER_LENSES)
    expect('Shutter lenses without exactly one option', one(conn, f"""
        SELECT count(*) FROM camera_lens l WHERE l.mount_id = ?
           AND (SELECT count(*) FROM {OPTION_TABLE} o WHERE o.lens_id = l.id) <> 1""", (mount_id,)), 0)
    expect('options on a lens not on the Shutter mount', one(conn, f"""
        SELECT count(*) FROM {OPTION_TABLE} o LEFT JOIN camera_lens l ON l.id = o.lens_id
        WHERE l.mount_id IS NOT ?""", (mount_id,)), 0)
    expect('options not to the size "unknown", not UNKNOWN or with years', one(conn, f"""
        SELECT count(*) FROM {OPTION_TABLE}
        WHERE size_id IS NOT ? OR certainty IS NOT 'UNKNOWN' OR from_year IS NOT NULL OR to_year IS NOT NULL""",
        (size,)), 0)
    expect('lenses', one(conn, 'SELECT count(*) FROM camera_lens'), LENSES)
    for name, table, column, unique in INDEXES:
        row = conn.execute(f"""SELECT l."unique", (SELECT group_concat(name) FROM pragma_index_info(l.name))
                               FROM pragma_index_list(?) l WHERE l.name = ?""", (table, name)).fetchone()
        expect(f'index {name}', row, (1 if unique else 0, column))
    expect('shutter producer without a company refused',
           refused(conn, f'INSERT INTO {PRODUCER_TABLE} (from_year) VALUES (1900)'), True)
    expect('shutter without a producer refused',
           refused(conn, f"INSERT INTO {SHUTTER_TABLE} (name) VALUES ('probe')"), True)
    expect('second shutter with the same key refused',
           refused(conn, f"""INSERT INTO {SHUTTER_TABLE} (producer_id, source_key)
                             SELECT producer_id, source_key FROM {SHUTTER_TABLE} LIMIT 1"""), True)
    expect('size without a shutter refused',
           refused(conn, f"INSERT INTO {SIZE_TABLE} (size) VALUES ('probe')"), True)
    expect('option without a lens refused',
           refused(conn, f'INSERT INTO {OPTION_TABLE} (size_id) VALUES (?)', (size,)), True)
    expect('option without a size refused',
           refused(conn, f'INSERT INTO {OPTION_TABLE} (lens_id) SELECT lens_id FROM {OPTION_TABLE} LIMIT 1'), True)
    expect('old certainty value refused',
           refused(conn, f"""INSERT INTO {OPTION_TABLE} (lens_id, size_id, certainty)
                             SELECT lens_id, size_id, 'CERTAIN' FROM {OPTION_TABLE} LIMIT 1"""), True)
    conn.execute('SAVEPOINT probe')
    try:
        conn.execute(f'INSERT INTO {OPTION_TABLE} (lens_id, size_id) SELECT lens_id, size_id FROM {OPTION_TABLE} LIMIT 1')
        fresh = one(conn, f'SELECT certainty FROM {OPTION_TABLE} WHERE id = last_insert_rowid()')
    finally:
        conn.execute('ROLLBACK TO probe')
        conn.execute('RELEASE probe')
    expect('certainty of a new option', fresh, 'UNKNOWN')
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
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0035'").fetchone():
        raise Stop('needs V0035')
    report = []
    conn.execute('BEGIN')
    try:
        mount_id = shutter_mount(conn)
        check_before(conn, mount_id)
        create_tables(conn, report)
        company, size = fill(conn, mount_id)
        check_after(conn, mount_id, company, size)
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
    print(f'  photo_equipment_company: company "unknown" ({COMPANY_KEY}, id {company}) with one company name '
          f'and the shutter-producer role; {COMPANIES + 1} companies, {COMPANY_NAMES + 1} names')
    print(f'  {SHUTTER_TABLE}: shutter "unknown" ({SHUTTER_KEY}) with size "unknown" ({SIZE_KEY})')
    print(f'  {OPTION_TABLE}: {SHUTTER_LENSES} options, one per lens on the Shutter mount (id {mount_id}), '
          f'certainty UNKNOWN, years empty')
    print(f'{"DRY RUN (nothing written)" if dry else "applied"}: {path}')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv))
    except Stop as e:
        print(f'{VERSION}: {e}', file=sys.stderr)
        sys.exit(2)
