#!/usr/bin/env python3
"""V0054 Company relations with their direction, and the brands of the export
v2 (lens model update, phase B6b; 2026-12-18; lenses.md L18.9, L18.19 B6 /
B6b, L18.33 RDR; decisions WM, MB, RK, PB, BR, IA, UR).

  python3 V0054__company_relation_direction_and_brands.py <db> [--dry-run]

One transaction. The screen change comes with V0055.

knowhowAi delivered `companies.yaml` and `brands.yaml` again (v2,
2026-12-18; snapshot `exports/full-2026-12-18-v2/`, sha256 of its SHA256SUMS
pinned below, every file checked; V0049 keeps reading the v1 files of
`full-2026-12-18/`, which stay as they are). v2 says in its new top-level
field `relation_direction` that the record holding a relation is the acting
party (TAKEOVER buyer -> bought, SPIN_OFF parent -> new firm, CONTRACT client
-> builder, DISTRIBUTION distributor -> maker; MERGER and PARTNER have no
direction); it turned 85 relations round, dropped identical duplicates, added
the 6 rebadging relations as CONTRACT client -> builder and wrote the four
brands v1 had left out.

 1. Schema: `company_relation.directed` boolean NOT NULL DEFAULT 0 (decision
    RDR, L18.33): true = `company` acts on `otherCompany` (the kinds above),
    false = no direction (MERGER, PARTNER) or not known.
 2. Data, written by the importer's B6 writer (`tools/importer/lensimport`,
    phase B6, export v2 mode) from the two v2 files:
    - companies.yaml (in 215 = stored 99 + skipped 116; 12 records carry only
      sources): 5 new companies (Bell International, JK Imaging, MiNT, USC,
      Wittnauer) with 6 names; of the 313 relations 227 are stored the same
      way round (137 of them get `directed`), 80 were stored the other way
      round and are turned round (company and other company swapped, id
      kept, `directed` set), 6 are new (the rebadging CONTRACTs: Wittnauer ->
      Braun, Sears -> USC, Kmart -> Ricoh, Kmart -> Petri, Bell International
      -> Kowa, Promaster -> Chinon); 5 photracs relations are a relation
      seen from the other side that v1 held twice (Agfa / Franka, Agfa /
      Chinon, Gundlach / Manhattan, Ricoh / Pentax, Rollei / Voigtländer):
      removed, a different note (3) appended to the one kept;
    - brands.yaml (in 5 = stored 4 + skipped 1, Voigtländer the same): Contax
      (Carl Zeiss OWNER 1974-, Yashica LICENCE 1974-1983), Kodak (Kodak OWNER
      1892-, JK Imaging LICENCE 2013-), Miranda (Orion / Miranda OWNER
      1957-1976, the Dixons / Cosina use from 1985 as brand note), Rollei
      (Rollei OWNER 1920-, MiNT LICENCE 2024-).
    `maker:emil-busch` has no record in v2 (its relation is now held by Carl
    Zeiss Jena, turned round); the company is a photracs company from
    before (id 76): it stays.
 The script checks first that companies, relations, brands and ownerships
 are exactly as V0049 left them (sha256 pinned below, the same in dev and
 snapshot), so no hand edit is overwritten (IA).

Expected and checked: the counts above (in = stored + skipped, XF), the
review entries by kind and the change summary; after: 454 companies, 867
company names, 313 relations (every directed one of the kinds TAKEOVER,
SPIN_OFF, CONTRACT, DISTRIBUTION, none of MERGER and PARTNER), the 6
rebadging relations, 5 brands with 10 ownerships, no relation of a company to
itself, no directed relation twice (10 MERGER / PARTNER pairs are held from
both sides in v2 as well, each with its own note: kept as the export gives
them), the NOT NULL (rolled-back savepoint), foreign key
and integrity checks clean. A real run is refused when the ledger already
holds V0054; the ledger row is written in the same transaction. No config
rows are touched (no Db helper). Undo only by the `_pre_V0054` backup.
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0054'
NAME = 'company_relation_direction_and_brands'

SNAPSHOT = 'full-2026-12-18-v2'
SNAPSHOT_SUMS = '72c96aae71a1fa5c26f2c4b5171b03d14db249a463fab13cdaee2261f9f54117'  # sha256 of its SHA256SUMS
FILES = ('companies.yaml', 'brands.yaml')
# sha256 of the rows as V0049 left them (see digest)
RELATIONS_DIGEST = '720150205fbad391f24b9e2b8c0cdda417deead938382f898b95f20c8236f75e'
BRANDS_DIGEST = '59dc88cf76c288397c8b41c47970d0dcf83591bfaaa447912771df9bab01d722'
COMPANIES_DIGEST = '9e004630b5064811681509746c9d2f13ed0fa897e901ecd87016aa1f231f96b0'
COUNTS = {'companies.yaml': (215, 99, 116), 'brands.yaml': (5, 4, 1)}  # part -> (in, stored, skipped)
REVIEW_KINDS = {('companies.yaml', 'exporter skipped'): 5, ('companies.yaml', 'info'): 188,
                ('companies.yaml', 'skipped'): 116, ('brands.yaml', 'exporter skipped'): 36,
                ('brands.yaml', 'skipped'): 1}
CHANGES = ('brand 4, brand ownership LICENCE 3, brand ownership OWNER 4, company created 5, company name created 6, '
           'company sources left to B12 150, relation CONTRACT 6, relation direction set 137, relation note of a '
           'removed duplicate appended 3, relation stored from both sides in v1: duplicate removed 5, relation '
           'turned round 80')
DIRECTED = ('CONTRACT', 'DISTRIBUTION', 'SPIN_OFF', 'TAKEOVER')
REBADGING = [('maker:bell-international', 'maker:kowa', 1959), ('maker:kmart', 'maker:petri', 1974),
             ('maker:kmart', 'maker:ricoh', 1967), ('maker:promaster', 'maker:chinon', 1978),
             ('maker:sears', 'maker:usc', 1957), ('maker:wittnauer', 'maker:braun', 1957)]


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
        digest_, name = line.split('  ', 1)
        with open(os.path.join(folder, name), 'rb') as f:
            expect(f'sha256 of {name}', hashlib.sha256(f.read()).hexdigest(), digest_)


def digest(conn, sql):
    text = '\n'.join('|'.join('' if v is None else str(v) for v in r) for r in conn.execute(sql))
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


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


RELATION_KEYS = """SELECT a.source_key, b.source_key, r.kind, r.from_year, r.directed FROM company_relation r
                   JOIN photo_equipment_company a ON a.id = r.company_id
                   JOIN photo_equipment_company b ON b.id = r.other_company_id"""


def migrate(conn, report):
    importer = os.path.join(repo_root(), 'tools', 'importer')
    sys.path.insert(0, importer)
    from lensimport.checks import Importer  # noqa: E402
    from lensimport.export import load_file  # noqa: E402

    folder = os.path.join(importer, 'exports', SNAPSHOT)
    check_snapshot(folder)
    files = {name: load_file(os.path.join(folder, name)) for name in FILES}
    expect('the v2 companies.yaml says the direction', bool(files['companies.yaml'].get('relation_direction')), True)

    # ── before: as V0049 left them (no hand edit, IA) ──
    expect('companies / names / relations / brands / ownerships before', (
        one(conn, 'SELECT COUNT(*) FROM photo_equipment_company'), one(conn, 'SELECT COUNT(*) FROM company_name'),
        one(conn, 'SELECT COUNT(*) FROM company_relation'), one(conn, 'SELECT COUNT(*) FROM brand'),
        one(conn, 'SELECT COUNT(*) FROM brand_ownership')), (449, 861, 312, 1, 3))
    expect('relations as V0049 left them', digest(conn, """SELECT id, company_id, other_company_id, kind, from_year,
           to_year, certainty, note FROM company_relation ORDER BY id"""), RELATIONS_DIGEST)
    expect('brands and ownerships as V0049 left them', digest(conn, """SELECT 'B', id, name, note, source_key, NULL,
           NULL, NULL FROM brand UNION ALL SELECT 'O', id, brand_id, company_id, kind, from_year, to_year,
           certainty || '|' || IFNULL(note, '') FROM brand_ownership ORDER BY 1, 2"""), BRANDS_DIGEST)
    expect('companies as V0049 left them', digest(conn, """SELECT id, name, full_name, founded_year, closed_year,
           source_key, note FROM photo_equipment_company ORDER BY id"""), COMPANIES_DIGEST)
    old_companies = digest(conn, """SELECT id, name, full_name, founded_year, closed_year, source_key, note
                                    FROM photo_equipment_company ORDER BY id""")

    # ── schema ──
    cols = [r[1] for r in conn.execute('PRAGMA table_info(company_relation)')]
    if 'directed' in cols:
        report.append('company_relation.directed: already there')
    else:
        conn.execute('ALTER TABLE company_relation ADD COLUMN directed boolean not null default 0')

    # ── data: the importer's B6 writer on the v2 files ──
    review = Importer(files, conn).run(['B6'], ['B6'])
    got = {part: (c['in'], c['stored'], c['skipped']) for (ph, part), c in review.counts.items() if ph == 'B6'}
    expect('B6 in / stored / skipped', got, COUNTS)
    kinds = {}
    for it in review.items:
        if it[0] == 'B6':
            kinds[(it[1], it[2])] = kinds.get((it[1], it[2]), 0) + 1
    expect('B6 review entries', kinds, REVIEW_KINDS)
    expect('B6 skip reasons', sorted({it[4] for it in review.items if it[0] == 'B6' and it[2] == 'skipped'}),
           ['already in photracs, the same'])
    changes = [it[4] for it in review.items if it[0] == 'B6' and it[2] == 'info' and it[3] == 'changes']
    expect('B6 changes', changes, [CHANGES])

    # ── after ──
    expect('companies / names', (one(conn, 'SELECT COUNT(*) FROM photo_equipment_company'),
                                 one(conn, 'SELECT COUNT(*) FROM company_name')), (454, 867))
    expect('the old companies unchanged', digest(conn, """SELECT id, name, full_name, founded_year, closed_year,
           source_key, note FROM photo_equipment_company WHERE id <= 449 ORDER BY id"""), old_companies)
    expect('new companies', rows(conn, """SELECT source_key, name FROM photo_equipment_company WHERE id > 449
           ORDER BY source_key"""), [('maker:bell-international', 'Bell International Corp.'),
                                     ('maker:jk-imaging', 'JK Imaging'), ('maker:mint', 'MiNT Camera'),
                                     ('maker:usc', 'Pho-Tak Corp. / United States Camera Corp.'),
                                     ('maker:wittnauer', 'Wittnauer')])
    expect('relations by kind and direction', rows(conn, """SELECT kind, directed, COUNT(*) FROM company_relation
           GROUP BY 1, 2 ORDER BY 1, 2"""), [('CONTRACT', 1, 138), ('DISTRIBUTION', 1, 16), ('MERGER', 0, 38),
                                             ('PARTNER', 0, 52), ('SPIN_OFF', 1, 11), ('TAKEOVER', 1, 58)])
    # v2 still holds 10 MERGER / PARTNER relations from both sides (no direction, each side with its own note):
    # stored as the export gives them, listed in the spec (B6b)
    expect('relations held twice (also from the other side): only MERGER / PARTNER pairs / none to itself', (
        rows(conn, """SELECT r.kind, r.directed, COUNT(*) FROM company_relation r WHERE EXISTS (SELECT 1 FROM company_relation s
                     WHERE s.id <> r.id AND s.kind = r.kind AND s.from_year IS r.from_year
                     AND ((s.company_id = r.company_id AND s.other_company_id = r.other_company_id)
                       OR (s.company_id = r.other_company_id AND s.other_company_id = r.company_id)))
                     GROUP BY 1, 2 ORDER BY 1"""),
        one(conn, 'SELECT COUNT(*) FROM company_relation WHERE company_id = other_company_id')),
        ([('MERGER', 0, 16), ('PARTNER', 0, 4)], 0))
    expect('the rebadging relations (client -> builder)', rows(conn, RELATION_KEYS + """
           WHERE r.kind = 'CONTRACT' AND r.note LIKE '%rebadged under the client''s name%' ORDER BY 1, 2"""),
           [(a, b, 'CONTRACT', y, 1) for a, b, y in REBADGING])
    expect('two relations the export turned round', rows(conn, RELATION_KEYS + """
           WHERE (a.source_key, b.source_key) IN (VALUES ('maker:carl-zeiss-jena', 'maker:emil-busch'),
           ('maker:emil-busch', 'maker:carl-zeiss-jena'), ('maker:rollei', 'maker:voigtlaender'),
           ('maker:voigtlaender', 'maker:rollei')) ORDER BY 1"""),
           [('maker:carl-zeiss-jena', 'maker:emil-busch', 'TAKEOVER', 1927, 1),
            ('maker:rollei', 'maker:voigtlaender', 'TAKEOVER', 1972, 1)])
    expect('emil-busch (no v2 record) kept', one(conn, """SELECT COUNT(*) FROM photo_equipment_company
           WHERE id = 76 AND source_key = 'maker:emil-busch'"""), 1)
    expect('brands with their ownerships', rows(conn, """SELECT b.source_key, c.source_key, o.kind, o.from_year,
           o.to_year FROM brand_ownership o JOIN brand b ON b.id = o.brand_id
           JOIN photo_equipment_company c ON c.id = o.company_id ORDER BY b.id, o.id"""), [
        ('brand:voigtlaender', 'maker:voigtlaender', 'OWNER', 1756, 1972),
        ('brand:voigtlaender', 'maker:rollei', 'OWNER', 1972, 1999),
        ('brand:voigtlaender', 'maker:cosina', 'LICENCE', 1999, None),
        ('brand:contax', 'maker:carl-zeiss-oberkochen', 'OWNER', 1974, None),
        ('brand:contax', 'maker:yashica', 'LICENCE', 1974, 1983),
        ('brand:kodak', 'maker:kodak', 'OWNER', 1892, None),
        ('brand:kodak', 'maker:jk-imaging', 'LICENCE', 2013, None),
        ('brand:miranda', 'maker:miranda', 'OWNER', 1957, 1976),
        ('brand:rollei', 'maker:rollei', 'OWNER', 1920, None),
        ('brand:rollei', 'maker:mint', 'LICENCE', 2024, None)])
    expect('brand notes', rows(conn, 'SELECT source_key FROM brand WHERE note IS NOT NULL'), [('brand:miranda',)])
    expect('an empty direction refused', refused(
        conn, 'UPDATE company_relation SET directed = NULL WHERE id = (SELECT MIN(id) FROM company_relation)'), True)
    expect('foreign key check', [tuple(r) for r in conn.execute('PRAGMA foreign_key_check')], [])
    expect('integrity check', [r[0] for r in conn.execute('PRAGMA integrity_check')], ['ok'])

    report += [f'B6 (v2) {part}: in {c[0]} = stored {c[1]} + skipped {c[2]}' for part, c in got.items()]
    report += [f'B6 (v2) changes: {c}' for c in changes]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0053'").fetchone():
        raise Stop('needs V0053')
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
