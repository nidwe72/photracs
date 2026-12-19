#!/usr/bin/env python3
"""V0056 Constructions, construction types, features and patents: schema and
data (lens model update, phase B8; 2026-12-18; lenses.md L18.10, L18.18,
L18.19 B8, L18.32 NH, L18.33; decisions LS, SG, CT, PC, MP, NM, EG, MD, VL,
XF P5, NH, UR, IA; CN, CTY, DSG, DTX, EVD of L18.33).

  python3 V0056__constructions_types_patents.py <db> [--dry-run]

One transaction. The screens come with V0057, the model's count columns go
with V0058 (NH contract).

 1. Schema (as Hibernate exports the entities; CREATE guarded, the V0047 way):
    - `camera_lens_construction_type` (CT: one tree table, no parent = main
      type, any depth): name NOT NULL, parent_id, from_year, note,
      source_key (unique index; index on the parent);
    - `camera_lens_feature` (CT, VL): code NOT NULL (unique), name NOT NULL,
      note; the eight features of VL are seeded (SYMMETRIC, AIR_SPACED,
      CEMENTED, CONVERTIBLE_SET, SOFT_FOCUS, ASPHERICAL, ED,
      INTERNAL_FOCUSING);
    - `camera_lens_construction` (LS): name NOT NULL (CN: the design id),
      element_count, group_count, type_id, type_certainty NOT NULL DEFAULT
      'UNKNOWN' with the certainty CHECK, designer varchar(255) (DSG: the
      person text the export gives), note varchar(1000), source_key
      (unique index; index on the type);
    - `camera_lens_construction_feature` (join entity, no @ManyToMany):
      construction_id, feature_id NOT NULL, unique pair, index on the feature;
    - `patent` (SG, MP, XF P5): country and number NOT NULL, kind_code,
      raw_number, assignee, inventor (the export lists joined with "; "),
      filed_date and granted_date (ISO text, as price_date), link
      varchar(1000), note varchar(1000), source_key (unique index);
    - `camera_lens_construction_patent` (MP, NM): construction_id, patent_id
      NOT NULL, example_number varchar(255) (e.g. "2", "Fig. 9"); indexes on
      both;
    - `camera_lens_model_construction` (SG, PC): model_id, construction_id NOT
      NULL, kind NOT NULL with the CHECK OWN_DESIGN / TYPE_EXAMPLE, certainty
      NOT NULL DEFAULT 'UNKNOWN' with the certainty CHECK, note; unique pair,
      index on the construction.
 2. Data, written by the importer's B8 writer (`tools/importer/lensimport`,
    phase B8) from the full export snapshot `exports/full-2026-12-18/`
    (sha256 of its SHA256SUMS pinned below, every file checked): the 53
    construction types with their tree, the 1,244 patents, the 5,276
    constructions (1,347 designs, 3,929 bare ones the export made from the
    catalogue counts) with features, patent links (example numbers) and
    model links; the model-level `construction_type` (53) set on the model's
    own construction where it has no type (GUESSED); the 56 refuted links
    as notes on their models (PC); then the photracs side (EG, NH): a model
    with counts, a type or a real old design text but no own construction
    gets a bare construction `construction:bare:<catalogue id>`; the 93
    real design texts go into the note of the model's own construction(s)
    ("Old photracs design text of <model>: <text>"), the "n/?" (65) and
    "unknown" (69) texts go; every model whose counts differ from all its
    own constructions is listed (the numbers below).
    The script checks first that the count columns of the 7,789 old models
    are exactly as at the end of track A (sha256 pinned, the same in dev,
    snapshot and the end-of-track-A backup) and that no model note changed
    since V0047 / B7 wrote it (sha256 pinned), so nothing is overwritten.

Expected and checked: the counts below (in = stored + skipped, XF), the
review entries, the change summary; after: every model with counts or a
real design text has an own construction, the constructions' counts of the
models listed equal, the CHECKs (rolled-back savepoints), foreign key and
integrity checks clean. A real run is refused when the ledger already holds
V0056; the ledger row is written in the same transaction. No config rows are
touched (no Db helper). Undo only by the `_pre_V0056` backup.
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0056'
NAME = 'constructions_types_patents'

SNAPSHOT = 'full-2026-12-18'
SNAPSHOT_SUMS = '0f768e43ed01c83a30f5c3702dc2e0a27c1916d51f7d23a5da60a443d7d4611e'  # sha256 of its SHA256SUMS
FILES = ('construction_types.yaml', 'patents.yaml', 'constructions.yaml', 'lens_model.yaml')
# sha256 of id | element_count | group_count | elements_groups of the 7,789 old models (end of track A)
OLD_COUNTS_DIGEST = 'c8438a0590dad42c7636052c925bd278868d073cb2499120b52e8f997783cea9'
# sha256 of id | note of all 7,999 models after B7 (V0047) and B6 / B3
NOTES_DIGEST = '5f707a1e5ac5ad8d8f54597d9963de7d7b433c5853e6cd2c7d6186d2f075dbbd'
OLD_MODELS, MODELS = 7789, 7999
COUNTS = {'construction_types.yaml': (53, 53, 0), 'patents.yaml': (1244, 1244, 0), 'constructions.yaml': (5276, 5276, 0), 'lens_model.yaml': (53, 53, 0), 'constructions.yaml refuted_links': (56, 56, 0), 'photracs models': (4960, 4960, 0)}  # part -> (in, stored, skipped)
REVIEW_KINDS = {('construction_types.yaml bauart_lines', 'info'): 1, ('constructions.yaml', 'export conflict'): 828, ('constructions.yaml', 'info'): 1, ('lens_model.yaml', 'export conflict'): 389, ('photracs models', 'conflict'): 22}
CHANGES = [(
    'bare construction for a photracs model (counts) 60, '
    'bare construction for a photracs model (design text) 79, '
    'bare construction for a photracs model (type) 6, construction bare (counts only) 3929, '
    'construction of a design 1347, construction type GUESSED 243, construction type PROBABLE 1141, '
    'construction with a designer 115, construction without a model (target of a refuted link) 56, '
    'design text into the note of its own construction(s) 14, design text n/? dropped 65, '
    'design text unknown dropped 69, feature ASPHERICAL 503, feature ED 169, feature INTERNAL_FOCUSING 65, '
    'model counts = its own construction 4779, model counts differ from its own construction(s), '
    'listed 22, model link OWN_DESIGN 5279, model link TYPE_EXAMPLE 209, '
    'model link evidence left to B12 1445, model type set on its construction (GUESSED) 36, '
    "model type the same as or a parent of its construction's type 11, "
    'model type: the model has no own construction, a bare one carries it 6, patent link 1276, '
    'patent link with an example number 289, patent with a kind code 261, '
    'patent written twice in the source, merged (XF P5) 69, refuted link as a model note 56, '
    'type with a parent 47')]

CERTAINTIES = ('SURE', 'PROBABLE', 'GUESSED', 'UNKNOWN')
LINK_KINDS = ('OWN_DESIGN', 'TYPE_EXAMPLE')
FEATURES = [  # (code, name) of decision VL
    ('SYMMETRIC', 'Symmetric'), ('AIR_SPACED', 'Air-spaced (dialytic)'), ('CEMENTED', 'Cemented'),
    ('CONVERTIBLE_SET', 'Convertible set'), ('SOFT_FOCUS', 'Soft focus'), ('ASPHERICAL', 'Aspherical'),
    ('ED', 'ED glass'), ('INTERNAL_FOCUSING', 'Internal focusing')]


def _in(col, values):
    return f"check (({col} in ({','.join(repr(v) for v in values)})))"


TABLES = {
    'camera_lens_construction_type': [
        ('id', 'integer'), ('name', 'varchar(255) not null'), ('parent_id', 'bigint'), ('from_year', 'integer'),
        ('note', 'varchar(1000)'), ('source_key', 'varchar(255)')],
    'camera_lens_feature': [
        ('id', 'integer'), ('code', 'varchar(255) not null'), ('name', 'varchar(255) not null'),
        ('note', 'varchar(1000)')],
    'camera_lens_construction': [
        ('id', 'integer'), ('name', 'varchar(255) not null'), ('element_count', 'integer'),
        ('group_count', 'integer'), ('type_id', 'bigint'),
        ('type_certainty', f"varchar(255) not null default 'UNKNOWN' {_in('type_certainty', CERTAINTIES)}"),
        ('designer', 'varchar(255)'), ('note', 'varchar(1000)'), ('source_key', 'varchar(255)')],
    'camera_lens_construction_feature': [
        ('id', 'integer'), ('construction_id', 'bigint not null'), ('feature_id', 'bigint not null')],
    'patent': [
        ('id', 'integer'), ('country', 'varchar(255) not null'), ('number', 'varchar(255) not null'),
        ('kind_code', 'varchar(255)'), ('raw_number', 'varchar(255)'), ('assignee', 'varchar(255)'),
        ('inventor', 'varchar(255)'), ('filed_date', 'varchar(255)'), ('granted_date', 'varchar(255)'),
        ('link', 'varchar(1000)'), ('note', 'varchar(1000)'), ('source_key', 'varchar(255)')],
    'camera_lens_construction_patent': [
        ('id', 'integer'), ('construction_id', 'bigint not null'), ('patent_id', 'bigint not null'),
        ('example_number', 'varchar(255)')],
    'camera_lens_model_construction': [
        ('id', 'integer'), ('model_id', 'bigint not null'), ('construction_id', 'bigint not null'),
        ('kind', f"varchar(255) not null {_in('kind', LINK_KINDS)}"),
        ('certainty', f"varchar(255) not null default 'UNKNOWN' {_in('certainty', CERTAINTIES)}"),
        ('note', 'varchar(1000)')],
}
INDEXES = [  # (name, table, columns, unique)
    ('uk_camera_lens_construction_type_source_key', 'camera_lens_construction_type', 'source_key', True),
    ('idx_camera_lens_construction_type_parent', 'camera_lens_construction_type', 'parent_id', False),
    ('uk_camera_lens_feature_code', 'camera_lens_feature', 'code', True),
    ('uk_camera_lens_construction_source_key', 'camera_lens_construction', 'source_key', True),
    ('idx_camera_lens_construction_type', 'camera_lens_construction', 'type_id', False),
    ('uk_camera_lens_construction_feature', 'camera_lens_construction_feature', 'construction_id,feature_id', True),
    ('idx_camera_lens_construction_feature_feature', 'camera_lens_construction_feature', 'feature_id', False),
    ('uk_patent_source_key', 'patent', 'source_key', True),
    ('idx_camera_lens_construction_patent_construction', 'camera_lens_construction_patent', 'construction_id',
     False),
    ('idx_camera_lens_construction_patent_patent', 'camera_lens_construction_patent', 'patent_id', False),
    ('uk_camera_lens_model_construction', 'camera_lens_model_construction', 'model_id,construction_id', True),
    ('idx_camera_lens_model_construction_construction', 'camera_lens_model_construction', 'construction_id',
     False),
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
        digest, name = line.split('  ', 1)
        with open(os.path.join(folder, name), 'rb') as f:
            expect(f'sha256 of {name}', hashlib.sha256(f.read()).hexdigest(), digest)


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
    for code, name in FEATURES:
        conn.execute('INSERT INTO camera_lens_feature (code, name) VALUES (?, ?)', (code, name))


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
    expect('the count columns of the old models as at the end of track A (no hand edit since, IA)',
           digest(conn, """SELECT id, element_count, group_count, elements_groups FROM camera_lens_model
                           WHERE id <= ? ORDER BY id""", (OLD_MODELS,)), OLD_COUNTS_DIGEST)
    expect('no count or design text on the new models of B1',
           one(conn, """SELECT COUNT(*) FROM camera_lens_model WHERE id > ? AND (element_count IS NOT NULL
                        OR group_count IS NOT NULL OR elements_groups IS NOT NULL)""", (OLD_MODELS,)), 0)
    expect('the model notes as B7 / B6 left them', digest(conn, 'SELECT id, note FROM camera_lens_model ORDER BY id'),
           NOTES_DIGEST)
    expect('models with counts / groups / a design text', tuple(conn.execute(
        'SELECT COUNT(element_count), COUNT(group_count), COUNT(elements_groups) FROM camera_lens_model')
        .fetchone()), (4861, 4796, 227))
    counts_before = conn.execute('SELECT id, element_count, group_count, elements_groups FROM camera_lens_model '
                                 'ORDER BY id').fetchall()

    schema(conn, report)

    # ── data: the importer's B8 writer ──
    review = Importer(files, conn).run(['B8'], ['B8'])
    got = {part: (c['in'], c['stored'], c['skipped']) for (ph, part), c in review.counts.items() if ph == 'B8'}
    expect('B8 in / stored / skipped', got, COUNTS)
    kinds = {}
    for it in review.items:
        if it[0] == 'B8':
            kinds[(it[1], it[2])] = kinds.get((it[1], it[2]), 0) + 1
    expect('B8 review entries', dict(sorted(kinds.items())), REVIEW_KINDS)
    changes = [it[4] for it in review.items if it[0] == 'B8' and it[2] == 'info' and it[3] == 'changes']
    expect('B8 changes', changes, CHANGES)

    # ── after ──
    expect('the model count columns unchanged (V0058 drops them)',
           conn.execute('SELECT id, element_count, group_count, elements_groups FROM camera_lens_model ORDER BY id')
           .fetchall(), counts_before)
    report.append('rows: ' + ', '.join(f'{t} {one(conn, f"SELECT COUNT(*) FROM {t}")}' for t in TABLES))
    expect('rows per table', {t: one(conn, f'SELECT COUNT(*) FROM {t}') for t in TABLES}, ROWS)
    expect('constructions: designs / bare ones of the export / bare ones B8 made for photracs models', tuple(
        conn.execute("""SELECT SUM(source_key NOT LIKE 'construction:bare:%'),
           SUM(source_key LIKE 'construction:bare:%' AND id <= (SELECT MIN(id) - 1 + ? FROM camera_lens_construction)),
           SUM(id > (SELECT MIN(id) - 1 + ? FROM camera_lens_construction)) FROM camera_lens_construction""",
                     (EXPORT_CONSTRUCTIONS, EXPORT_CONSTRUCTIONS)).fetchone()), (1347, 3929, 145))
    expect('links whose note keeps the old differing model counts (NHD)', one(
        conn, "SELECT COUNT(*) FROM camera_lens_model_construction WHERE note LIKE 'Old photracs counts of the model: %'"),
        LINKS_WITH_OLD_COUNTS)
    expect('models with counts and no own construction', one(conn, """SELECT COUNT(*) FROM camera_lens_model m
           WHERE (m.element_count IS NOT NULL OR m.group_count IS NOT NULL) AND NOT EXISTS (SELECT 1
           FROM camera_lens_model_construction l WHERE l.model_id = m.id AND l.kind = 'OWN_DESIGN')"""), 0)
    real = [r for r in conn.execute("""SELECT id, name, elements_groups FROM camera_lens_model
                                       WHERE elements_groups IS NOT NULL""")
            if r[2] not in ('unbekannt', '?', 'None') and not (r[2].endswith('/?') and r[2][:-2].isdigit())]
    expect('real design texts', len(real), 93)
    lost = [r[0] for r in real if not conn.execute(
        """SELECT 1 FROM camera_lens_model_construction l JOIN camera_lens_construction c ON c.id = l.construction_id
           WHERE l.model_id = ? AND l.kind = 'OWN_DESIGN' AND instr(c.note, ?) > 0""",
        (r[0], f'Old photracs design text: {r[2].strip()}')).fetchone()]
    expect('real design texts not in the note of an own construction', lost, [])
    expect('models whose counts differ from all their own constructions (listed, NH)', one(conn, """
           SELECT COUNT(*) FROM camera_lens_model m WHERE (m.element_count IS NOT NULL OR m.group_count IS NOT NULL)
           AND NOT EXISTS (SELECT 1 FROM camera_lens_model_construction l JOIN camera_lens_construction c
           ON c.id = l.construction_id WHERE l.model_id = m.id AND l.kind = 'OWN_DESIGN'
           AND c.element_count IS m.element_count AND c.group_count IS m.group_count)"""), DIFFERING)
    expect('type tree without a cycle and every parent known', one(conn, """SELECT COUNT(*)
           FROM camera_lens_construction_type t WHERE t.parent_id IS NOT NULL AND (t.parent_id = t.id OR NOT EXISTS
           (SELECT 1 FROM camera_lens_construction_type p WHERE p.id = t.parent_id))"""), 0)
    expect('links that match nothing', one(conn, """SELECT
           (SELECT COUNT(*) FROM camera_lens_model_construction l WHERE NOT EXISTS (SELECT 1 FROM camera_lens_model m
              WHERE m.id = l.model_id) OR NOT EXISTS (SELECT 1 FROM camera_lens_construction c
              WHERE c.id = l.construction_id))
         + (SELECT COUNT(*) FROM camera_lens_construction_patent l WHERE NOT EXISTS (SELECT 1 FROM patent p
              WHERE p.id = l.patent_id) OR NOT EXISTS (SELECT 1 FROM camera_lens_construction c
              WHERE c.id = l.construction_id))
         + (SELECT COUNT(*) FROM camera_lens_construction_feature l WHERE NOT EXISTS (SELECT 1
              FROM camera_lens_feature f WHERE f.id = l.feature_id) OR NOT EXISTS (SELECT 1
              FROM camera_lens_construction c WHERE c.id = l.construction_id))
         + (SELECT COUNT(*) FROM camera_lens_construction c WHERE c.type_id IS NOT NULL AND NOT EXISTS (SELECT 1
              FROM camera_lens_construction_type t WHERE t.id = c.type_id))"""), 0)
    for name, table, cols, unique in INDEXES:
        row = conn.execute(f"""SELECT l."unique", (SELECT group_concat(name) FROM pragma_index_info(l.name))
                               FROM pragma_index_list(?) l WHERE l.name = ?""", (table, name)).fetchone()
        expect(f'index {name}', tuple(row) if row else None, (1 if unique else 0, cols))
    m = one(conn, 'SELECT MIN(id) FROM camera_lens_model')
    c = one(conn, 'SELECT MIN(id) FROM camera_lens_construction')
    expect('a model link of an unknown kind refused', refused(
        conn, "INSERT INTO camera_lens_model_construction (model_id, construction_id, kind) VALUES (?, ?, 'COPY')",
        (m, c)), True)
    expect('a model link with an unknown certainty refused', refused(
        conn, """INSERT INTO camera_lens_model_construction (model_id, construction_id, kind, certainty)
                 VALUES (?, ?, 'TYPE_EXAMPLE', 'MAYBE')""", (m, c)), True)
    expect('a construction with an unknown type certainty refused', refused(
        conn, "INSERT INTO camera_lens_construction (name, type_certainty) VALUES ('x', 'MAYBE')"), True)
    expect('a construction without a name refused', refused(
        conn, 'INSERT INTO camera_lens_construction (name) VALUES (NULL)'), True)
    expect('a patent without a number refused', refused(
        conn, "INSERT INTO patent (country, number) VALUES ('DE', NULL)"), True)
    expect('a second link of the same model and construction refused', refused(
        conn, """INSERT INTO camera_lens_model_construction (model_id, construction_id, kind)
                 SELECT model_id, construction_id, kind FROM camera_lens_model_construction LIMIT 1"""), True)
    expect('foreign key check', [tuple(r) for r in conn.execute('PRAGMA foreign_key_check')], [])
    expect('integrity check', [r[0] for r in conn.execute('PRAGMA integrity_check')], ['ok'])

    report += [f'B8 {part}: in {c[0]} = stored {c[1]} + skipped {c[2]}' for part, c in got.items()]
    report += [f'B8 changes: {c}' for c in changes]
    return got, kinds


ROWS = {'camera_lens_construction_type': 53, 'camera_lens_feature': 8, 'camera_lens_construction': 5421, 'camera_lens_construction_feature': 737, 'patent': 1244, 'camera_lens_construction_patent': 1276, 'camera_lens_model_construction': 5633}
DIFFERING = 22
EXPORT_CONSTRUCTIONS = 5276
LINKS_WITH_OLD_COUNTS = 24


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0055'").fetchone():
        raise Stop('needs V0055')
    if None in (OLD_COUNTS_DIGEST, NOTES_DIGEST, COUNTS, REVIEW_KINDS, CHANGES, ROWS, DIFFERING, LINKS_WITH_OLD_COUNTS) and not dry:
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
