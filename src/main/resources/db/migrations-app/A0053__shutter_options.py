#!/usr/bin/env python3
"""V0053 Shutters, sizes and the shutter options of the lenses (lens model
update, phase B4; 2026-12-18; lenses.md L18.8, L18.18, L18.19 B4, L18.33;
decisions SH, US, SR, USP, SO, IA, UR).

  python3 V0053__shutter_options.py <db> [--dry-run]

One transaction, data only (the tables are A4a's, V0036; the screens are
A4b's, V0037: no config rows touched, no Db helper).

Written by the importer's B4 writer (`tools/importer/lensimport`, phase B4)
from the full export snapshot `exports/full-2026-12-18/` (sha256 of its
SHA256SUMS pinned below, every file checked), files `shutters.yaml` and
`lens.yaml`:
 - shutters.yaml (in 6 = stored 6 + skipped 0): Compound, Compur and
   Synchro-Compur of Friedrich Deckel, Copal of Copal, Ibso and Prontor-S of
   Alfred Gauthier, with their start years; the three companies get the
   shutter-producer role (without years; B6 created Copal and Gauthier). The
   record certainty and note are not stored (no field);
 - shutters.yaml sizes (in 25 = stored 25 + skipped 0): every shutter has a
   size "unknown" (the collection names `shutter:<slug>:unknown`, B13); the
   three Copal sizes carry their cell thread;
 - lens.yaml lenses (in 816 = stored 212 + skipped 604): the export's
   shutter options replace the one UNKNOWN option of A4a / B3 (decision SO),
   the first in place of that row, the others added in the export's order:
   99 lenses get a named shutter size (102 options), 113 keep the unknown
   size with the export's certainty PROBABLE, 7 options are added beside the
   first; 604 lenses already hold what the export gives (the unknown size,
   UNKNOWN). The 10 Shutter lenses of the exporter's skipped list keep their
   option (listed).
The script checks first that every option is still the A4a / B3 one (826
rows, the unknown size, UNKNOWN, no years, one per Shutter lens), so no hand
edit is overwritten (IA).

Expected and checked: the counts above (in = stored + skipped, XF), the
review entries by kind and the change summary; after: 7 shutters, 26 sizes,
4 shutter-producer roles, 833 options by size and certainty, every Shutter
lens with an option and none on another lens, no size twice on a lens,
foreign key and integrity checks clean. A real run is refused when the
ledger already holds V0053; the ledger row is written in the same
transaction. Undo only by the `_pre_V0053` backup.
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0053'
NAME = 'shutter_options'

SNAPSHOT = 'full-2026-12-18'
SNAPSHOT_SUMS = '0f768e43ed01c83a30f5c3702dc2e0a27c1916d51f7d23a5da60a443d7d4611e'  # sha256 of its SHA256SUMS
FILES = ('shutters.yaml', 'lens.yaml')
COUNTS = {'shutters.yaml': (6, 6, 0), 'shutters.yaml sizes': (25, 25, 0),  # part -> (in, stored, skipped)
          'lens.yaml lenses': (816, 212, 604)}
REVIEW_KINDS = {('lens.yaml lenses', 'skipped'): 604, ('lens.yaml lenses', 'info'): 10,
                ('shutters.yaml', 'info'): 1}
CHANGES = ('lenses with a named shutter 99, lenses: unknown option, certainty changed 113, options added beside the '
           'first 7, options to a named shutter size 102, shutter certainty / note not stored (no field) 6, shutter '
           'created 6, shutter size created 25, shutter size with cell thread 3, shutter-producer role created 3')
UNKNOWN_SIZE = 'shutter:unknown:unknown'


class Stop(Exception):
    pass


def one(conn, sql, args=()):
    return conn.execute(sql, args).fetchone()[0]


def rows(conn, sql, args=()):
    return [tuple(r) for r in conn.execute(sql, args)]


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


SHUTTER_LENSES = """SELECT l.id FROM camera_lens l JOIN camera_lens_mount m ON m.id = l.mount_id
                    WHERE m.kind = 'SHUTTER'"""


def migrate(conn, report):
    importer = os.path.join(repo_root(), 'tools', 'importer')
    sys.path.insert(0, importer)
    from lensimport.checks import Importer  # noqa: E402
    from lensimport.export import load_file  # noqa: E402

    folder = os.path.join(importer, 'exports', SNAPSHOT)
    check_snapshot(folder)
    files = {name: load_file(os.path.join(folder, name)) for name in FILES}

    # ── before: A4a's shutter "unknown" and one UNKNOWN option per Shutter lens (A4a, B3 / SO) ──
    expect('roles / shutters / sizes before', (one(conn, 'SELECT COUNT(*) FROM camera_lens_shutter_producer'),
                                               one(conn, 'SELECT COUNT(*) FROM camera_lens_shutter'),
                                               one(conn, 'SELECT COUNT(*) FROM camera_lens_shutter_size')), (1, 1, 1))
    expect('Shutter lenses / options before', (one(conn, f'SELECT COUNT(*) FROM ({SHUTTER_LENSES})'),
                                               one(conn, 'SELECT COUNT(*) FROM camera_lens_shutter_option')),
           (826, 826))
    expect('options that are still the one UNKNOWN option of A4a / B3 (no hand edit, IA)', one(
        conn, f"""SELECT COUNT(DISTINCT o.lens_id) FROM camera_lens_shutter_option o
                  JOIN camera_lens_shutter_size z ON z.id = o.size_id
                  WHERE z.source_key = '{UNKNOWN_SIZE}' AND o.certainty = 'UNKNOWN'
                  AND o.from_year IS NULL AND o.to_year IS NULL AND o.lens_id IN ({SHUTTER_LENSES})"""), 826)
    expect('the producers Deckel, Copal, Gauthier (B6) without a shutter role', rows(
        conn, """SELECT c.source_key, (SELECT COUNT(*) FROM camera_lens_shutter_producer p WHERE p.company_id = c.id)
                 FROM photo_equipment_company c
                 WHERE c.source_key IN ('maker:deckel', 'maker:copal', 'maker:gauthier') ORDER BY 1"""),
           [('maker:copal', 0), ('maker:deckel', 0), ('maker:gauthier', 0)])
    lenses_before = one(conn, 'SELECT COUNT(*) FROM camera_lens')

    # ── data: the importer's B4 writer ──
    review = Importer(files, conn).run(['B4'], ['B4'])
    got = {part: (c['in'], c['stored'], c['skipped']) for (ph, part), c in review.counts.items() if ph == 'B4'}
    expect('B4 in / stored / skipped', got, COUNTS)
    kinds = {}
    for it in review.items:
        if it[0] == 'B4':
            kinds[(it[1], it[2])] = kinds.get((it[1], it[2]), 0) + 1
    expect('B4 review entries', kinds, REVIEW_KINDS)
    expect('B4 skip reasons', sorted({it[4] for it in review.items if it[0] == 'B4' and it[2] == 'skipped'}),
           ['already in photracs, the same'])
    changes = [it[4] for it in review.items if it[0] == 'B4' and it[2] == 'info' and it[3] == 'changes']
    expect('B4 changes', changes, [CHANGES])

    # ── after ──
    expect('shutters with producer and years', rows(conn, """SELECT s.source_key, s.name, c.source_key, s.from_year,
           s.to_year FROM camera_lens_shutter s JOIN camera_lens_shutter_producer p ON p.id = s.producer_id
           JOIN photo_equipment_company c ON c.id = p.company_id ORDER BY s.source_key"""), [
        ('shutter:compound', 'Compound', 'maker:deckel', 1902, None),
        ('shutter:compur', 'Compur', 'maker:deckel', 1912, None),
        ('shutter:copal', 'Copal', 'maker:copal', None, None),
        ('shutter:ibso', 'Ibso', 'maker:gauthier', 1912, None),
        ('shutter:prontor-s', 'Prontor-S', 'maker:gauthier', 1951, None),
        ('shutter:synchro-compur', 'Synchro-Compur', 'maker:deckel', 1951, None),
        ('shutter:unknown', 'unknown', 'maker:unknown', None, None)])
    expect('shutter-producer roles', one(conn, 'SELECT COUNT(*) FROM camera_lens_shutter_producer'), 4)
    expect('sizes per shutter, sizes with cell thread, a size "unknown" per shutter', (
        rows(conn, """SELECT s.name, COUNT(*) FROM camera_lens_shutter_size z JOIN camera_lens_shutter s
                      ON s.id = z.shutter_id GROUP BY 1 ORDER BY 1"""),
        one(conn, 'SELECT COUNT(cell_thread) FROM camera_lens_shutter_size'),
        one(conn, "SELECT COUNT(*) FROM camera_lens_shutter_size WHERE size = 'unknown'")),
        ([('Compound', 7), ('Compur', 6), ('Copal', 4), ('Ibso', 1), ('Prontor-S', 1), ('Synchro-Compur', 6),
          ('unknown', 1)], 3, 7))
    expect('every size under its own shutter key', one(conn, """SELECT COUNT(*) FROM camera_lens_shutter_size z
           JOIN camera_lens_shutter s ON s.id = z.shutter_id WHERE z.source_key NOT LIKE s.source_key || ':%'"""), 0)
    expect('options by size and certainty', rows(conn, """SELECT z.source_key, o.certainty, COUNT(*)
           FROM camera_lens_shutter_option o JOIN camera_lens_shutter_size z ON z.id = o.size_id
           GROUP BY 1, 2 ORDER BY 1, 2"""), [
        ('shutter:compound:III', 'PROBABLE', 3), ('shutter:copal:0', 'PROBABLE', 45),
        ('shutter:copal:1', 'PROBABLE', 23), ('shutter:copal:3', 'PROBABLE', 27),
        ('shutter:synchro-compur:0', 'PROBABLE', 1), ('shutter:synchro-compur:1', 'PROBABLE', 3),
        (UNKNOWN_SIZE, 'PROBABLE', 117), (UNKNOWN_SIZE, 'UNKNOWN', 614)])
    expect('options with years (the export gives none)', one(
        conn, 'SELECT COUNT(*) FROM camera_lens_shutter_option WHERE from_year IS NOT NULL OR to_year IS NOT NULL'), 0)
    expect('Shutter lenses without an option / options on another lens / a size twice on a lens', (
        one(conn, f"""SELECT COUNT(*) FROM ({SHUTTER_LENSES}) l
                      WHERE NOT EXISTS (SELECT 1 FROM camera_lens_shutter_option o WHERE o.lens_id = l.id)"""),
        one(conn, f'SELECT COUNT(*) FROM camera_lens_shutter_option WHERE lens_id NOT IN ({SHUTTER_LENSES})'),
        one(conn, """SELECT COUNT(*) FROM (SELECT lens_id, size_id FROM camera_lens_shutter_option
                     GROUP BY 1, 2 HAVING COUNT(*) > 1)""")), (0, 0, 0))
    expect('lenses with 1 / 2 / 3 options', rows(conn, """SELECT n, COUNT(*) FROM (SELECT lens_id, COUNT(*) n
           FROM camera_lens_shutter_option GROUP BY 1) GROUP BY 1 ORDER BY 1"""), [(1, 822), (2, 1), (3, 3)])
    expect('lenses with a named shutter', one(conn, f"""SELECT COUNT(DISTINCT o.lens_id) FROM camera_lens_shutter_option o
           JOIN camera_lens_shutter_size z ON z.id = o.size_id WHERE z.source_key <> '{UNKNOWN_SIZE}'"""), 99)
    expect('lenses (unchanged)', one(conn, 'SELECT COUNT(*) FROM camera_lens'), lenses_before)
    lens = one(conn, f'SELECT MIN(id) FROM ({SHUTTER_LENSES})')
    expect('an option without size refused', refused(
        conn, 'INSERT INTO camera_lens_shutter_option (lens_id, certainty) VALUES (?, ?)', (lens, 'UNKNOWN')), True)
    expect('an old certainty value refused', refused(
        conn, "UPDATE camera_lens_shutter_option SET certainty = 'DOUBTFUL' WHERE lens_id = ?", (lens,)), True)
    expect('a shutter key twice refused', refused(
        conn, """INSERT INTO camera_lens_shutter (producer_id, name, source_key)
                 SELECT producer_id, 'x', source_key FROM camera_lens_shutter WHERE source_key = 'shutter:copal'"""),
           True)
    expect('a size key twice refused', refused(
        conn, """INSERT INTO camera_lens_shutter_size (shutter_id, size, source_key)
                 SELECT shutter_id, 'x', source_key FROM camera_lens_shutter_size
                 WHERE source_key = 'shutter:copal:3'"""), True)
    expect('foreign key check', [tuple(r) for r in conn.execute('PRAGMA foreign_key_check')], [])
    expect('integrity check', [r[0] for r in conn.execute('PRAGMA integrity_check')], ['ok'])

    report += [f'B4 {part}: in {c[0]} = stored {c[1]} + skipped {c[2]}' for part, c in got.items()]
    report += [f'B4 changes: {c}' for c in changes]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0052'").fetchone():
        raise Stop('needs V0052')
    report = []
    conn.execute('BEGIN')
    try:
        migrate(conn, report)
        if dry:
            conn.execute('ROLLBACK')
        else:
            with open(os.path.abspath(__file__), 'rb') as f:
                d = hashlib.sha256(f.read()).hexdigest()
            conn.execute('INSERT INTO db_migration(version, name, sha256, applied_at) VALUES (?, ?, ?, ?)',
                         (VERSION, NAME, d, datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')))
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
