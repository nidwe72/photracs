#!/usr/bin/env python3
"""V0049 Companies, company relations, brands and builders: schema and data
(lens model update, phase B6; 2026-12-18; lenses.md L18.9, L18.18, L18.19
B6, L18.32; decisions WM, MB, RK, PB, BR, NH, IA, UR).

  python3 V0049__companies_brands_builders.py <db> [--dry-run]

One transaction. The screens come with V0050.

 1. Schema (as Hibernate exports the entities; CREATE / ADD guarded, the
    V0007 / V0027 way):
    - `photo_equipment_company.note` varchar(4000): the rare relation kinds
      (RK, NH: "design licence", "training", "model for a copy" ...) and the
      record note, one line each;
    - `camera_lens_model.sold_under_id` (the brand a model is sold under,
      WM / PB; index); the export names none, so it stays empty;
    - table `company_relation` (MB, RK: company_id and other_company_id NOT
      NULL, a table CHECK that they differ; kind NOT NULL with the CHECK
      TAKEOVER / MERGER / RENAME / CONTRACT / DISTRIBUTION / SPIN_OFF /
      PARTNER; from_year, to_year; certainty NOT NULL DEFAULT 'UNKNOWN' with
      the certainty CHECK; note varchar(1000); indexes on both companies).
      "Company" is the company whose export record carries the relation, the
      other company is its `to`; who took over whom is said by the note (the
      export is not consistent: "Vivitar -> Hanimex: Hanimex Group buys
      Vivitar", "Agfa -> Rietzschel: Agfa receives Rietzschel's works");
    - table `brand` (pure labels only, PB / BR: name NOT NULL, note,
      source_key with a unique index);
    - table `brand_ownership` (MB: brand_id, company_id NOT NULL, kind NOT
      NULL OWNER / LICENCE, from_year, to_year, certainty NOT NULL DEFAULT
      'UNKNOWN', note; indexes on brand and company);
    - table `camera_lens_model_builder` (PB, WM: model_id NOT NULL,
      company_id or text, one of the two required by a table CHECK; from_year,
      to_year, certainty NOT NULL DEFAULT 'UNKNOWN', note; indexes on model
      and company).
 2. Data, written by the importer's B6 writer (`tools/importer/lensimport`,
    phase B6) from the full export snapshot `exports/full-2026-12-18/`
    (sha256 of its SHA256SUMS pinned below, every file checked), files
    `companies.yaml`, `brands.yaml` and `lens_model.yaml` (with
    `lens_model_dating.yaml` for the 210 new models of B1):
    - companies.yaml (in 211 = stored 211 + skipped 0): 123 new companies
      (`new: true`; name = the export name without the bracketed part,
      L16; full name, founded / closed year, 279 name-history rows);
      Polaroid is marked new but photracs has it with the same name, years
      and names (listed); the 87 photracs companies keep name, full name
      and years (the export gives none for them); 312 company relations
      (CONTRACT 134, TAKEOVER 61, PARTNER 52, MERGER 38, DISTRIBUTION 16,
      SPIN_OFF 11; PROBABLE 310, GUESSED 2; start year only); the 58 rare
      kinds (RK, NH) and 2 record notes as 60 lines of the note of 43
      companies, each rare kind also listed; the 11 brand licences the
      exporter left to brands.yaml are listed, 10 of them are not there
      (e.g. Contax at Yashica 1974): missing, to ask or enter by hand;
    - brands.yaml (in 1 = stored 1 + skipped 0): the brand Voigtländer with
      its owners Voigtländer 1756–1972, Rollei 1972–1999 and its licensee
      Cosina 1999–; the 36 trade brands are the exporter's skipped list and
      stay companies with no brand row (BR);
    - lens_model.yaml (in 7,999 = stored 318 + skipped 7,681): every
      producer equals photracs' (nothing changed); 321 builders on 318
      models (194 a company, 75 a company with its own text such as "Tamron
      (OEM)", 52 a text only; a text equal to the company's name is not
      repeated, 56; a text-only builder whose text is exactly the name of
      one photracs company is linked to it, 49, listed); no model names a
      brand, so "sold under" stays empty.
 The script checks first that the companies and their names are exactly as
 at the end of track A (sha256 pinned below, the same in dev, snapshot and
 the end-of-track-A backup), so no hand edit is overwritten (IA).

Expected and checked: the counts below (in = stored + skipped, XF) and the
review entries by kind; after: the numbers above, no relation of a company to
itself, every reference to an existing row, the CHECKs (rolled-back
savepoints), foreign key and integrity checks clean. A real run is refused
when the ledger already holds V0049; the ledger row is written in the same
transaction. No config rows are touched (no Db helper). Undo only by the
`_pre_V0049` backup.
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0049'
NAME = 'companies_brands_builders'

SNAPSHOT = 'full-2026-12-18'
SNAPSHOT_SUMS = '0f768e43ed01c83a30f5c3702dc2e0a27c1916d51f7d23a5da60a443d7d4611e'  # sha256 of its SHA256SUMS
FILES = ('companies.yaml', 'brands.yaml', 'lens_model.yaml', 'lens_model_dating.yaml')
# sha256 of the companies and of the company names at the end of track A (see companies_digest)
COMPANIES_DIGEST = 'fed71612ef0c7930408de1237edce8f10b2cae2159000bc216bda422fb44ba89'
COMPANIES_BEFORE, COMPANY_NAMES_BEFORE, MODELS = 326, 582, 7999
COUNTS = {'companies.yaml': (211, 211, 0), 'brands.yaml': (1, 1, 0),
          'lens_model.yaml': (7999, 318, 7681)}  # part -> (in, stored, skipped)
REVIEW_KINDS = {('companies.yaml', 'exporter skipped'): 11,  # the brand licences the exporter left to brands.yaml
                ('brands.yaml', 'exporter skipped'): 36,  # the 36 trade brands: stay companies (BR)
                ('companies.yaml', 'info'): 60,  # 58 rare relation kinds (RK), Polaroid marked new, the summary
                ('companies.yaml', 'missing'): 10,  # brand licences said to be in brands.yaml but not there
                ('lens_model.yaml', 'skipped'): 7681,  # producer the same, no builder
                ('lens_model.yaml', 'info'): 49}  # builder texts linked to the company of exactly that name
CHANGES = ("brand 1, brand ownership LICENCE 1, brand ownership OWNER 2, builder as text only 52, builder sources "
           "left to B12 201, builder text = the company's name, not repeated 56, builder text linked to the company of "
           "exactly that name 49, builder to a company 269, company created 123, company name created 279, company "
           "note lines (rare relation kinds) 58, company note lines (record note) 2, company note set 43, company "
           "sources left to B12 162, relation CONTRACT 134, relation DISTRIBUTION 16, relation MERGER 38, relation "
           "PARTNER 52, relation SPIN_OFF 11, relation TAKEOVER 61")

RELATION_KINDS = ('TAKEOVER', 'MERGER', 'RENAME', 'CONTRACT', 'DISTRIBUTION', 'SPIN_OFF', 'PARTNER')
OWNERSHIP_KINDS = ('OWNER', 'LICENCE')
CERTAINTIES = ('SURE', 'PROBABLE', 'GUESSED', 'UNKNOWN')


def _in(col, values):
    return f"check (({col} in ({','.join(repr(v) for v in values)})))"


CERTAINTY_DDL = f"varchar(255) not null default 'UNKNOWN' {_in('certainty', CERTAINTIES)}"
TABLES = {
    'company_relation': [
        ('id', 'integer'), ('company_id', 'bigint not null'), ('other_company_id', 'bigint not null'),
        ('kind', f"varchar(255) not null {_in('kind', RELATION_KINDS)}"), ('from_year', 'integer'),
        ('to_year', 'integer'), ('certainty', CERTAINTY_DDL), ('note', 'varchar(1000)')],
    'brand': [
        ('id', 'integer'), ('name', 'varchar(255) not null'), ('note', 'varchar(1000)'),
        ('source_key', 'varchar(255)')],
    'brand_ownership': [
        ('id', 'integer'), ('brand_id', 'bigint not null'), ('company_id', 'bigint not null'),
        ('kind', f"varchar(255) not null {_in('kind', OWNERSHIP_KINDS)}"), ('from_year', 'integer'),
        ('to_year', 'integer'), ('certainty', CERTAINTY_DDL), ('note', 'varchar(1000)')],
    'camera_lens_model_builder': [
        ('id', 'integer'), ('model_id', 'bigint not null'), ('company_id', 'bigint'), ('text', 'varchar(255)'),
        ('from_year', 'integer'), ('to_year', 'integer'), ('certainty', CERTAINTY_DDL), ('note', 'varchar(1000)')],
}
TABLE_CHECKS = {
    'company_relation': ['check ((company_id <> other_company_id))'],
    'camera_lens_model_builder': ['check ((company_id is not null or text is not null))'],
}
COLUMNS = [  # (table, column, DDL)
    ('photo_equipment_company', 'note', 'varchar(4000)'),
    ('camera_lens_model', 'sold_under_id', 'bigint'),
]
INDEXES = [  # (name, table, columns, unique)
    ('idx_company_relation_company', 'company_relation', 'company_id', False),
    ('idx_company_relation_other', 'company_relation', 'other_company_id', False),
    ('uk_brand_source_key', 'brand', 'source_key', True),
    ('idx_brand_ownership_brand', 'brand_ownership', 'brand_id', False),
    ('idx_brand_ownership_company', 'brand_ownership', 'company_id', False),
    ('idx_camera_lens_model_builder_model', 'camera_lens_model_builder', 'model_id', False),
    ('idx_camera_lens_model_builder_company', 'camera_lens_model_builder', 'company_id', False),
    ('idx_camera_lens_model_sold_under', 'camera_lens_model', 'sold_under_id', False),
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


def companies_digest(conn):
    rows = conn.execute("""SELECT id, name, full_name, founded_year, closed_year, source_key
                           FROM photo_equipment_company ORDER BY id""").fetchall()
    rows += [('name',) + tuple(r) for r in conn.execute(
        'SELECT id, company_id, name, from_year, to_year FROM company_name ORDER BY id')]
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


AFTER = {
    'companies': 449, 'company names': 861, 'companies with a note': 43, 'company note lines': 60,
    'relations by kind': [('CONTRACT', 134), ('DISTRIBUTION', 16), ('MERGER', 38), ('PARTNER', 52), ('SPIN_OFF', 11),
                          ('TAKEOVER', 61)],
    'relations by certainty': [('GUESSED', 2), ('PROBABLE', 310)],
    'relations with a to year': 0,
    'brands': [('brand:voigtlaender', 'Voigtländer')],
    'brand ownerships': [('maker:voigtlaender', 'OWNER', 1756, 1972, 'PROBABLE'),
                         ('maker:rollei', 'OWNER', 1972, 1999, 'PROBABLE'),
                         ('maker:cosina', 'LICENCE', 1999, None, 'PROBABLE')],
    'builders to a company / text only / both': [(194, 52, 75)],
    'models with a builder': 318,
    'builders by certainty': [('GUESSED', 16), ('PROBABLE', 305)],
    'models sold under a brand': 0,
}


def counts_after(conn):
    q = lambda sql: one(conn, sql)
    rows = lambda sql: [tuple(r) for r in conn.execute(sql)]
    return {
        'companies': q('SELECT COUNT(*) FROM photo_equipment_company'),
        'company names': q('SELECT COUNT(*) FROM company_name'),
        'companies with a note': q("SELECT COUNT(*) FROM photo_equipment_company WHERE note != ''"),
        'company note lines': q("""SELECT COALESCE(SUM(LENGTH(note) - LENGTH(REPLACE(note, char(10), '')) + 1), 0)
                                   FROM photo_equipment_company WHERE note != ''"""),
        'relations by kind': rows('SELECT kind, COUNT(*) FROM company_relation GROUP BY 1 ORDER BY 1'),
        'relations by certainty': rows('SELECT certainty, COUNT(*) FROM company_relation GROUP BY 1 ORDER BY 1'),
        'relations with a to year': q('SELECT COUNT(to_year) FROM company_relation'),
        'brands': rows('SELECT source_key, name FROM brand ORDER BY 1'),
        'brand ownerships': rows("""SELECT c.source_key, o.kind, o.from_year, o.to_year, o.certainty
                                    FROM brand_ownership o JOIN photo_equipment_company c ON c.id = o.company_id
                                    ORDER BY o.from_year"""),
        'builders to a company / text only / both': rows("""SELECT SUM(company_id IS NOT NULL AND text IS NULL),
                                    SUM(company_id IS NULL), SUM(company_id IS NOT NULL AND text IS NOT NULL)
                                    FROM camera_lens_model_builder"""),
        'models with a builder': q('SELECT COUNT(DISTINCT model_id) FROM camera_lens_model_builder'),
        'builders by certainty': rows('SELECT certainty, COUNT(*) FROM camera_lens_model_builder GROUP BY 1 ORDER BY 1'),
        'models sold under a brand': q('SELECT COUNT(sold_under_id) FROM camera_lens_model'),
    }


def migrate(conn, report):
    importer = os.path.join(repo_root(), 'tools', 'importer')
    sys.path.insert(0, importer)
    from lensimport.checks import Importer  # noqa: E402
    from lensimport.export import load_file  # noqa: E402

    folder = os.path.join(importer, 'exports', SNAPSHOT)
    check_snapshot(folder)
    files = {name: load_file(os.path.join(folder, name)) for name in FILES}

    # ── before ──
    expect('companies before', one(conn, 'SELECT COUNT(*) FROM photo_equipment_company'), COMPANIES_BEFORE)
    expect('company names before', one(conn, 'SELECT COUNT(*) FROM company_name'), COMPANY_NAMES_BEFORE)
    expect('models before', one(conn, 'SELECT COUNT(*) FROM camera_lens_model'), MODELS)
    digest = companies_digest(conn)
    expect('companies and their names as at the end of track A (no hand edit since, IA)', digest, COMPANIES_DIGEST)
    models_before = conn.execute('SELECT id, name, kind, producer_id FROM camera_lens_model ORDER BY id').fetchall()
    old_companies = conn.execute('SELECT * FROM photo_equipment_company ORDER BY id').fetchall()

    schema(conn, report)

    # ── data: the importer's B6 writer ──
    review = Importer(files, conn).run(['B6'], ['B6'])
    got = {part: (c['in'], c['stored'], c['skipped']) for (ph, part), c in review.counts.items() if ph == 'B6'}
    kinds = {}
    for it in review.items:
        if it[0] == 'B6':
            kinds[(it[1], it[2])] = kinds.get((it[1], it[2]), 0) + 1
    changes = [it[4] for it in review.items if it[0] == 'B6' and it[2] == 'info' and it[3] == 'changes']
    after = counts_after(conn)
    expect('B6 in / stored / skipped', got, COUNTS)
    expect('B6 review entries', kinds, REVIEW_KINDS)
    expect('B6 changes', changes, [CHANGES])
    for what, want in AFTER.items():
        expect(what, after[what], want)

    # ── after ──
    expect('models: name, kind and producer unchanged',
           conn.execute('SELECT id, name, kind, producer_id FROM camera_lens_model ORDER BY id').fetchall(),
           models_before)
    cols = [c for c in old_companies[0].keys()] if old_companies else []
    expect('the photracs companies: name, full name, years and key unchanged',
           [tuple(r[c] for c in cols) for r in conn.execute(
               f'SELECT {", ".join(cols)} FROM photo_equipment_company WHERE id <= ? ORDER BY id',
               (old_companies[-1]['id'],))],
           [tuple(r[c] for c in cols) for r in old_companies])
    expect('new companies without a key', one(conn, 'SELECT COUNT(*) FROM photo_equipment_company WHERE id > ? '
                                                    'AND source_key IS NULL', (old_companies[-1]['id'],)), 0)
    expect('relations to the company itself',
           one(conn, 'SELECT COUNT(*) FROM company_relation WHERE company_id = other_company_id'), 0)
    expect('references that match nothing', one(conn, """SELECT
           (SELECT COUNT(*) FROM company_relation r WHERE NOT EXISTS (SELECT 1 FROM photo_equipment_company c
                WHERE c.id = r.company_id) OR NOT EXISTS (SELECT 1 FROM photo_equipment_company c
                WHERE c.id = r.other_company_id))
         + (SELECT COUNT(*) FROM brand_ownership o WHERE NOT EXISTS (SELECT 1 FROM brand b WHERE b.id = o.brand_id)
                OR NOT EXISTS (SELECT 1 FROM photo_equipment_company c WHERE c.id = o.company_id))
         + (SELECT COUNT(*) FROM camera_lens_model_builder x WHERE NOT EXISTS (SELECT 1 FROM camera_lens_model m
                WHERE m.id = x.model_id) OR (x.company_id IS NOT NULL AND NOT EXISTS (SELECT 1
                FROM photo_equipment_company c WHERE c.id = x.company_id)))
         + (SELECT COUNT(*) FROM company_name n WHERE NOT EXISTS (SELECT 1 FROM photo_equipment_company c
                WHERE c.id = n.company_id))"""), 0)
    expect("builders that are the model's producer", one(conn, """SELECT COUNT(*) FROM camera_lens_model_builder x
           JOIN camera_lens_model m ON m.id = x.model_id JOIN camera_lens_producer p ON p.id = m.producer_id
           WHERE x.company_id = p.company_id"""), 0)
    expect('company source keys unique', one(conn, """SELECT COUNT(*) FROM (SELECT source_key FROM
           photo_equipment_company WHERE source_key IS NOT NULL GROUP BY 1 HAVING COUNT(*) > 1)"""), 0)
    for name, table, cols_, unique in INDEXES:
        row = conn.execute(f"""SELECT l."unique", (SELECT group_concat(name) FROM pragma_index_info(l.name))
                               FROM pragma_index_list(?) l WHERE l.name = ?""", (table, name)).fetchone()
        expect(f'index {name}', tuple(row) if row else None, (1 if unique else 0, cols_))
    c1, c2 = conn.execute('SELECT id FROM photo_equipment_company ORDER BY id LIMIT 2').fetchall()
    c1, c2 = c1[0], c2[0]
    m = one(conn, 'SELECT MIN(id) FROM camera_lens_model')
    b = one(conn, 'SELECT MIN(id) FROM brand')
    expect('a relation of a company to itself refused', refused(
        conn, "INSERT INTO company_relation (company_id, other_company_id, kind) VALUES (?, ?, 'PARTNER')",
        (c1, c1)), True)
    expect('a relation of an unknown kind refused', refused(
        conn, "INSERT INTO company_relation (company_id, other_company_id, kind) VALUES (?, ?, 'LICENCE')",
        (c1, c2)), True)
    expect('a relation with an unknown certainty refused', refused(
        conn, """INSERT INTO company_relation (company_id, other_company_id, kind, certainty)
                 VALUES (?, ?, 'PARTNER', 'MAYBE')""", (c1, c2)), True)
    expect('an ownership of an unknown kind refused', refused(
        conn, "INSERT INTO brand_ownership (brand_id, company_id, kind) VALUES (?, ?, 'TRADE_BRAND')", (b, c1)), True)
    expect('a builder without company and text refused', refused(
        conn, 'INSERT INTO camera_lens_model_builder (model_id) VALUES (?)', (m,)), True)
    expect('a brand without a name refused', refused(conn, 'INSERT INTO brand (name) VALUES (NULL)'), True)
    expect('a second brand with the same key refused', refused(
        conn, "INSERT INTO brand (name, source_key) SELECT 'x', source_key FROM brand WHERE id = ?", (b,)), True)
    expect('foreign key check', [tuple(r) for r in conn.execute('PRAGMA foreign_key_check')], [])
    expect('integrity check', [r[0] for r in conn.execute('PRAGMA integrity_check')], ['ok'])

    report += [f'B6 {part}: in {c[0]} = stored {c[1]} + skipped {c[2]}' for part, c in got.items()]
    report += [f'B6 changes: {c}' for c in changes]
    report += [f'{k}: {v}' for k, v in after.items()]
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
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0048'").fetchone():
        raise Stop('needs V0048')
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
