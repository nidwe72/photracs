#!/usr/bin/env python3
"""V0045 Real mounts, generations, image formats and adapters: schema and
data (lens model update, phase B2; 2026-12-18; lenses.md L18.4, L18.6,
L18.19 B2; decisions PM, VA, KN, LM, OD, SF, SM, IK, MCK, XM, MKN, IA, UR).

  python3 V0045__mounts_formats_generations.py <db> [--dry-run]

One transaction. The screens come with V0046.

 1. Schema (as Hibernate exports the entities; CREATE / ADD guarded, the
    V0007 / V0027 way):
    - table `image_format` (name NOT NULL, width_mm, height_mm, note
      varchar(1000), source_key unique; OD);
    - table `camera_lens_adapter` (system_id and camera_mount_id NOT NULL,
      from_year, to_year, note; unique on system + camera mount, index on
      the camera mount; LM). The export has no `adapters.yaml` (no source
      has adapter data, L18.18, F12), so it starts empty and is filled by
      hand on the mount form;
    - `camera_lens_mount`: thread_size (SH), note, default_format_id
      (OD; index);
    - `camera_lens_mount_generation`: note;
    - `camera_lens_model`: format_id (index) and image_circle_mm (OD); the
      full export carries neither (`lens_model.yaml` has no `format` or
      `image_circle_mm`), so both stay empty.
 2. Data, written by the importer's B2 writer (`tools/importer/lensimport`,
    phase B2) from the full export snapshot `exports/full-2026-12-18/`
    (sha256 of its SHA256SUMS pinned below, every file checked), files
    `image_formats.yaml` and `mounts.yaml` only (IA):
    - the 34 image formats;
    - the 5 Fuji mounts photracs did not have (fuji-gx680, fujica-g690,
      fujica-x, fujifilm-gfx, fujifilm-x; XM, L5.6), each with its
      generation `#unknown` (KN);
    - on the 124 photracs mounts of the export only empty columns are
      filled: the kinds of Visoflex (ADAPTER_SYSTEM), Mamiya C (BAYONET) and
      Ricoh GXR (FIXED) as the export sets them (SM, IK, MCK), years,
      producers, thread sizes, notes, default formats. A different value is
      listed, never overwritten: the export's kind UNKNOWN for Canon EX,
      Contaflex front and Retina front (photracs keeps ATTACHMENT, MK /
      FG). `to: ongoing` leaves the year empty. The producer is the
      company's camera-producer role (SF); Agfa and Voigtländer get one
      (empty years). C-Mount (no lenses) is not in the export and stays.
      Names: the export uses photracs' names, no name differs;
    - the real generation lists of Leica R (5) and Nikon F (6) beside their
      `#unknown`; the lenses stay on `#unknown` until B3.
    The script checks first that the mounts and generations are exactly as
    at the end of track A (sha256 pinned below, the same in dev, snapshot
    and the end-of-track-A backup), so no hand edit is overwritten.
 3. MKN: after the import it asserts that no mount is left without a kind
    and makes `camera_lens_mount.kind` NOT NULL by column swap (ADD COLUMN
    with the CHECK and NOT NULL DEFAULT 'UNKNOWN' -> UPDATE -> DROP ->
    RENAME, as V0026; SQLite needs a default to add a NOT NULL column, the
    mount form makes the kind mandatory).

Expected and checked: the counts below (in = stored + skipped, XF), only
the review entries listed in REVIEW_KINDS; after: 130 mounts, 34 formats,
the generations, every mount with exactly one `#unknown` generation and a
kind; a mount without kind refused (rolled-back savepoint); foreign key and
integrity checks clean. A real run is refused when the ledger already holds
V0045; the ledger row is written in the same transaction. No config rows
are touched (no Db helper). Undo only by the `_pre_V0044` / `_pre_V0045`
backups.
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0045'
NAME = 'mounts_formats_generations'

SNAPSHOT = 'full-2026-12-18'
SNAPSHOT_SUMS = '0f768e43ed01c83a30f5c3702dc2e0a27c1916d51f7d23a5da60a443d7d4611e'  # sha256 of its SHA256SUMS
FILES = ('image_formats.yaml', 'mounts.yaml')
# sha256 of the mount and generation rows at the end of track A (unchanged by V0039 - V0044)
MOUNTS_BEFORE_DIGEST = 'e233ee07717863995787dfc5634b611b542f396c7729de6abb77174a4393eeab'
MOUNTS_BEFORE, GENERATIONS_BEFORE, CAMERA_PRODUCERS_BEFORE = 125, 125, 13
NULL_KINDS_BEFORE = ['Mamiya C (TLR)', 'Ricoh GXR', 'Visoflex']
NEW_MOUNTS = ['mount:fuji-gx680', 'mount:fujica-g690', 'mount:fujica-x', 'mount:fujifilm-gfx', 'mount:fujifilm-x']
COUNTS = {  # part -> (in, stored, skipped)
    'image_formats.yaml': (34, 34, 0),
    'mounts.yaml': (129, 42, 87),               # 5 new + 37 filled; 87 already the same
    'mounts.yaml generations': (140, 16, 124),  # 5 #unknown of the new mounts + 11 real; 124 the same
}
# review entries (part, kind) -> count: the 3 ATTACHMENT kinds, 3 kinds set + 2 roles + the change summary,
# C-Mount, the exporter's 4 pseudo-mounts
REVIEW_KINDS = {('mounts.yaml', 'conflict'): 3, ('mounts.yaml', 'info'): 6, ('mounts.yaml', 'missing'): 1,
                ('mounts.yaml', 'exporter skipped'): 4, ('mounts.yaml', 'skipped'): 87,
                ('mounts.yaml generations', 'skipped'): 124}
KINDS = ('BAYONET', 'THREAD', 'BARREL', 'SHUTTER', 'ATTACHMENT', 'FIXED', 'UNKNOWN', 'ADAPTER_SYSTEM')
KIND_DDL = ("varchar(255) not null default 'UNKNOWN' check ((kind_new in ("
            + ','.join(f"'{k}'" for k in KINDS) + ')))')

TABLES = {
    'image_format': [('id', 'integer'), ('name', 'varchar(255) not null'), ('width_mm', 'float'),
                     ('height_mm', 'float'), ('note', 'varchar(1000)'), ('source_key', 'varchar(255)')],
    'camera_lens_adapter': [('id', 'integer'), ('system_id', 'bigint not null'), ('camera_mount_id', 'bigint not null'),
                            ('from_year', 'integer'), ('to_year', 'integer'), ('note', 'varchar(1000)')],
}
COLUMNS = [  # (table, column, DDL)
    ('camera_lens_mount', 'thread_size', 'varchar(255)'),
    ('camera_lens_mount', 'note', 'varchar(1000)'),
    ('camera_lens_mount', 'default_format_id', 'bigint'),
    ('camera_lens_mount_generation', 'note', 'varchar(1000)'),
    ('camera_lens_model', 'format_id', 'bigint'),
    ('camera_lens_model', 'image_circle_mm', 'float'),
]
INDEXES = [  # (name, table, columns, unique)
    ('uk_image_format_source_key', 'image_format', 'source_key', True),
    ('uk_camera_lens_adapter', 'camera_lens_adapter', 'system_id,camera_mount_id', True),
    ('idx_camera_lens_adapter_camera_mount', 'camera_lens_adapter', 'camera_mount_id', False),
    ('idx_camera_lens_mount_default_format', 'camera_lens_mount', 'default_format_id', False),
    ('idx_camera_lens_model_format', 'camera_lens_model', 'format_id', False),
]


class Stop(Exception):
    pass


def one(conn, sql, args=()):
    return conn.execute(sql, args).fetchone()[0]


def expect(what, got, want):
    if got != want:
        raise Stop(f'{what}: expected {want}, found {got}')


def repo_root():
    d = os.path.dirname(os.path.abspath(__file__))
    while d != os.path.dirname(d):
        if os.path.isdir(os.path.join(d, 'tools', 'importer', 'lensimport')):
            return d
        d = os.path.dirname(d)
    raise Stop('tools/importer not found above the script')


def check_snapshot(folder):
    with open(os.path.join(folder, 'SHA256SUMS'), 'rb') as f:
        sums = f.read()
    expect('sha256 of the snapshot SHA256SUMS', hashlib.sha256(sums).hexdigest(), SNAPSHOT_SUMS)
    for line in sums.decode('utf-8').splitlines():
        digest, name = line.split('  ', 1)
        with open(os.path.join(folder, name), 'rb') as f:
            expect(f'sha256 of {name}', hashlib.sha256(f.read()).hexdigest(), digest)


def mounts_digest(conn):
    rows = conn.execute("""SELECT id, name, producer_id, flange_mm, from_year, to_year, source_key, kind
                           FROM camera_lens_mount ORDER BY id""").fetchall()
    rows += conn.execute("""SELECT id, mount_id, name, from_year, to_year, source_key
                            FROM camera_lens_mount_generation ORDER BY id""").fetchall()
    text = '\n'.join('|'.join('' if v is None else str(v) for v in r) for r in rows)
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def columns(conn, table):
    return [r[1] for r in conn.execute(f'PRAGMA table_info({table})')]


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


def schema(conn, report):
    for table, cols in TABLES.items():
        have = columns(conn, table)
        if have:
            expect(f'columns of the existing {table}', sorted(have), sorted(c for c, _ in cols))
            expect(f'rows in the existing {table}', one(conn, f'SELECT COUNT(*) FROM {table}'), 0)
            report.append(f'{table}: already there (empty)')
        conn.execute(f'CREATE TABLE IF NOT EXISTS {table} ('
                     + ', '.join(f'{c} {d}' for c, d in cols) + ', primary key (id))')
    for table, col, ddl in COLUMNS:
        if col in columns(conn, table):
            expect(f'{table}.{col} empty before', one(conn, f'SELECT COUNT({col}) FROM {table}'), 0)
            report.append(f'{table}.{col}: already there (empty)')
        else:
            conn.execute(f'ALTER TABLE {table} ADD COLUMN {col} {ddl}')
    for name, table, cols, unique in INDEXES:
        conn.execute(f'CREATE {"UNIQUE " if unique else ""}INDEX IF NOT EXISTS {name} ON {table} ({cols})')


def kind_not_null(conn):
    """MKN: the column swap of V0026."""
    expect('mounts without a kind (MKN)', [r[0] for r in conn.execute(
        'SELECT name FROM camera_lens_mount WHERE kind IS NULL ORDER BY name')], [])
    for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = 'camera_lens_mount'"):
        cols = [c[2] for c in conn.execute(f'PRAGMA index_info({r[0]})')]
        if 'kind' in cols:
            raise Stop(f'index {r[0]} holds camera_lens_mount.kind')
    conn.execute(f'ALTER TABLE camera_lens_mount ADD COLUMN kind_new {KIND_DDL}')
    conn.execute('UPDATE camera_lens_mount SET kind_new = kind')
    conn.execute('ALTER TABLE camera_lens_mount DROP COLUMN kind')
    conn.execute('ALTER TABLE camera_lens_mount RENAME COLUMN kind_new TO kind')
    info = {r[1]: r for r in conn.execute('PRAGMA table_info(camera_lens_mount)')}
    expect('camera_lens_mount.kind NOT NULL', info['kind'][3], 1)


def migrate(conn, report):
    importer = os.path.join(repo_root(), 'tools', 'importer')
    sys.path.insert(0, importer)
    from lensimport.checks import Importer  # noqa: E402
    from lensimport.export import load_file  # noqa: E402

    folder = os.path.join(importer, 'exports', SNAPSHOT)
    check_snapshot(folder)
    files = {name: load_file(os.path.join(folder, name)) for name in FILES}

    # ── before ──
    expect('mounts before', one(conn, 'SELECT COUNT(*) FROM camera_lens_mount'), MOUNTS_BEFORE)
    expect('generations before', one(conn, 'SELECT COUNT(*) FROM camera_lens_mount_generation'), GENERATIONS_BEFORE)
    expect('camera-producer roles before', one(conn, 'SELECT COUNT(*) FROM camera_producer'), CAMERA_PRODUCERS_BEFORE)
    expect('mounts without a kind before', [r[0] for r in conn.execute(
        'SELECT name FROM camera_lens_mount WHERE kind IS NULL ORDER BY name')], NULL_KINDS_BEFORE)
    before = mounts_digest(conn)
    if MOUNTS_BEFORE_DIGEST is not None:
        expect('mounts and generations as at the end of track A (no hand edit since, IA)', before,
               MOUNTS_BEFORE_DIGEST)
    lenses_before = conn.execute('SELECT mount_id, generation_id, COUNT(*) FROM camera_lens GROUP BY 1, 2').fetchall()

    schema(conn, report)

    # ── data: the importer's B2 writer ──
    review = Importer(files, conn).run(['B2'], ['B2'])
    got = {part: (c['in'], c['stored'], c['skipped']) for (ph, part), c in review.counts.items() if ph == 'B2'}
    for part, want in COUNTS.items():
        if want is not None:
            expect(f'B2 {part} in / stored / skipped', got.get(part), want)
    kinds = {}
    for it in review.items:
        kinds[(it[1], it[2])] = kinds.get((it[1], it[2]), 0) + 1

    expect('review entries', kinds, REVIEW_KINDS)
    expect('skip reasons other than "already in photracs, the same"',
           [i for i in review.items if i[2] == 'skipped' and i[4] != 'already in photracs, the same'], [])

    # ── MKN ──
    kind_not_null(conn)

    # ── after ──
    mounts = one(conn, 'SELECT COUNT(*) FROM camera_lens_mount')
    expect('new mounts', [r[0] for r in conn.execute(
        f'SELECT source_key FROM camera_lens_mount WHERE source_key IN ({",".join("?" * len(NEW_MOUNTS))}) '
        f'ORDER BY source_key', NEW_MOUNTS)], NEW_MOUNTS)
    expect('mounts', mounts, MOUNTS_BEFORE + len(NEW_MOUNTS))
    expect('generations', one(conn, 'SELECT COUNT(*) FROM camera_lens_mount_generation'), GENERATIONS_BEFORE + 16)
    expect('camera-producer roles', one(conn, 'SELECT COUNT(*) FROM camera_producer'), CAMERA_PRODUCERS_BEFORE + 2)
    expect('real generations', [tuple(r) for r in conn.execute("""SELECT m.name, COUNT(*) FROM camera_lens_mount_generation g
           JOIN camera_lens_mount m ON m.id = g.mount_id WHERE g.name != 'unknown' GROUP BY m.name ORDER BY 1""")],
           [('Leica R', 5), ('Nikon F', 6)])
    expect('kinds', [tuple(r) for r in conn.execute('SELECT kind, COUNT(*) FROM camera_lens_mount GROUP BY 1 ORDER BY 1')],
           [('ADAPTER_SYSTEM', 7), ('ATTACHMENT', 4), ('BARREL', 1), ('BAYONET', 103), ('FIXED', 2), ('SHUTTER', 1),
            ('THREAD', 11), ('UNKNOWN', 1)])
    expect('mounts with a default format', one(conn, 'SELECT COUNT(default_format_id) FROM camera_lens_mount'), 33)
    expect('image formats', one(conn, 'SELECT COUNT(*) FROM image_format'), 34)
    expect('mounts without exactly one #unknown generation', one(conn, """SELECT COUNT(*) FROM camera_lens_mount m
           WHERE (SELECT COUNT(*) FROM camera_lens_mount_generation g WHERE g.mount_id = m.id
                  AND g.source_key = substr(m.source_key, 7) || '#unknown') != 1"""), 0)
    expect('generations not keyed <mount id>#…', one(conn, """SELECT COUNT(*) FROM camera_lens_mount_generation g
           JOIN camera_lens_mount m ON m.id = g.mount_id
           WHERE g.source_key NOT LIKE substr(m.source_key, 7) || '#%'"""), 0)
    expect('the small mounts (SM, IK, MCK)', [tuple(r) for r in conn.execute(
        """SELECT name, kind FROM camera_lens_mount WHERE source_key IN ('mount:visoflex', 'mount:mamiya-c',
           'mount:ricoh-gxr') ORDER BY name""")],
           [('Mamiya C (TLR)', 'BAYONET'), ('Ricoh GXR', 'FIXED'), ('Visoflex', 'ADAPTER_SYSTEM')])
    expect('ATTACHMENT kept (MK, FG)', one(conn, """SELECT COUNT(*) FROM camera_lens_mount WHERE kind = 'ATTACHMENT'
           AND source_key IN ('mount:canon-ex', 'mount:contaflex-front', 'mount:retina-front')"""), 3)
    expect('default formats that match nothing', one(conn, """SELECT COUNT(*) FROM camera_lens_mount m
           WHERE m.default_format_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM image_format f
           WHERE f.id = m.default_format_id)"""), 0)
    expect('producers that are not a camera-producer role', one(conn, """SELECT COUNT(*) FROM camera_lens_mount m
           WHERE m.producer_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM camera_producer p
           WHERE p.id = m.producer_id)"""), 0)
    expect('lenses per mount and generation unchanged',
           conn.execute('SELECT mount_id, generation_id, COUNT(*) FROM camera_lens GROUP BY 1, 2').fetchall(),
           lenses_before)
    expect('model format and image circle empty', one(conn, """SELECT COUNT(*) FROM camera_lens_model
           WHERE format_id IS NOT NULL OR image_circle_mm IS NOT NULL"""), 0)
    expect('adapters', one(conn, 'SELECT COUNT(*) FROM camera_lens_adapter'), 0)
    for name, table, cols, unique in INDEXES:
        row = conn.execute(f"""SELECT l."unique", (SELECT group_concat(name) FROM pragma_index_info(l.name))
                               FROM pragma_index_list(?) l WHERE l.name = ?""", (table, name)).fetchone()
        expect(f'index {name}', tuple(row) if row else None, (1 if unique else 0, cols))
    expect('a mount without kind refused',
           refused(conn, "INSERT INTO camera_lens_mount (name, kind) VALUES ('x', NULL)"), True)
    expect('a mount with an unknown kind refused',
           refused(conn, "INSERT INTO camera_lens_mount (name, kind) VALUES ('x', 'OTHER')"), True)
    a, b = [r[0] for r in conn.execute('SELECT id FROM camera_lens_mount ORDER BY id LIMIT 2')]
    conn.execute('SAVEPOINT probe2')
    conn.execute('INSERT INTO camera_lens_adapter (system_id, camera_mount_id) VALUES (?, ?)', (a, b))
    dup = refused(conn, 'INSERT INTO camera_lens_adapter (system_id, camera_mount_id) VALUES (?, ?)', (a, b))
    conn.execute('ROLLBACK TO probe2')
    conn.execute('RELEASE probe2')
    expect('an adapter twice refused', dup, True)
    expect('foreign key check', [tuple(r) for r in conn.execute('PRAGMA foreign_key_check')], [])
    expect('integrity check', [r[0] for r in conn.execute('PRAGMA integrity_check')], ['ok'])

    report += [f'mounts and generations before: sha256 {before}']
    report += [f'B2 {part}: in {c[0]} = stored {c[1]} + skipped {c[2]}' for part, c in got.items()]
    report += [f'review {part} {kind}: {n}' for (part, kind), n in sorted(kinds.items())]
    report += [f'  {it[2]} {it[3]}: {it[4]}' for it in review.items if it[2] != 'exporter skipped']
    report += [f'mounts {mounts}, generations {one(conn, "SELECT COUNT(*) FROM camera_lens_mount_generation")}, '
               f'camera-producer roles {one(conn, "SELECT COUNT(*) FROM camera_producer")}, '
               f'kinds ' + ', '.join(f'{k} {n}' for k, n in conn.execute(
                   'SELECT kind, COUNT(*) FROM camera_lens_mount GROUP BY 1 ORDER BY 1'))]
    return got, kinds


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0044'").fetchone():
        raise Stop('needs V0044')
    report = []
    conn.execute('BEGIN')
    try:
        migrate(conn, report)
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
    print(f'{"DRY RUN (nothing written)" if dry else "applied"}: {path}')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv))
    except Stop as e:
        print(f'{VERSION}: {e}', file=sys.stderr)
        sys.exit(2)
