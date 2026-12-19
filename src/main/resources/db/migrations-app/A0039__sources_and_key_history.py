#!/usr/bin/env python3
"""V0039 Sources and the source key history: schema only (lens model
update, phase B0; 2026-12-17; lenses.md L18.13, L18.18, L18.19 B0,
L18.32; decisions ND, SK, RP, review 9 F7).

  python3 V0039__sources_and_key_history.py <db> [--dry-run]

The user sees nothing (no screen, no menu entry). One transaction, no rows:

 1. `source` (decision ND, SK; review 9: the `Source` entity is built in
    B0 without claims, so that B5's market prices and later phases can
    link to it): title, author, link, kind (the eight source kinds of SK,
    CHECK; nullable, a source of unknown kind stays empty), source key
    (`source:<id>` or `url:<URL>`, one Source per URL, L18.13; unique).
    Text columns are varchar(1000): the pilot export has links of 229 and
    keys of 233 characters.
 2. `source_key_history` (decision RP, round 119): one row for every
    source key an import changes or retires: record type (LENS, VERSION,
    MODEL; CHECK), record id, old key, new key (empty when the key is
    retired, e.g. a model deleted by a merge, MV), the phase (`B3` …) and
    when. Lens and version keep only their current key in `source_key`; a
    later import looks old knowhowAi keys up here (index on `old_key`).

CREATE ... IF NOT EXISTS (the V0007 way; an existing table must be empty
and have the intended columns), indexes by name. The script checks before
(V0038 applied) and after (the columns, the indexes; in rolled-back
savepoints: an unknown source kind, a duplicate source key, a history row
without record type, record id, old key or phase, and an unknown record
type are refused; a source without kind and a history row without new key
are accepted; PRAGMA foreign_key_check and integrity_check clean). Any
difference stops it with nothing written. A real run is refused when the
ledger already holds V0039; the ledger row is written in the same
transaction. No config rows are touched, so V0019's Db helper is not
copied (as V0030, V0036). Undo only by the `_pre_V0039` backups.
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0039'
NAME = 'sources_and_key_history'

SOURCE_KINDS = ('BOOK', 'ALMANAC', 'CATALOGUE', 'DEALER', 'EXHIBITION', 'WEBSITE', 'DATABASE',
                'OWN_OBSERVATION')
RECORD_TYPES = ('LENS', 'VERSION', 'MODEL')

SOURCE_TABLE = 'source'
HISTORY_TABLE = 'source_key_history'


def check_list(column, values, not_null=False):
    return (f"varchar(255){' not null' if not_null else ''} check (({column} in ("
            + ','.join(f"'{v}'" for v in values) + ')))')


TABLES = [  # name, [(column, DDL as Hibernate exports the entity)]
    (SOURCE_TABLE, [
        ('id', 'integer'),
        ('title', 'varchar(1000)'),
        ('author', 'varchar(1000)'),
        ('link', 'varchar(1000)'),
        ('kind', check_list('kind', SOURCE_KINDS)),
        ('source_key', 'varchar(1000)'),
    ]),
    (HISTORY_TABLE, [
        ('id', 'integer'),
        ('record_type', check_list('record_type', RECORD_TYPES, not_null=True)),
        ('record_id', 'bigint not null'),
        ('old_key', 'varchar(1000) not null'),
        ('new_key', 'varchar(1000)'),
        ('phase', 'varchar(255) not null'),
        ('changed_at', 'varchar(255)'),
    ]),
]
INDEXES = [  # name, table, columns, unique
    ('uk_source_source_key', SOURCE_TABLE, 'source_key', True),
    ('idx_source_key_history_old_key', HISTORY_TABLE, 'old_key', False),
    ('idx_source_key_history_record', HISTORY_TABLE, 'record_type,record_id', False),
]


class Stop(Exception):
    pass


def one(conn, sql, args=()):
    return conn.execute(sql, args).fetchone()[0]


def expect(what, got, want):
    if got != want:
        raise Stop(f'{what}: expected {want}, found {got}')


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
    for name, table, columns, unique in INDEXES:
        conn.execute(f'CREATE {"UNIQUE " if unique else ""}INDEX IF NOT EXISTS {name} ON {table} ({columns})')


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


def check_after(conn):
    for table, cols in TABLES:
        expect(f'columns of {table}', table_columns(conn, table), [c for c, _ in cols])
        expect(f'rows in {table}', one(conn, f'SELECT count(*) FROM {table}'), 0)
    for name, table, columns, unique in INDEXES:
        row = conn.execute(f"""SELECT l."unique", (SELECT group_concat(name) FROM pragma_index_info(l.name))
                               FROM pragma_index_list(?) l WHERE l.name = ?""", (table, name)).fetchone()
        expect(f'index {name}', row, (1 if unique else 0, columns))
    src = f'INSERT INTO {SOURCE_TABLE} (title, link, kind, source_key) VALUES (?, ?, ?, ?)'
    expect('unknown source kind refused', refused(conn, src, ('t', 'l', 'PATENT', 'url:x')), True)
    expect('source without kind accepted', refused(conn, src, ('t', 'l', None, 'url:x')), False)
    conn.execute('SAVEPOINT probe')
    try:
        conn.execute(src, ('t', 'l', 'WEBSITE', 'url:x'))
        dup = refused(conn, src, ('t2', 'l2', 'BOOK', 'url:x'))
    finally:
        conn.execute('ROLLBACK TO probe')
        conn.execute('RELEASE probe')
    expect('second source with the same key refused', dup, True)
    hist = f'INSERT INTO {HISTORY_TABLE} (record_type, record_id, old_key, new_key, phase) VALUES (?, ?, ?, ?, ?)'
    expect('history row without record type refused', refused(conn, hist, (None, 1, 'a', 'b', 'B3')), True)
    expect('history row with an unknown record type refused', refused(conn, hist, ('MOUNT', 1, 'a', 'b', 'B3')), True)
    expect('history row without record id refused', refused(conn, hist, ('LENS', None, 'a', 'b', 'B3')), True)
    expect('history row without old key refused', refused(conn, hist, ('LENS', 1, None, 'b', 'B3')), True)
    expect('history row without phase refused', refused(conn, hist, ('LENS', 1, 'a', 'b', None)), True)
    expect('history row of a retired key (no new key) accepted', refused(conn, hist, ('MODEL', 1, 'a', None, 'B3')),
           False)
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
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0038'").fetchone():
        raise Stop('needs V0038')
    report = []
    conn.execute('BEGIN')
    try:
        create_tables(conn, report)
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
    print(f'  {SOURCE_TABLE}: created, empty (kinds {", ".join(SOURCE_KINDS)})')
    print(f'  {HISTORY_TABLE}: created, empty (record types {", ".join(RECORD_TYPES)})')
    print(f'{"DRY RUN (nothing written)" if dry else "applied"}: {path}')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv))
    except Stop as e:
        print(f'{VERSION}: {e}', file=sys.stderr)
        sys.exit(2)
