#!/usr/bin/env python3
"""V0047 Model texts, name list and model relations: schema and data (lens
model update, phase B7; 2026-12-18; lenses.md L18.4, L18.11, L18.19 B7;
decisions ND, SF, DS, DS2, MV, LN, IA, UR).

  python3 V0047__model_texts_names_relations.py <db> [--dry-run]

One transaction. The screens come with V0048.

 1. Schema (as Hibernate exports the entities; CREATE / ADD guarded, the
    V0007 / V0027 way):
    - `camera_lens_model`: summary varchar(255) (one English line, DS),
      description varchar(4000) (the English page intro, a long text, DS),
      milestone_reason varchar(1000) (MD);
    - table `camera_lens_model_name` (the name list of ND: model_id and
      name NOT NULL, kind NOT NULL with the CHECK ENGRAVED / CATALOGUE /
      REGIONAL / CODE / FORMER, from_year, to_year, note; index on the
      model);
    - table `camera_lens_model_relation` (SG, WM, MV; L18.11: from_model_id
      NOT NULL = the copy, licensee, rebadge or successor; kind NOT NULL with
      the CHECK LICENSED / UNLICENSED_COPY / BRAND_ONLY / TAKEN_OVER / UNCLEAR
      / SUCCESSOR; to_model_id or only to_company_id, one of the two required
      by a table CHECK; certainty NOT NULL DEFAULT 'UNKNOWN' with the
      certainty CHECK (review 9 F11); note varchar(1000); indexes on from,
      to model and to company).
 2. Data, written by the importer's B7 writer (`tools/importer/lensimport`,
    phase B7) from the full export snapshot `exports/full-2026-12-18/`
    (sha256 of its SHA256SUMS pinned below, every file checked), file
    `lens_model.yaml` (with `lens_model_dating.yaml` for the 210 new models
    of B1, whose state B1 left is checked instead of the baseline):
    - summary on all 7,999 models, description on 2,701 (DS2: placeholder,
      shared and overview intros come empty from the export);
    - the English model note (LN: the rest of the source notes) on 1,340
      models: it fills an empty note; on the 28 models whose photracs note
      holds the old focal / aperture text of V0018 ("Focal: …") it is
      appended after " · " (nothing is lost, nothing overwritten);
    - milestone set on the 9 new models of B1 the export marks (the 653
      old ones agree), milestone reason on 611;
    - names: 579 in the name list (CATALOGUE 351, ENGRAVED 129, REGIONAL
      57, FORMER 42); 6 have a `from` range or circa: earliest year, the
      rest in the name's note;
    - relations: 419 (SUCCESSOR 295, LICENSED 67, BRAND_ONLY 34, UNCLEAR 14,
      UNLICENSED_COPY 7, TAKEN_OVER 2; 13 SUCCESSORs link two models of the
      same name: the 4 same-name groups of DELIVERY.md, whose relation
      certainty is PROBABLE although the note says GUESSED, and 9 Leica R
      lenses): 313 to a model, 106 to only a
      company (`copy_kind` / `design_from` naming only the partner's maker);
      a company equal to the model's producer is not repeated (29); an
      empty certainty is UNKNOWN (29); the relation sources are B12's;
    - names and kinds: the export uses photracs' model names and kinds, none
      differs (ND: a differing one would be listed, never overwritten).
    The script checks first that the B7 columns of the 7,789 old models are
    exactly as at the end of track A (sha256 pinned below, the same in dev,
    snapshot and the end-of-track-A backup), so no hand edit is overwritten.

Expected and checked: the counts below (in = stored + skipped, XF), no
review entry of B7 but the change summary; after: the numbers above, every
relation with a target, no relation to its own model, the summary of every
model, the CHECKs (rolled-back savepoints), foreign key and integrity checks
clean. A real run is refused when the ledger already holds V0047; the ledger
row is written in the same transaction. No config rows are touched (no Db
helper). Undo only by the `_pre_V0047` backup.
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0047'
NAME = 'model_texts_names_relations'

SNAPSHOT = 'full-2026-12-18'
SNAPSHOT_SUMS = '0f768e43ed01c83a30f5c3702dc2e0a27c1916d51f7d23a5da60a443d7d4611e'  # sha256 of its SHA256SUMS
FILES = ('lens_model.yaml', 'lens_model_dating.yaml')
# sha256 of id | name | kind | note | milestone of the 7,789 old models at the end of track A
OLD_MODELS_DIGEST = '741776c0de1180772e112cac6f134b58999e93e10feeddd5ae866f8430967bb8'
OLD_MODELS, MODELS = 7789, 7999
COUNTS = {'lens_model.yaml': (7999, 7999, 0)}  # part -> (in, stored, skipped)
REVIEW_KINDS = {('lens_model.yaml', 'info'): 1}  # the change summary
# the change summary of the B7 writer (one review line)
CHANGES = ("description set 2701, milestone set 9, milestone_reason set 611, name CATALOGUE 351, name ENGRAVED 129, "
           "name FORMER 42, name REGIONAL 57, note appended to photracs' note 28, note set 1312, relation BRAND_ONLY 34, "
           "relation LICENSED 67, relation SUCCESSOR 295, relation TAKEN_OVER 2, relation UNCLEAR 14, "
           "relation UNLICENSED_COPY 7, relation certainty empty -> UNKNOWN 29, relation company = the model's "
           "producer, not repeated 29, relation sources left to B12 147, relation to a model 313, relation to only a "
           "company 106, summary set 7999")
# the same-name groups DELIVERY.md keeps as models with SUCCESSOR (their relation certainty is PROBABLE in
# lens_model.yaml, the note says GUESSED)
SAME_NAME_GROUPS = ('lens:cy-ml-50mm-f2-1981', 'lens:meike-meike-50mm-f1.7-2025',
                    'lens:tamron-80-250mm-f3.8-4.5-qz-250m-1978', 'lens:tamron-85-210mm-f4.5-qz-210m-1978')

NAME_KINDS = ('ENGRAVED', 'CATALOGUE', 'REGIONAL', 'CODE', 'FORMER')
RELATION_KINDS = ('LICENSED', 'UNLICENSED_COPY', 'BRAND_ONLY', 'TAKEN_OVER', 'UNCLEAR', 'SUCCESSOR')
CERTAINTIES = ('SURE', 'PROBABLE', 'GUESSED', 'UNKNOWN')


def _in(col, values):
    return f"check (({col} in ({','.join(repr(v) for v in values)})))"


TABLES = {
    'camera_lens_model_name': [
        ('id', 'integer'), ('model_id', 'bigint not null'), ('name', 'varchar(255) not null'),
        ('kind', f"varchar(255) not null {_in('kind', NAME_KINDS)}"), ('from_year', 'integer'),
        ('to_year', 'integer'), ('note', 'varchar(1000)')],
    'camera_lens_model_relation': [
        ('id', 'integer'), ('from_model_id', 'bigint not null'),
        ('kind', f"varchar(255) not null {_in('kind', RELATION_KINDS)}"), ('to_model_id', 'bigint'),
        ('to_company_id', 'bigint'),
        ('certainty', f"varchar(255) not null default 'UNKNOWN' {_in('certainty', CERTAINTIES)}"),
        ('note', 'varchar(1000)')],
}
TABLE_CHECKS = {'camera_lens_model_relation': ['check ((to_model_id is not null or to_company_id is not null))']}
COLUMNS = [  # (table, column, DDL)
    ('camera_lens_model', 'summary', 'varchar(255)'),
    ('camera_lens_model', 'description', 'varchar(4000)'),
    ('camera_lens_model', 'milestone_reason', 'varchar(1000)'),
]
INDEXES = [  # (name, table, columns, unique)
    ('idx_camera_lens_model_name_model', 'camera_lens_model_name', 'model_id', False),
    ('idx_camera_lens_model_relation_from', 'camera_lens_model_relation', 'from_model_id', False),
    ('idx_camera_lens_model_relation_to_model', 'camera_lens_model_relation', 'to_model_id', False),
    ('idx_camera_lens_model_relation_to_company', 'camera_lens_model_relation', 'to_company_id', False),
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


def old_models_digest(conn):
    rows = conn.execute('SELECT id, name, kind, note, milestone FROM camera_lens_model WHERE id <= ? ORDER BY id',
                        (OLD_MODELS,)).fetchall()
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
                     + ', '.join(f'{c} {d}' for c, d in cols)
                     + ''.join(f', {c}' for c in TABLE_CHECKS.get(table, [])) + ', primary key (id))')
    for table, col, ddl in COLUMNS:
        if col in columns(conn, table):
            expect(f'{table}.{col} empty before', one(conn, f'SELECT COUNT({col}) FROM {table}'), 0)
            report.append(f'{table}.{col}: already there (empty)')
        else:
            conn.execute(f'ALTER TABLE {table} ADD COLUMN {col} {ddl}')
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
    expect('old models (ids up to 7789)', one(conn, 'SELECT COUNT(*) FROM camera_lens_model WHERE id <= ?',
                                              (OLD_MODELS,)), OLD_MODELS)
    expect('name, kind, note, milestone of the old models as at the end of track A (no hand edit since, IA)',
           old_models_digest(conn), OLD_MODELS_DIGEST)
    expect('milestones before', one(conn, 'SELECT COUNT(*) FROM camera_lens_model WHERE milestone'), 653)
    expect('notes before', one(conn, "SELECT COUNT(*) FROM camera_lens_model WHERE note IS NOT NULL AND note != ''"),
           198)
    names_before = conn.execute('SELECT id, name, kind FROM camera_lens_model ORDER BY id').fetchall()
    notes_before = {r[0]: r[1] for r in conn.execute("SELECT id, note FROM camera_lens_model WHERE note != ''")}

    schema(conn, report)

    # ── data: the importer's B7 writer ──
    review = Importer(files, conn).run(['B7'], ['B7'])
    got = {part: (c['in'], c['stored'], c['skipped']) for (ph, part), c in review.counts.items() if ph == 'B7'}
    expect('B7 in / stored / skipped', got, COUNTS)
    kinds = {}
    for it in review.items:
        if it[0] == 'B7':
            kinds[(it[1], it[2])] = kinds.get((it[1], it[2]), 0) + 1
    expect('B7 review entries', kinds, REVIEW_KINDS)
    changes = [it[4] for it in review.items if it[0] == 'B7' and it[2] == 'info' and it[3] == 'changes']
    if CHANGES is not None:
        expect('B7 changes', changes, [CHANGES])

    # ── after ──
    expect('names and kinds of the models unchanged (ND)',
           conn.execute('SELECT id, name, kind FROM camera_lens_model ORDER BY id').fetchall(), names_before)
    expect('models', one(conn, 'SELECT COUNT(*) FROM camera_lens_model'), MODELS)
    expect('models with a summary', one(conn, "SELECT COUNT(*) FROM camera_lens_model WHERE summary != ''"), MODELS)
    expect('models with a description',
           one(conn, "SELECT COUNT(*) FROM camera_lens_model WHERE description != ''"), 2701)
    expect('models with a note', one(conn, "SELECT COUNT(*) FROM camera_lens_model WHERE note != ''"), 198 + 1340 - 28)
    notes_after = {r[0]: r[1] for r in conn.execute("SELECT id, note FROM camera_lens_model WHERE note != ''")}
    appended = [i for i, n in notes_before.items() if notes_after[i] != n]
    expect('notes appended to the old focal / aperture text after " · "',
           (len(appended), all(notes_after[i].startswith(notes_before[i] + ' · ') for i in appended)), (28, True))
    expect('milestones', one(conn, 'SELECT COUNT(*) FROM camera_lens_model WHERE milestone'), 662)
    expect('milestone reasons', one(conn, "SELECT COUNT(*) FROM camera_lens_model WHERE milestone_reason != ''"), 611)
    expect('names by kind', [tuple(r) for r in conn.execute(
        'SELECT kind, COUNT(*) FROM camera_lens_model_name GROUP BY 1 ORDER BY 1')],
           [('CATALOGUE', 351), ('ENGRAVED', 129), ('FORMER', 42), ('REGIONAL', 57)])
    expect('names with a note (a from range or circa)',
           one(conn, 'SELECT COUNT(*) FROM camera_lens_model_name WHERE note IS NOT NULL'), 6)
    expect('relations by kind', [tuple(r) for r in conn.execute(
        'SELECT kind, COUNT(*) FROM camera_lens_model_relation GROUP BY 1 ORDER BY 1')],
           [('BRAND_ONLY', 34), ('LICENSED', 67), ('SUCCESSOR', 295), ('TAKEN_OVER', 2), ('UNCLEAR', 14),
            ('UNLICENSED_COPY', 7)])
    expect('relations to a model / to only a company', tuple(conn.execute(
        """SELECT COUNT(to_model_id), SUM(to_model_id IS NULL AND to_company_id IS NOT NULL)
           FROM camera_lens_model_relation""").fetchone()), (313, 106))
    expect('relations to a model whose company is repeated',
           one(conn, 'SELECT COUNT(*) FROM camera_lens_model_relation WHERE to_model_id IS NOT NULL '
                     'AND to_company_id IS NOT NULL'), 0)
    expect('relations by certainty', [tuple(r) for r in conn.execute(
        'SELECT certainty, COUNT(*) FROM camera_lens_model_relation GROUP BY 1 ORDER BY 1')],
           [('GUESSED', 5), ('PROBABLE', 384), ('SURE', 1), ('UNKNOWN', 29)])
    expect('relations to their own model',
           one(conn, 'SELECT COUNT(*) FROM camera_lens_model_relation WHERE to_model_id = from_model_id'), 0)
    expect('relation ends that match nothing', one(conn, """SELECT COUNT(*) FROM camera_lens_model_relation r
           WHERE NOT EXISTS (SELECT 1 FROM camera_lens_model m WHERE m.id = r.from_model_id)
           OR (r.to_model_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM camera_lens_model m WHERE m.id = r.to_model_id))
           OR (r.to_company_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM photo_equipment_company c
               WHERE c.id = r.to_company_id))"""), 0)
    expect('names whose model matches nothing', one(conn, """SELECT COUNT(*) FROM camera_lens_model_name n
           WHERE NOT EXISTS (SELECT 1 FROM camera_lens_model m WHERE m.id = n.model_id)"""), 0)
    expect('SUCCESSOR between two models of the same name (MV): the 4 same-name groups of DELIVERY.md and 9 '
           'Leica R successors', [r[0] for r in conn.execute("""SELECT a.source_key
           FROM camera_lens_model_relation r JOIN camera_lens_model a ON a.id = r.from_model_id
           JOIN camera_lens_model b ON b.id = r.to_model_id
           WHERE r.kind = 'SUCCESSOR' AND a.name = b.name AND a.source_key IN (?, ?, ?, ?)
           ORDER BY 1""", SAME_NAME_GROUPS)] + [one(conn, """SELECT COUNT(*) FROM camera_lens_model_relation r
           JOIN camera_lens_model a ON a.id = r.from_model_id JOIN camera_lens_model b ON b.id = r.to_model_id
           WHERE r.kind = 'SUCCESSOR' AND a.name = b.name""")], sorted(SAME_NAME_GROUPS) + [13])
    for name, table, cols, unique in INDEXES:
        row = conn.execute(f"""SELECT l."unique", (SELECT group_concat(name) FROM pragma_index_info(l.name))
                               FROM pragma_index_list(?) l WHERE l.name = ?""", (table, name)).fetchone()
        expect(f'index {name}', tuple(row) if row else None, (1 if unique else 0, cols))
    m = one(conn, 'SELECT MIN(id) FROM camera_lens_model')
    expect('a relation without a target refused', refused(
        conn, "INSERT INTO camera_lens_model_relation (from_model_id, kind) VALUES (?, 'SUCCESSOR')", (m,)), True)
    expect('a relation of an unknown kind refused', refused(
        conn, "INSERT INTO camera_lens_model_relation (from_model_id, kind, to_model_id) VALUES (?, 'COPY', ?)",
        (m, m + 1)), True)
    expect('a relation with an unknown certainty refused', refused(
        conn, """INSERT INTO camera_lens_model_relation (from_model_id, kind, to_model_id, certainty)
                 VALUES (?, 'SUCCESSOR', ?, 'MAYBE')""", (m, m + 1)), True)
    expect('a name of an unknown kind refused', refused(
        conn, "INSERT INTO camera_lens_model_name (model_id, name, kind) VALUES (?, 'x', 'NICKNAME')", (m,)), True)
    expect('a name without a name refused', refused(
        conn, "INSERT INTO camera_lens_model_name (model_id, name, kind) VALUES (?, NULL, 'CATALOGUE')", (m,)), True)
    expect('foreign key check', [tuple(r) for r in conn.execute('PRAGMA foreign_key_check')], [])
    expect('integrity check', [r[0] for r in conn.execute('PRAGMA integrity_check')], ['ok'])

    report += [f'B7 {part}: in {c[0]} = stored {c[1]} + skipped {c[2]}' for part, c in got.items()]
    report += [f'B7 changes: {c}' for c in changes]
    report += [f'names {one(conn, "SELECT COUNT(*) FROM camera_lens_model_name")}, '
               f'relations {one(conn, "SELECT COUNT(*) FROM camera_lens_model_relation")}']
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
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0046'").fetchone():
        raise Stop('needs V0046')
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
