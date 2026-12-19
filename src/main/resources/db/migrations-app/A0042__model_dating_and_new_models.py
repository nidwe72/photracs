#!/usr/bin/env python3
"""V0042 Model dating details and the new models (lens model update, phase
B1; 2026-12-18; lenses.md L18.12, L18.19 B1; decisions YI, YL, DC, IB, MDT,
LN, IA, UR, VY).

  python3 V0042__model_dating_and_new_models.py <db> [--dry-run]

Data only, written by the importer's B1 writer (`tools/importer/lensimport`,
phase B1) from the full knowhowAi export, read from its snapshot in git
`tools/importer/exports/full-2026-12-18/` (UR). The script refuses another
snapshot: the sha256 of the snapshot's SHA256SUMS is pinned below and every
file is checked against it, so the ledger checksum of this script covers
the data. Only `lens_model_dating.yaml` is read (B1's file; the other files
belong to later phases, IA).

 1. The 7,789 photracs models get the export's eight dating fields (MDT):
    from earliest / latest with circa, to earliest / latest with ongoing,
    dating certainty and dating reason (the dating parts of the source
    notes, LN). The values of track A (V0027, the old years and the 1,691
    ranges of YI) are replaced (IA). A hand edit since the end of track A
    would not be overwritten: before writing, the script checks that the
    dating columns of all models are still exactly as at the end of track A
    (sha256 pinned below, the same in dev, snapshot and the end-of-track-A
    backup), else it stops (then run the importer with --baseline and
    decide).
 2. The 210 new models (`new: true`) are created with name, kind and
    producer, each with its one version `<model key>/v1` (empty dating, VY;
    their lenses come in B3). 178 of them are Fujifilm's: the company had
    no lens-producer role, so one (empty years) is created. The full export
    has no split model (`split_from`).

Expected and checked (both DBs hold the same models): in 7,999 = stored
7,999 + skipped 0; the review list holds only INFO entries (the Fujifilm
role, the change summary, 5 models where photracs knew only a lower bound);
after: 7,999 models and versions, every model with exactly one version,
322 lens-producer roles; SURE 2,585, PROBABLE 3,311, GUESSED 2,067, UNKNOWN
36; 320 circa, 636 ongoing, 7,999 reasons; the MDT save rules hold on every
model; model 2361 keeps 1964 / 1964 / 1996 / 1996 SURE; foreign key and
integrity checks clean. A real run is refused when the ledger already
holds V0042; the ledger row is written in the same transaction. No config
rows are touched, so V0019's Db helper is not copied (as V0040). Undo only
by the `_pre_V0042` backups.
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0042'
NAME = 'model_dating_and_new_models'

SNAPSHOT = 'full-2026-12-18'
SNAPSHOT_SUMS = '0f768e43ed01c83a30f5c3702dc2e0a27c1916d51f7d23a5da60a443d7d4611e'  # sha256 of its SHA256SUMS
FILE = 'lens_model_dating.yaml'
# sha256 of the model dating columns (id, source_key and the eight MDT fields, ordered by id) at the end of
# track A (after V0038; unchanged by V0039 - V0041)
DATING_BEFORE = '239cca73072d8beacb5e1edb46fcde01989e9172c77c613f0364b54fcd506cef'
MODELS_BEFORE, PRODUCERS_BEFORE = 7789, 321
RECORDS, NEW_MODELS = 7999, 210
FUJIFILM = 'maker:fujifilm'
CERTAINTY_AFTER = [('GUESSED', 2067), ('PROBABLE', 3311), ('SURE', 2585), ('UNKNOWN', 36)]
CIRCA, ONGOING = 320, 636
LOWER_BOUND_ONLY = 5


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


def dating_digest(conn):
    rows = conn.execute("""SELECT id, source_key, from_earliest, from_latest, from_circa, to_earliest, to_latest,
                                  to_ongoing, dating_certainty, dating_reason
                           FROM camera_lens_model ORDER BY id""").fetchall()
    text = '\n'.join('|'.join('' if v is None else str(v) for v in r) for r in rows)
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def check_snapshot(folder):
    with open(os.path.join(folder, 'SHA256SUMS'), 'rb') as f:
        sums = f.read()
    expect('sha256 of the snapshot SHA256SUMS', hashlib.sha256(sums).hexdigest(), SNAPSHOT_SUMS)
    for line in sums.decode('utf-8').splitlines():
        digest, name = line.split('  ', 1)
        with open(os.path.join(folder, name), 'rb') as f:
            expect(f'sha256 of {name}', hashlib.sha256(f.read()).hexdigest(), digest)


def migrate(conn, report):
    importer = os.path.join(repo_root(), 'tools', 'importer')
    sys.path.insert(0, importer)
    from lensimport.checks import Importer  # noqa: E402
    from lensimport.export import load_file  # noqa: E402
    from lensimport.review import INFO  # noqa: E402

    folder = os.path.join(importer, 'exports', SNAPSHOT)
    check_snapshot(folder)
    data = load_file(os.path.join(folder, FILE))
    expect(f'records of {FILE}', len(data['records']), RECORDS)
    new_keys = [r['key'] for r in data['records'] if r.get('new')]
    expect('new models in the export', len(new_keys), NEW_MODELS)

    # ── before ──
    expect('models before', one(conn, 'SELECT COUNT(*) FROM camera_lens_model'), MODELS_BEFORE)
    expect('versions before', one(conn, 'SELECT COUNT(*) FROM camera_lens_version'), MODELS_BEFORE)
    expect('lens-producer roles before', one(conn, 'SELECT COUNT(*) FROM camera_lens_producer'), PRODUCERS_BEFORE)
    expect('model dating as at the end of track A (no hand edit since, IA)', dating_digest(conn), DATING_BEFORE)
    q = ','.join('?' * len(new_keys))
    expect('new model keys already in photracs',
           one(conn, f'SELECT COUNT(*) FROM camera_lens_model WHERE source_key IN ({q})', new_keys), 0)
    fuji = one(conn, 'SELECT id FROM photo_equipment_company WHERE source_key = ?', (FUJIFILM,))
    expect('lens-producer roles of Fujifilm before',
           one(conn, 'SELECT COUNT(*) FROM camera_lens_producer WHERE company_id = ?', (fuji,)), 0)

    # ── data: the importer's B1 writer ──
    review = Importer({FILE: data}, conn).run(['B1'], ['B1'])
    counts = review.counts[('B1', FILE)]
    expect('B1 in = stored + skipped', (counts['in'], counts['stored'], counts['skipped']), (RECORDS, RECORDS, 0))
    others = [i for i in review.items if i[2] != INFO]
    expect('review entries other than INFO', others, [])
    lower = [i for i in review.items if 'only a lower bound' in i[4]]
    expect('models where photracs knew only a lower bound', len(lower), LOWER_BOUND_ONLY)

    # ── after ──
    expect('models', one(conn, 'SELECT COUNT(*) FROM camera_lens_model'), RECORDS)
    expect('versions', one(conn, 'SELECT COUNT(*) FROM camera_lens_version'), RECORDS)
    expect('models without exactly one version', one(conn, """SELECT COUNT(*) FROM camera_lens_model m
           WHERE (SELECT COUNT(*) FROM camera_lens_version v WHERE v.model_id = m.id) != 1"""), 0)
    expect('new models with their version <key>/v1', one(conn, f"""SELECT COUNT(*) FROM camera_lens_model m
           JOIN camera_lens_version v ON v.model_id = m.id AND v.source_key = m.source_key || '/v1'
           WHERE m.source_key IN ({q}) AND m.name IS NOT NULL AND m.kind IS NOT NULL AND m.producer_id IS NOT NULL
             AND v.from_earliest IS NULL AND v.dating_certainty = 'UNKNOWN'""", new_keys), NEW_MODELS)
    expect('lens-producer roles', one(conn, 'SELECT COUNT(*) FROM camera_lens_producer'), PRODUCERS_BEFORE + 1)
    expect('new Fujifilm models', one(conn, f"""SELECT COUNT(*) FROM camera_lens_model m
           JOIN camera_lens_producer p ON p.id = m.producer_id WHERE p.company_id = ? AND m.source_key IN ({q})""",
                                      [fuji] + new_keys), 178)
    expect('dating certainty', [tuple(r) for r in conn.execute(
        'SELECT dating_certainty, COUNT(*) FROM camera_lens_model GROUP BY 1 ORDER BY 1')], CERTAINTY_AFTER)
    expect('circa / ongoing / reasons', tuple(conn.execute(
        'SELECT SUM(from_circa), SUM(to_ongoing), COUNT(dating_reason) FROM camera_lens_model').fetchone()),
        (CIRCA, ONGOING, RECORDS))
    expect('models breaking an MDT save rule', one(conn, """SELECT COUNT(*) FROM camera_lens_model
           WHERE from_earliest > from_latest OR to_earliest > to_latest OR from_earliest > to_latest
              OR (to_ongoing AND (to_earliest IS NOT NULL OR to_latest IS NOT NULL))
              OR length(dating_reason) > 255"""), 0)
    expect('model 2361', tuple(conn.execute("""SELECT from_earliest, from_latest, from_circa, to_earliest,
           to_latest, to_ongoing, dating_certainty FROM camera_lens_model WHERE id = 2361""").fetchone()),
           (1964, 1964, 0, 1996, 1996, 0, 'SURE'))
    expect('foreign key check', [tuple(r) for r in conn.execute('PRAGMA foreign_key_check')], [])
    expect('integrity check', [r[0] for r in conn.execute('PRAGMA integrity_check')], ['ok'])

    report += [f'B1 {FILE} ({SNAPSHOT}): in {counts["in"]} = stored {counts["stored"]} + skipped {counts["skipped"]}']
    report += [f'{i[3]}: {i[4]}' for i in review.items]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0041'").fetchone():
        raise Stop('needs V0041')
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
