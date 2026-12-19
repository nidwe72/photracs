#!/usr/bin/env python3
"""V0059 Lens setup data: surfaces, aspheric coefficients, zoom positions and
gaps of the constructions, schema and data (lens model update, phase B9;
2026-12-18; lenses.md L18.10, L18.18, L18.19 B9, L18.33; decisions LS, UR,
IA; SUD, SUM, SUV of L18.33).

  python3 V0059__lens_setup_data.py <db> [--dry-run]

One transaction. The screens come with V0060.

 1. Schema (as Hibernate exports the entities; CREATE guarded, the V0056 way):
    - `camera_lens_surface` (LS): construction_id NOT NULL, surface_index
      NOT NULL (1 = front), radius (empty = plane or the stop), thickness,
      nd, vd, semi_diameter, stop and mirror (boolean NOT NULL DEFAULT 0),
      conic (empty = spherical), extra (the source's JSON for a glass name,
      a diffractive surface …); unique (construction_id, surface_index);
    - `camera_lens_aspheric_coefficient`: surface_id, power NOT NULL (4 for
      A4 …), coefficient NOT NULL; unique (surface_id, power);
    - `camera_lens_zoom_position`: construction_id, position NOT NULL (1 =
      first in the patent), focal, back_focus, f_number; unique
      (construction_id, position);
    - `camera_lens_zoom_gap`: zoom_position_id, surface_index NOT NULL (the
      gap after this surface), distance NOT NULL; unique (zoom_position_id,
      surface_index).
 2. Data, written by the importer's B9 writer (`tools/importer/lensimport`,
    phase B9): the full export of 2026-12-18 carries no setup data (no field
    in any file), so the setup is copied 1:1 from the knowhowAi patents DB
    `lenses.sqlite` (the copy in `tools/migrations/lenses/`, sha256 pinned
    below, the same file V0009 reads; L18.18 "photracs can do itself")
    by design id: each design whose construction `construction:<design id>`
    B8 stored. The 48 designs the export merged into another one
    (`merged_design_ids`) keep only the setup of the design that names the
    construction (SUM); the 360 designs the export left out (no model link)
    have no construction and are skipped. The design-level values (focal
    length, aperture, field, conic convention, notes) have no field (SUV).

Expected and checked: in = stored + skipped (XF), the review entries and the
change summary; before: the constructions as V0056 left them (ids and keys,
sha256 pinned: no construction deleted or re-keyed by hand since) and no setup
row yet; after: rows per table, every stored construction has as many surfaces
as the source design, a spot check of values, no dangling row, the unique
pairs and NOT NULLs (rolled-back savepoints), foreign key and integrity
checks. A real run is refused when the ledger already holds V0059; the ledger
row is written in the same transaction. No config rows are touched (no Db
helper). Undo only by the `_pre_V0059` backup.
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0059'
NAME = 'lens_setup_data'

SNAPSHOT = 'full-2026-12-18'
SNAPSHOT_SUMS = '0f768e43ed01c83a30f5c3702dc2e0a27c1916d51f7d23a5da60a443d7d4611e'  # sha256 of its SHA256SUMS
SETUP_FILE = ('tools', 'migrations', 'lenses', 'lenses.sqlite')
SETUP_SHA256 = '876ece5ec3eb30e711231bc5b351361f5dec6587024988dbfd01220608660402'
# sha256 of id | source_key of the 5,421 constructions after V0056
CONSTRUCTIONS_DIGEST = 'ef8fca636efb194bfea10704c017fbc9ea09139cf8006fb78c92505827952a51'
CONSTRUCTIONS = 5421
COUNTS = {'lenses.sqlite design': (1755, 1347, 408)}   # part -> (in, stored, skipped)
REVIEW_KINDS = {('lenses.sqlite design', 'info'): 1, ('lenses.sqlite design', 'skipped'): 408}
CHANGES = [(
    'construction with aspheric coefficients 519, construction with surfaces 1347, '
    'construction with zoom positions 755, design merged into another (its setup not copied) 48, '
    'design merged into another with other surfaces (listed) 42, rows camera_lens_aspheric_coefficient 9391, '
    'rows camera_lens_surface 28733, rows camera_lens_zoom_gap 9430, rows camera_lens_zoom_position 2356')]
ROWS = {'camera_lens_surface': 28733, 'camera_lens_aspheric_coefficient': 9391, 'camera_lens_zoom_position': 2356,
        'camera_lens_zoom_gap': 9430}

TABLES = {
    'camera_lens_surface': [
        ('id', 'integer'), ('construction_id', 'bigint not null'), ('surface_index', 'integer not null'),
        ('radius', 'float'), ('thickness', 'float'), ('nd', 'float'), ('vd', 'float'), ('semi_diameter', 'float'),
        ('stop', 'boolean not null default 0'), ('mirror', 'boolean not null default 0'), ('conic', 'float'),
        ('extra', 'varchar(255)')],
    'camera_lens_aspheric_coefficient': [
        ('id', 'integer'), ('surface_id', 'bigint not null'), ('power', 'integer not null'),
        ('coefficient', 'float not null')],
    'camera_lens_zoom_position': [
        ('id', 'integer'), ('construction_id', 'bigint not null'), ('position', 'integer not null'),
        ('focal', 'float'), ('back_focus', 'float'), ('f_number', 'float')],
    'camera_lens_zoom_gap': [
        ('id', 'integer'), ('zoom_position_id', 'bigint not null'), ('surface_index', 'integer not null'),
        ('distance', 'float not null')],
}
INDEXES = [  # (name, table, columns, unique)
    ('uk_camera_lens_surface', 'camera_lens_surface', 'construction_id,surface_index', True),
    ('uk_camera_lens_aspheric_coefficient', 'camera_lens_aspheric_coefficient', 'surface_id,power', True),
    ('uk_camera_lens_zoom_position', 'camera_lens_zoom_position', 'construction_id,position', True),
    ('uk_camera_lens_zoom_gap', 'camera_lens_zoom_gap', 'zoom_position_id,surface_index', True),
]


class Stop(Exception):
    pass


def one(conn, sql, args=()):
    return conn.execute(sql, args).fetchone()[0]


def expect(what, got, want):
    if want is None:
        print(f'  [discover] {what}: {got!r}')
        return
    if got != want:
        raise Stop(f'{what}: expected {want}, found {got}')


def repo_root():
    d = os.path.dirname(os.path.abspath(__file__))
    while d != os.path.dirname(d):
        if os.path.isdir(os.path.join(d, 'tools', 'importer', 'lensimport')):
            return d
        d = os.path.dirname(d)
    raise Stop('tools/importer not found above the script')


def sha256_of(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def check_snapshot(folder):
    with open(os.path.join(folder, 'SHA256SUMS'), 'rb') as f:
        sums = f.read()
    expect('sha256 of the snapshot SHA256SUMS', hashlib.sha256(sums).hexdigest(), SNAPSHOT_SUMS)
    for line in sums.decode('utf-8').splitlines():
        digest, name = line.split('  ', 1)
        expect(f'sha256 of {name}', sha256_of(os.path.join(folder, name)), digest)


def digest(conn, sql, args=()):
    rows = conn.execute(sql, args).fetchall()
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
    for name, table, cols, unique in INDEXES:
        conn.execute(f'CREATE {"UNIQUE " if unique else ""}INDEX IF NOT EXISTS {name} ON {table} ({cols})')


def migrate(conn, report):
    root = repo_root()
    importer = os.path.join(root, 'tools', 'importer')
    sys.path.insert(0, importer)
    from lensimport.checks import Importer  # noqa: E402
    from lensimport.export import load_file  # noqa: E402

    folder = os.path.join(importer, 'exports', SNAPSHOT)
    check_snapshot(folder)
    setup = os.path.join(root, *SETUP_FILE)
    expect('sha256 of lenses.sqlite', sha256_of(setup), SETUP_SHA256)
    files = {'constructions.yaml': load_file(os.path.join(folder, 'constructions.yaml'))}

    # ── before ──
    expect('constructions before', one(conn, 'SELECT COUNT(*) FROM camera_lens_construction'), CONSTRUCTIONS)
    expect('the constructions as V0056 left them (id, key; none deleted or re-keyed since)',
           digest(conn, 'SELECT id, source_key FROM camera_lens_construction ORDER BY id'), CONSTRUCTIONS_DIGEST)

    schema(conn, report)

    # ── data: the importer's B9 writer ──
    review = Importer(files, conn, setup=setup).run(['B9'], ['B9'])
    got = {part: (c['in'], c['stored'], c['skipped']) for (ph, part), c in review.counts.items() if ph == 'B9'}
    expect('B9 in / stored / skipped', got, COUNTS)
    kinds = {}
    for it in review.items:
        if it[0] == 'B9':
            kinds[(it[1], it[2])] = kinds.get((it[1], it[2]), 0) + 1
    expect('B9 review entries', dict(sorted(kinds.items())), REVIEW_KINDS)
    reasons = {}
    for it in review.items:
        if it[0] == 'B9' and it[2] == 'skipped':
            r = it[4].split(' into ')[0] if it[4].startswith('merged') else it[4]
            reasons[r] = reasons.get(r, 0) + 1
    expect('B9 skip reasons', dict(sorted(reasons.items())), SKIP_REASONS)
    changes = [it[4] for it in review.items if it[0] == 'B9' and it[2] == 'info' and it[3] == 'changes']
    expect('B9 changes', changes, CHANGES)

    # ── after ──
    rows = {t: one(conn, f'SELECT COUNT(*) FROM {t}') for t in TABLES}
    report.append('rows: ' + ', '.join(f'{t} {n}' for t, n in rows.items()))
    expect('rows per table', rows, ROWS)
    expect('constructions with surfaces', one(conn, 'SELECT COUNT(DISTINCT construction_id) FROM camera_lens_surface'),
           COUNTS['lenses.sqlite design'][1] if COUNTS else None)
    src = sqlite3.connect(f'file:{setup}?mode=ro', uri=True)
    n_src = dict(src.execute('SELECT design_id, COUNT(*) FROM surface GROUP BY design_id').fetchall())
    n_db = {r[0][len('construction:'):]: r[1] for r in conn.execute(
        """SELECT c.source_key, COUNT(*) FROM camera_lens_surface s JOIN camera_lens_construction c
           ON c.id = s.construction_id GROUP BY c.id""")}
    expect('constructions whose surface count differs from their design', [d for d, n in n_db.items()
                                                                           if n_src.get(d) != n], [])
    # spot check: the first design of the source, every column of its surfaces, coefficients and zoom data
    for did in ('af-dc-nikkor-135mm-f2-1990', 'af-p-70-300mm-f4.5-5.6e-ed-vr-2017', 'af-nikkor-28mm-f1.4d-1993'):
        cid = one(conn, 'SELECT id FROM camera_lens_construction WHERE source_key = ?', (f'construction:{did}',))
        expect(f'surfaces of {did}', [tuple(r) for r in conn.execute(
            """SELECT surface_index, radius, thickness, nd, vd, semi_diameter, stop, mirror, conic, extra
               FROM camera_lens_surface WHERE construction_id = ? ORDER BY surface_index""", (cid,))],
            [tuple(r) for r in src.execute("""SELECT idx, r, d, nd, vd, sd, stop, mirror, k, extra FROM surface
               WHERE design_id = ? ORDER BY idx""", (did,))])
        expect(f'aspheric coefficients of {did}', [tuple(r) for r in conn.execute(
            """SELECT s.surface_index, a.power, a.coefficient FROM camera_lens_aspheric_coefficient a
               JOIN camera_lens_surface s ON s.id = a.surface_id WHERE s.construction_id = ?
               ORDER BY s.surface_index, a.power""", (cid,))],
            [tuple(r) for r in src.execute('SELECT idx, power, value FROM asph_coef WHERE design_id = ? '
                                           'ORDER BY idx, power', (did,))])
        expect(f'zoom data of {did}', [tuple(r) for r in conn.execute(
            """SELECT p.position, p.focal, p.back_focus, p.f_number, g.surface_index, g.distance
               FROM camera_lens_zoom_position p LEFT JOIN camera_lens_zoom_gap g ON g.zoom_position_id = p.id
               WHERE p.construction_id = ? ORDER BY p.position, g.surface_index""", (cid,))],
            [tuple(r) for r in src.execute("""SELECT p.pos, p.f, p.bf, p.fno, g.surface_idx, g.d
               FROM zoom_position p LEFT JOIN zoom_gap g ON g.design_id = p.design_id AND g.pos = p.pos
               WHERE p.design_id = ? ORDER BY p.pos, g.surface_idx""", (did,))])
    src.close()
    expect('rows that match nothing', one(conn, """SELECT
           (SELECT COUNT(*) FROM camera_lens_surface s WHERE NOT EXISTS (SELECT 1 FROM camera_lens_construction c
              WHERE c.id = s.construction_id))
         + (SELECT COUNT(*) FROM camera_lens_aspheric_coefficient a WHERE NOT EXISTS (SELECT 1
              FROM camera_lens_surface s WHERE s.id = a.surface_id))
         + (SELECT COUNT(*) FROM camera_lens_zoom_position p WHERE NOT EXISTS (SELECT 1
              FROM camera_lens_construction c WHERE c.id = p.construction_id))
         + (SELECT COUNT(*) FROM camera_lens_zoom_gap g WHERE NOT EXISTS (SELECT 1
              FROM camera_lens_zoom_position p WHERE p.id = g.zoom_position_id))
         + (SELECT COUNT(*) FROM camera_lens_zoom_gap g JOIN camera_lens_zoom_position p ON p.id = g.zoom_position_id
              WHERE NOT EXISTS (SELECT 1 FROM camera_lens_surface s WHERE s.construction_id = p.construction_id
              AND s.surface_index = g.surface_index))"""), 0)
    for name, table, cols, unique in INDEXES:
        row = conn.execute("""SELECT l."unique", (SELECT group_concat(name) FROM pragma_index_info(l.name))
                               FROM pragma_index_list(?) l WHERE l.name = ?""", (table, name)).fetchone()
        expect(f'index {name}', tuple(row) if row else None, (1 if unique else 0, cols))
    expect('a second surface with the same index refused', refused(
        conn, """INSERT INTO camera_lens_surface (construction_id, surface_index)
                 SELECT construction_id, surface_index FROM camera_lens_surface LIMIT 1"""), True)
    expect('a surface without an index refused', refused(
        conn, 'INSERT INTO camera_lens_surface (construction_id) SELECT MIN(id) FROM camera_lens_construction'), True)
    expect('a coefficient without a value refused', refused(
        conn, 'INSERT INTO camera_lens_aspheric_coefficient (surface_id, power) SELECT MIN(id), 99 '
              'FROM camera_lens_surface'), True)
    expect('a second zoom position with the same number refused', refused(
        conn, """INSERT INTO camera_lens_zoom_position (construction_id, position)
                 SELECT construction_id, position FROM camera_lens_zoom_position LIMIT 1"""), True)
    expect('a gap without a distance refused', refused(
        conn, 'INSERT INTO camera_lens_zoom_gap (zoom_position_id, surface_index) SELECT MIN(id), 999 '
              'FROM camera_lens_zoom_position'), True)
    expect('foreign key check', [tuple(r) for r in conn.execute('PRAGMA foreign_key_check')], [])
    expect('integrity check', [r[0] for r in conn.execute('PRAGMA integrity_check')], ['ok'])

    report += [f'B9 {part}: in {c[0]} = stored {c[1]} + skipped {c[2]}' for part, c in got.items()]
    report += [f'B9 skipped: {r} {n}' for r, n in reasons.items()]
    report += [f'B9 changes: {c}' for c in changes]
    return got, kinds


SKIP_REASONS = {'merged by the export': 48,
                'not in the export (no model link): no construction in photracs': 360}


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0058'").fetchone():
        raise Stop('needs V0058')
    if None in (CONSTRUCTIONS_DIGEST, COUNTS, REVIEW_KINDS, SKIP_REASONS, CHANGES, ROWS) and not dry:
        raise Stop('expected values not pinned yet: only --dry-run')
    report = []
    conn.execute('BEGIN')
    try:
        migrate(conn, report)
        if dry:
            conn.execute('ROLLBACK')
        else:
            with open(os.path.abspath(__file__), 'rb') as f:
                digest_ = hashlib.sha256(f.read()).hexdigest()
            conn.execute('INSERT INTO db_migration(version, name, sha256, applied_at) VALUES (?, ?, ?, ?)',
                         (VERSION, NAME, digest_, datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')))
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
