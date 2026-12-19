#!/usr/bin/env python3
"""V0030 Versions and generations: schema and data (lens model update,
phase A3a-1; 2026-12-17; lenses.md L18.5, L18.6, L18.12, L18.18, L18.19;
decisions VK, VA, KN, YL, VY, VN, VNO, LV, MDT, XU, XM).

  python3 V0030__versions_and_generations.py <db> [--dry-run]

A lens becomes model -> version -> lens on mount + generation. The user
sees nothing yet (the screens come in A3a-2). One transaction:

 1. Tables as Hibernate exports them for CameraLensVersion and
    CameraLensMountGeneration (CREATE ... IF NOT EXISTS, the V0007 way;
    an existing table must be empty and have the intended columns):
    camera_lens_version (model, optional name VN, optional note VNO, the
    eight dating columns of the model, MDT, with the same NOT NULL /
    defaults / CHECK as V0027, source key) and
    camera_lens_mount_generation (mount, name, from / to year, source
    key); an index on the parent column and a unique source-key index
    on each (L16, script only).
 2. camera_lens gets version_id, generation_id and name_addition
    (PRAGMA guard: only when missing; an existing one must be as
    intended) and an index on version_id and on generation_id.
 3. One version per model: source key `<model key>/v1`, name, note and
    dating fields empty (VN, VY: the model dating stays the one to edit;
    circa / ongoing false, certainty UNKNOWN by the column defaults).
 4. One generation "unknown" per mount: source key `<mount id>#unknown`,
    the mount id taken from the mount's source key `mount:<id>` (every
    mount has one after A1a, XM / XU; the Unknown mount gives
    `unknown#unknown`).
 5. Every lens -> the version of its model and the unknown generation of
    its mount. The lens keeps model_id (LV: dropped in A3c-2).

The script checks the frozen state first (7,789 models with distinct
`lens:` keys, 125 mounts with distinct `mount:` keys, 11,296 lenses all
with a model and a mount; V0029 applied) and the result: 7,789 versions,
one per model, key = model key + /v1, every name, note and dating field
empty; 125 generations, one per mount, all "unknown"; 0 lenses without a
version or generation, 0 whose version belongs to another model or whose
generation belongs to another mount, model_id unchanged; in savepoints
that are rolled back, that a version without a model and an old
certainty value are refused and a new version row gets UNKNOWN / false /
false; PRAGMA foreign_key_check and integrity_check clean. Any difference
stops it with nothing written. A real run is refused when the ledger
already holds V0030; the ledger row is written in the same transaction.
No config rows are touched, so V0019's Db helper is not copied (as V0024,
V0027, V0029). Undo only by the `_pre_V0030` backups (L18.19, rollback).
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0030'
NAME = 'versions_and_generations'

CERTAINTIES = ('SURE', 'PROBABLE', 'GUESSED', 'UNKNOWN')
CERTAINTY_DDL = ("varchar(255) not null default 'UNKNOWN' check ((dating_certainty in ("
                 + ','.join(f"'{c}'" for c in CERTAINTIES) + ')))')

VERSION_TABLE = 'camera_lens_version'
GENERATION_TABLE = 'camera_lens_mount_generation'

# name, DDL (as Hibernate exports the entity; dating columns as V0027 on the model)
VERSION_COLUMNS = [
    ('id', 'integer'),
    ('model_id', 'bigint not null'),
    ('name', 'varchar(255)'),
    ('note', 'varchar(1000)'),
    ('from_earliest', 'integer'),
    ('from_latest', 'integer'),
    ('from_circa', 'boolean not null default 0'),
    ('to_earliest', 'integer'),
    ('to_latest', 'integer'),
    ('to_ongoing', 'boolean not null default 0'),
    ('dating_certainty', CERTAINTY_DDL),
    ('dating_reason', 'varchar(255)'),
    ('source_key', 'varchar(255)'),
]
GENERATION_COLUMNS = [
    ('id', 'integer'),
    ('mount_id', 'bigint not null'),
    ('name', 'varchar(255)'),
    ('from_year', 'integer'),
    ('to_year', 'integer'),
    ('source_key', 'varchar(255)'),
]
INDEXES = [  # name, table, columns, unique
    ('idx_camera_lens_version_model', VERSION_TABLE, 'model_id', False),
    ('uk_camera_lens_version_source_key', VERSION_TABLE, 'source_key', True),
    ('idx_camera_lens_mount_generation_mount', GENERATION_TABLE, 'mount_id', False),
    ('uk_camera_lens_mount_generation_source_key', GENERATION_TABLE, 'source_key', True),
    ('idx_camera_lens_version', 'camera_lens', 'version_id', False),
    ('idx_camera_lens_generation', 'camera_lens', 'generation_id', False),
]
# new lens columns: name, DDL, notnull, default as in PRAGMA table_info
LENS_COLUMNS = [
    ('version_id', 'bigint', 0, None),
    ('generation_id', 'bigint', 0, None),
    ('name_addition', 'varchar(255)', 0, None),
]

UNKNOWN_GENERATION = 'unknown'
MODELS = 7789
MOUNTS = 125
LENSES = 11296


class Stop(Exception):
    pass


def one(conn, sql, args=()):
    return conn.execute(sql, args).fetchone()[0]


def expect(what, got, want):
    if got != want:
        raise Stop(f'{what}: expected {want}, found {got}')


def check_before(conn):
    expect('models', one(conn, 'SELECT count(*) FROM camera_lens_model'), MODELS)
    expect('models with a distinct lens: key',
           one(conn, "SELECT count(DISTINCT source_key) FROM camera_lens_model WHERE source_key LIKE 'lens:_%'"),
           MODELS)
    expect('mounts', one(conn, 'SELECT count(*) FROM camera_lens_mount'), MOUNTS)
    expect('mounts with a distinct mount: key',
           one(conn, "SELECT count(DISTINCT source_key) FROM camera_lens_mount WHERE source_key LIKE 'mount:_%'"),
           MOUNTS)
    expect('lenses', one(conn, 'SELECT count(*) FROM camera_lens'), LENSES)
    expect('lenses without a mount', one(conn, 'SELECT count(*) FROM camera_lens WHERE mount_id IS NULL'), 0)
    expect('lenses whose model or mount is missing', one(conn, """
        SELECT count(*) FROM camera_lens l WHERE NOT EXISTS (SELECT 1 FROM camera_lens_model m WHERE m.id = l.model_id)
           OR NOT EXISTS (SELECT 1 FROM camera_lens_mount t WHERE t.id = l.mount_id)"""), 0)


def table_columns(conn, table):
    return [r[1] for r in conn.execute(f'PRAGMA table_info({table})')]


def create_tables(conn, report):
    for table, cols in ((VERSION_TABLE, VERSION_COLUMNS), (GENERATION_TABLE, GENERATION_COLUMNS)):
        have = table_columns(conn, table)
        if have:
            expect(f'columns of the existing {table}', sorted(have), sorted(c for c, _ in cols))
            expect(f'rows in the existing {table}', one(conn, f'SELECT count(*) FROM {table}'), 0)
            report.append(f'{table}: already there (empty)')
        conn.execute(f'CREATE TABLE IF NOT EXISTS {table} ('
                     + ', '.join(f'{c} {d}' for c, d in cols) + ', primary key (id))')
    have = {r[1]: r for r in conn.execute('PRAGMA table_info(camera_lens)')}
    for name, ddl, notnull, default in LENS_COLUMNS:
        if name in have:
            col = have[name]
            if col[2].lower() != ddl or col[3] != notnull or col[4] != default:
                raise Stop(f'camera_lens.{name} exists but is not as intended: {col}')
            report.append(f'camera_lens.{name}: already there')
            continue
        conn.execute(f'ALTER TABLE camera_lens ADD COLUMN {name} {ddl}')
    expect('lenses with a version, generation or name addition already', one(conn, """
        SELECT count(*) FROM camera_lens
        WHERE version_id IS NOT NULL OR generation_id IS NOT NULL OR name_addition IS NOT NULL"""), 0)
    for name, table, column, unique in INDEXES:
        conn.execute(f'CREATE {"UNIQUE " if unique else ""}INDEX IF NOT EXISTS {name} ON {table} ({column})')


def fill(conn):
    conn.execute(f"""INSERT INTO {VERSION_TABLE} (model_id, source_key)
                     SELECT id, source_key || '/v1' FROM camera_lens_model ORDER BY id""")
    conn.execute(f"""INSERT INTO {GENERATION_TABLE} (mount_id, name, source_key)
                     SELECT id, ?, substr(source_key, length('mount:') + 1) || '#' || ?
                     FROM camera_lens_mount ORDER BY id""", (UNKNOWN_GENERATION, UNKNOWN_GENERATION))
    conn.execute(f"""UPDATE camera_lens SET
                       version_id = (SELECT v.id FROM {VERSION_TABLE} v WHERE v.model_id = camera_lens.model_id),
                       generation_id = (SELECT g.id FROM {GENERATION_TABLE} g WHERE g.mount_id = camera_lens.mount_id)""")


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


def check_after(conn, model_sum):
    expect('versions', one(conn, f'SELECT count(*) FROM {VERSION_TABLE}'), MODELS)
    expect('models without exactly one version', one(conn, f"""
        SELECT count(*) FROM camera_lens_model m
        WHERE (SELECT count(*) FROM {VERSION_TABLE} v WHERE v.model_id = m.id) <> 1"""), 0)
    expect('versions whose key is not <model key>/v1', one(conn, f"""
        SELECT count(*) FROM {VERSION_TABLE} v JOIN camera_lens_model m ON m.id = v.model_id
        WHERE v.source_key IS NOT m.source_key || '/v1'"""), 0)
    expect('versions with a name, note or dating value', one(conn, f"""
        SELECT count(*) FROM {VERSION_TABLE}
        WHERE name IS NOT NULL OR note IS NOT NULL OR from_earliest IS NOT NULL OR from_latest IS NOT NULL
           OR to_earliest IS NOT NULL OR to_latest IS NOT NULL OR from_circa <> 0 OR to_ongoing <> 0
           OR dating_certainty <> 'UNKNOWN' OR dating_reason IS NOT NULL"""), 0)
    expect('generations', one(conn, f'SELECT count(*) FROM {GENERATION_TABLE}'), MOUNTS)
    expect('mounts without exactly one generation', one(conn, f"""
        SELECT count(*) FROM camera_lens_mount t
        WHERE (SELECT count(*) FROM {GENERATION_TABLE} g WHERE g.mount_id = t.id) <> 1"""), 0)
    expect('generations not "unknown" with key <mount id>#unknown', one(conn, f"""
        SELECT count(*) FROM {GENERATION_TABLE} g JOIN camera_lens_mount t ON t.id = g.mount_id
        WHERE g.name IS NOT ? OR 'mount:' || g.source_key IS NOT t.source_key || '#' || ?
           OR g.from_year IS NOT NULL OR g.to_year IS NOT NULL""", (UNKNOWN_GENERATION, UNKNOWN_GENERATION)), 0)
    expect('generation of the Unknown mount', one(conn, f"""
        SELECT g.source_key FROM {GENERATION_TABLE} g JOIN camera_lens_mount t ON t.id = g.mount_id
        WHERE t.source_key = 'mount:unknown'"""), 'unknown#unknown')
    expect('lenses', one(conn, 'SELECT count(*) FROM camera_lens'), LENSES)
    expect('lenses without a version or generation', one(conn, """
        SELECT count(*) FROM camera_lens WHERE version_id IS NULL OR generation_id IS NULL"""), 0)
    expect('lenses whose version belongs to another model', one(conn, f"""
        SELECT count(*) FROM camera_lens l LEFT JOIN {VERSION_TABLE} v ON v.id = l.version_id
        WHERE v.model_id IS NOT l.model_id"""), 0)
    expect('lenses whose generation belongs to another mount', one(conn, f"""
        SELECT count(*) FROM camera_lens l LEFT JOIN {GENERATION_TABLE} g ON g.id = l.generation_id
        WHERE g.mount_id IS NOT l.mount_id"""), 0)
    expect('lenses with a name addition', one(conn, 'SELECT count(*) FROM camera_lens WHERE name_addition IS NOT NULL'),
           0)
    expect('lens model_id kept (sum)', one(conn, 'SELECT total(model_id) FROM camera_lens'), model_sum)
    for name, table, column, unique in INDEXES:
        row = conn.execute(f"""SELECT l."unique", (SELECT group_concat(name) FROM pragma_index_info(l.name))
                               FROM pragma_index_list(?) l WHERE l.name = ?""", (table, name)).fetchone()
        expect(f'index {name}', row, (1 if unique else 0, column))
    expect('version without a model refused',
           refused(conn, f"INSERT INTO {VERSION_TABLE} (source_key) VALUES ('probe')"), True)
    expect('old certainty value refused',
           refused(conn, f"INSERT INTO {VERSION_TABLE} (model_id, dating_certainty) VALUES (1, 'CERTAIN')"), True)
    expect('generation without a mount refused',
           refused(conn, f"INSERT INTO {GENERATION_TABLE} (name) VALUES ('probe')"), True)
    expect('second version with the same key refused',
           refused(conn, f"""INSERT INTO {VERSION_TABLE} (model_id, source_key)
                             SELECT model_id, source_key FROM {VERSION_TABLE} LIMIT 1"""), True)
    conn.execute('SAVEPOINT probe')
    try:
        conn.execute(f'INSERT INTO {VERSION_TABLE} (model_id) VALUES (1)')
        fresh = conn.execute(f"""SELECT from_circa, to_ongoing, dating_certainty FROM {VERSION_TABLE}
                                 WHERE id = last_insert_rowid()""").fetchone()
    finally:
        conn.execute('ROLLBACK TO probe')
        conn.execute('RELEASE probe')
    expect('defaults of a new version (circa, ongoing, certainty)', fresh, (0, 0, 'UNKNOWN'))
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
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0029'").fetchone():
        raise Stop('needs V0029')
    report = []
    conn.execute('BEGIN')
    try:
        check_before(conn)
        model_sum = one(conn, 'SELECT total(model_id) FROM camera_lens')
        create_tables(conn, report)
        fill(conn)
        check_after(conn, model_sum)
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
    print(f'  {VERSION_TABLE}: {MODELS:,} versions (<model key>/v1, name, note and dating empty)')
    print(f'  {GENERATION_TABLE}: {MOUNTS} generations "unknown" (<mount id>#unknown)')
    print(f'  camera_lens: {LENSES:,} lenses -> their model\'s version and their mount\'s unknown generation; '
          f'model_id kept')
    print(f'{"DRY RUN (nothing written)" if dry else "applied"}: {path}')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv))
    except Stop as e:
        print(f'{VERSION}: {e}', file=sys.stderr)
        sys.exit(2)
