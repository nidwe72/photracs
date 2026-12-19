#!/usr/bin/env python3
"""V0061 Lens lines and their members: schema and data (lens model update,
phase B10; 2026-12-18; lenses.md L18.11, L18.18, L18.19 B10, L18.33;
decisions LM, SF, ML, LKD, XF P3, UR, IA; Q2, LNP, LNS, LNB of L18.33).

  python3 V0061__lens_lines.py <db> [--dry-run]

One transaction. The screens come with V0062.

 1. Schema (as Hibernate exports the entities; CREATE guarded, the V0056 way):
    - `camera_lens_line` (LM, ML): name NOT NULL, producer_id NOT NULL (the
      company's lens-producer role), kind NOT NULL with the CHECK SERIES /
      SYSTEM / GROUP, parent_id (a GROUP line), from_year, to_year, note,
      source_key (unique index; indexes on producer and parent);
    - `camera_lens_line_member` (LM: stored membership, join entity as the code
      has no @ManyToMany): line_id, model_id NOT NULL; unique pair, index on
      the model.
 2. Data, written by the importer's B10 writer (`tools/importer/lensimport`,
    phase B10) from the full export snapshot `exports/full-2026-12-18/`
    (sha256 of its SHA256SUMS pinned below, every file checked): the 382
    lines of `lines.yaml` (224 SERIES, 130 GROUP, 28 SYSTEM; Q2: what the file
    gives, no target number) with their parents and 3,154 members; the 143
    `system_lines` (XF P3) are the export's sorting of the source's system
    lines: 34 are lines of the file, 104 mounts and 5 Nikon F generations,
    which need no row (counted as placed when the target exists, LNS); the 212
    bauart lines of `construction_types.yaml` are no lines (ML; LNB); the 46
    line rules of the source give nothing (LKD). The record certainty is not
    stored (as B8).

Expected and checked: in = stored + skipped (XF), the review entries and the
change summary; before: the models as B8 left them (id and key, sha256
pinned) and no line yet; after: rows per table, kinds, every parent a GROUP
line of the same producer and no cycle, no dangling row, the CHECK and the
unique pairs (rolled-back savepoints), foreign key and integrity checks. A real
run is refused when the ledger already holds V0061; the ledger row is written
in the same transaction. No config rows are touched (no Db helper). Undo only
by the `_pre_V0061` backup.
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0061'
NAME = 'lens_lines'

SNAPSHOT = 'full-2026-12-18'
SNAPSHOT_SUMS = '0f768e43ed01c83a30f5c3702dc2e0a27c1916d51f7d23a5da60a443d7d4611e'  # sha256 of its SHA256SUMS
FILES = ('lines.yaml', 'construction_types.yaml')
MODELS = 7999
MODELS_DIGEST = 'd9de6802d5c487ede7aebe6bed37e76232caeca035e09c7e8f1ea5f0fc2b7e05'  # sha256 of id | source_key | producer_id of the models after B8
LENS_PRODUCERS = 322
COUNTS = {'lines.yaml': (382, 382, 0), 'lines.yaml system_lines': (143, 143, 0)}  # part -> (in, stored, skipped)
REVIEW_KINDS = {('construction_types.yaml bauart_lines', 'info'): 1, ('lines.yaml', 'conflict'): 6,
                ('lines.yaml', 'info'): 1}
CHANGES = [(
    'line GROUP 130, line SERIES 224, line SYSTEM 28, line with a parent 220, member 3154, '
    'member of another producer (stored, listed) 6, system line placed as generation 5, '
    'system line placed as line 34, system line placed as mount 104')]
ROWS = {'camera_lens_line': 382, 'camera_lens_line_member': 3154}
KINDS = ('SERIES', 'SYSTEM', 'GROUP')


def _in(col, values):
    return f"check (({col} in ({','.join(repr(v) for v in values)})))"


TABLES = {
    'camera_lens_line': [
        ('id', 'integer'), ('name', 'varchar(255) not null'), ('producer_id', 'bigint not null'),
        ('kind', f"varchar(255) not null {_in('kind', KINDS)}"), ('parent_id', 'bigint'), ('from_year', 'integer'),
        ('to_year', 'integer'), ('note', 'varchar(1000)'), ('source_key', 'varchar(255)')],
    'camera_lens_line_member': [
        ('id', 'integer'), ('line_id', 'bigint not null'), ('model_id', 'bigint not null')],
}
INDEXES = [  # (name, table, columns, unique)
    ('uk_camera_lens_line_source_key', 'camera_lens_line', 'source_key', True),
    ('idx_camera_lens_line_producer', 'camera_lens_line', 'producer_id', False),
    ('idx_camera_lens_line_parent', 'camera_lens_line', 'parent_id', False),
    ('uk_camera_lens_line_member', 'camera_lens_line_member', 'line_id,model_id', True),
    ('idx_camera_lens_line_member_model', 'camera_lens_line_member', 'model_id', False),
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


def check_snapshot(folder):
    with open(os.path.join(folder, 'SHA256SUMS'), 'rb') as f:
        sums = f.read()
    expect('sha256 of the snapshot SHA256SUMS', hashlib.sha256(sums).hexdigest(), SNAPSHOT_SUMS)
    for line in sums.decode('utf-8').splitlines():
        digest_, name = line.split('  ', 1)
        with open(os.path.join(folder, name), 'rb') as f:
            expect(f'sha256 of {name}', hashlib.sha256(f.read()).hexdigest(), digest_)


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
    importer = os.path.join(repo_root(), 'tools', 'importer')
    sys.path.insert(0, importer)
    from lensimport.checks import Importer  # noqa: E402
    from lensimport.export import load_file  # noqa: E402

    folder = os.path.join(importer, 'exports', SNAPSHOT)
    check_snapshot(folder)
    files = {name: load_file(os.path.join(folder, name)) for name in FILES}

    # ── before ──
    expect('models before', one(conn, 'SELECT COUNT(*) FROM camera_lens_model'), MODELS)
    expect('the models as B8 left them (id, key, producer; none deleted, re-keyed or moved since)',
           digest(conn, 'SELECT id, source_key, producer_id FROM camera_lens_model ORDER BY id'), MODELS_DIGEST)
    expect('lens-producer roles before', one(conn, 'SELECT COUNT(*) FROM camera_lens_producer'), LENS_PRODUCERS)

    schema(conn, report)

    # ── data: the importer's B10 writer ──
    review = Importer(files, conn).run(['B10'], ['B10'])
    got = {part: (c['in'], c['stored'], c['skipped']) for (ph, part), c in review.counts.items() if ph == 'B10'}
    expect('B10 in / stored / skipped', got, COUNTS)
    kinds = {}
    for it in review.items:
        if it[0] == 'B10':
            kinds[(it[1], it[2])] = kinds.get((it[1], it[2]), 0) + 1
    expect('B10 review entries', dict(sorted(kinds.items())), REVIEW_KINDS)
    changes = [it[4] for it in review.items if it[0] == 'B10' and it[2] == 'info' and it[3] == 'changes']
    expect('B10 changes', changes, CHANGES)

    # ── after ──
    rows = {t: one(conn, f'SELECT COUNT(*) FROM {t}') for t in TABLES}
    report.append('rows: ' + ', '.join(f'{t} {n}' for t, n in rows.items()))
    expect('rows per table', rows, ROWS)
    expect('lines per kind', dict(conn.execute('SELECT kind, COUNT(*) FROM camera_lens_line GROUP BY kind')
                                  .fetchall()), {'GROUP': 130, 'SERIES': 224, 'SYSTEM': 28})
    expect('lens-producer roles after (none created)', one(conn, 'SELECT COUNT(*) FROM camera_lens_producer'),
           LENS_PRODUCERS)
    expect('models in a line', one(conn, 'SELECT COUNT(DISTINCT model_id) FROM camera_lens_line_member'), 2517)
    expect('parents that are not a GROUP line of the same producer', one(conn, """SELECT COUNT(*)
           FROM camera_lens_line l LEFT JOIN camera_lens_line p ON p.id = l.parent_id
           WHERE l.parent_id IS NOT NULL AND (p.id IS NULL OR p.kind <> 'GROUP' OR p.producer_id <> l.producer_id
           OR p.id = l.id)"""), 0)
    expect('GROUP lines with a parent or members', one(conn, """SELECT COUNT(*) FROM camera_lens_line l
           WHERE l.kind = 'GROUP' AND (l.parent_id IS NOT NULL OR EXISTS (SELECT 1 FROM camera_lens_line_member m
           WHERE m.line_id = l.id))"""), 0)
    expect('rows that match nothing', one(conn, """SELECT
           (SELECT COUNT(*) FROM camera_lens_line l WHERE NOT EXISTS (SELECT 1 FROM camera_lens_producer p
              WHERE p.id = l.producer_id))
         + (SELECT COUNT(*) FROM camera_lens_line_member m WHERE NOT EXISTS (SELECT 1 FROM camera_lens_line l
              WHERE l.id = m.line_id) OR NOT EXISTS (SELECT 1 FROM camera_lens_model x WHERE x.id = m.model_id))"""), 0)
    for name, table, cols, unique in INDEXES:
        row = conn.execute("""SELECT l."unique", (SELECT group_concat(name) FROM pragma_index_info(l.name))
                              FROM pragma_index_list(?) l WHERE l.name = ?""", (table, name)).fetchone()
        expect(f'index {name}', tuple(row) if row else None, (1 if unique else 0, cols))
    p = one(conn, 'SELECT MIN(id) FROM camera_lens_producer')
    expect('a line of an unknown kind refused', refused(
        conn, "INSERT INTO camera_lens_line (name, producer_id, kind) VALUES ('x', ?, 'TELE')", (p,)), True)
    expect('a line without a producer refused', refused(
        conn, "INSERT INTO camera_lens_line (name, kind) VALUES ('x', 'SERIES')"), True)
    expect('a second membership of the same model refused', refused(
        conn, 'INSERT INTO camera_lens_line_member (line_id, model_id) SELECT line_id, model_id '
              'FROM camera_lens_line_member LIMIT 1'), True)
    expect('foreign key check', [tuple(r) for r in conn.execute('PRAGMA foreign_key_check')], [])
    expect('integrity check', [r[0] for r in conn.execute('PRAGMA integrity_check')], ['ok'])

    report += [f'B10 {part}: in {c[0]} = stored {c[1]} + skipped {c[2]}' for part, c in got.items()]
    report += [f'B10 changes: {c}' for c in changes]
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
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0060'").fetchone():
        raise Stop('needs V0060')
    if None in (MODELS_DIGEST, LENS_PRODUCERS, COUNTS, REVIEW_KINDS, CHANGES, ROWS) and not dry:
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
