#!/usr/bin/env python3
"""V0051 Versions, lenses and lens facts: schema and data (lens model update,
phase B3; 2026-12-18; lenses.md L18.5, L18.14, L18.16, L18.19 B3, L18.33;
decisions VK, VF, LF, FK, MD, VT, AN, LN, VN, DS2, VY, YL, VNO, XF P4, UF,
RP, IA, UR, RL and those of the B3 done note).

  python3 V0051__versions_lenses_facts.py <db> [--dry-run]

One transaction. The screens come with V0052.

 1. Schema (as Hibernate exports the entities; CREATE / ADD guarded, the
    V0007 / V0027 way):
    - `camera_lens_version`: weight_g, diameter_mm, length_mm, min_focus_m,
      max_magnification, smallest_aperture (float), aperture_blades
      (integer), rounded_blades (boolean), aperture_scale (F_NUMBER /
      RELATIVE_EXPOSURE, CHECK, empty = not known), hood_id (-> lens_hood);
    - `camera_lens`: aperture_mechanism NOT NULL DEFAULT 'UNKNOWN' with the
      CHECK of the eight values of RL plus UNKNOWN, focus_drive_id (->
      focus_drive), stabilised (boolean, empty = not known),
      often_sold_as_kit NOT NULL DEFAULT 0;
    - `camera_lens_model`: converter_factor (float, LF);
    - `camera_lens_model_name`: version_id (an order code is a name of kind
      CODE on its version, VT);
    - tables `filter_system` (kind with the CHECK of RL, size, name unique),
      `camera_lens_version_filter_system` (version, filter system; unique
      pair), `lens_hood` (code unique, note), `focus_drive` (name unique,
      note), `camera_lens_note` (lens, kind COATING / FINISH / EDITION with
      CHECK, from_year, to_year, text NOT NULL), `camera_lens_price` (price
      when new: version, amount and currency NOT NULL, year, market, note,
      source_id).
 2. Data, written by the importer's B3 writer (`tools/importer/lensimport`,
    phase B3) from the full export snapshot `exports/full-2026-12-18/`
    (sha256 of its SHA256SUMS pinned below, every file checked), files
    `lens.yaml` and `lens_model.yaml` (with `lens_model_dating.yaml` for the
    new models of B1): the counts and the change summary are pinned below.
    The 11,281 lenses whose `replaces` names a photracs lens are that row,
    updated in place with the new key and a source_key_history row (RP); the
    15 old lenses of the exporter's skipped list keep their key and version;
    no lens and no model is deleted; no merge (MV) and no split (the full
    export has none). The 10 export lenses on Fixed of a version that also
    has a Rollei SLX/6000 lens are the parser artefact V0024 deleted (A1a):
    skipped, not made again. The 201 new lenses on the Shutter mount get the
    one UNKNOWN shutter option every Shutter lens has (A4a, decision SO). The unique lens key is dropped while the lenses move
    and created again (it fails on a real collision).
    The script checks first that versions and lenses are exactly as at the
    end of track A plus B1's 210 empty versions (sha256 pinned below), so no
    hand edit is overwritten.

Expected and checked: the counts below (in = stored + skipped, XF), the
review kinds, the numbers after, the CHECKs (rolled-back savepoints),
foreign key and integrity checks clean. A real run is refused when the
ledger already holds V0051; the ledger row is written in the same
transaction. No config rows are touched (no Db helper). Undo only by the
`_pre_V0051` backup.
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0051'
NAME = 'versions_lenses_facts'

SNAPSHOT = 'full-2026-12-18'
SNAPSHOT_SUMS = '0f768e43ed01c83a30f5c3702dc2e0a27c1916d51f7d23a5da60a443d7d4611e'  # sha256 of its SHA256SUMS
FILES = ('lens.yaml', 'lens_model.yaml', 'lens_model_dating.yaml')
# sha256 of the lens and version rows before (see before_digest)
BEFORE_DIGEST = '3c63dab0059ec7dbabc04683de1779e12db27990b3ed8650b0ee507d82c09ed2'
COUNTS = {'lens.yaml': (9252, 9252, 0), 'lens.yaml lenses': (14044, 14034, 10),  # part -> (in, stored, skipped)
          'lens_model.yaml model_wide': (56, 0, 56), 'lens_model.yaml converter_factor': (49, 42, 7)}
REVIEW_KINDS = {('lens.yaml', 'exporter skipped'): 15, ('lens.yaml', 'export conflict'): 2051,
                ('lens.yaml', 'field'): 37, ('lens.yaml', 'info'): 809, ('lens.yaml lenses', 'info'): 141,
                ('lens.yaml lenses', 'field'): 30,
                ('lens.yaml lenses', 'skipped'): 10,
                ('lens_model.yaml model_wide', 'skipped'): 56, ('lens_model.yaml model_wide', 'model-wide'): 56,
                ('lens_model.yaml converter_factor', 'skipped'): 7}
CHANGES = ('Unknown-mount lenses kept on the Unknown mount 666, filter systems created 81, focal dropped (export '
           'UNKNOWN) 141, focus drives created 8, lens notes 1214, lenses created 2753, lenses created on the new Fuji '
           'mounts 363, lenses updated in place (replaces) 11281, models whose dating is not the span of their '
           'versions (listed) 682, order codes 568, prices when new 62, version filters 4170, versions created 1253, '
           'versions updated 7999')

APERTURE_MECHANISMS = ('MANUAL', 'CAMERA_CONTROLLED', 'PRESET', 'AUTOMATIC', 'ROTATING_DISC', 'ELECTROMAGNETIC',
                       'WATERHOUSE', 'IN_SHUTTER', 'UNKNOWN')
FILTER_KINDS = ('SCREW_IN', 'DROP_IN', 'REAR', 'SLIP_ON', 'FRONT', 'SERIES', 'BUILT_IN')
APERTURE_SCALES = ('F_NUMBER', 'RELATIVE_EXPOSURE')
NOTE_KINDS = ('COATING', 'FINISH', 'EDITION')


def _in(col, values):
    return f"check (({col} in ({','.join(repr(v) for v in values)})))"


TABLES = {
    'filter_system': [
        ('id', 'integer'), ('kind', f"varchar(255) not null {_in('kind', FILTER_KINDS)}"), ('size', 'float'),
        ('name', 'varchar(255) not null')],
    'camera_lens_version_filter_system': [
        ('id', 'integer'), ('version_id', 'bigint not null'), ('filter_system_id', 'bigint not null')],
    'lens_hood': [('id', 'integer'), ('code', 'varchar(255) not null'), ('note', 'varchar(1000)')],
    'focus_drive': [('id', 'integer'), ('name', 'varchar(255) not null'), ('note', 'varchar(1000)')],
    'camera_lens_note': [
        ('id', 'integer'), ('lens_id', 'bigint not null'), ('kind', f"varchar(255) not null {_in('kind', NOTE_KINDS)}"),
        ('from_year', 'integer'), ('to_year', 'integer'), ('text', 'varchar(1000) not null')],
    'camera_lens_price': [
        ('id', 'integer'), ('version_id', 'bigint not null'), ('amount', 'float not null'),
        ('currency', 'varchar(255) not null'), ('year', 'integer'), ('market', 'varchar(255)'),
        ('note', 'varchar(1000)'), ('source_id', 'bigint')],
}
COLUMNS = [  # (table, column, DDL)
    ('camera_lens_version', 'weight_g', 'float'),
    ('camera_lens_version', 'diameter_mm', 'float'),
    ('camera_lens_version', 'length_mm', 'float'),
    ('camera_lens_version', 'min_focus_m', 'float'),
    ('camera_lens_version', 'max_magnification', 'float'),
    ('camera_lens_version', 'aperture_blades', 'integer'),
    ('camera_lens_version', 'rounded_blades', 'boolean'),
    ('camera_lens_version', 'smallest_aperture', 'float'),
    ('camera_lens_version', 'aperture_scale', f"varchar(255) {_in('aperture_scale', APERTURE_SCALES)}"),
    ('camera_lens_version', 'hood_id', 'bigint'),
    ('camera_lens', 'aperture_mechanism',
     f"varchar(255) not null default 'UNKNOWN' {_in('aperture_mechanism', APERTURE_MECHANISMS)}"),
    ('camera_lens', 'focus_drive_id', 'bigint'),
    ('camera_lens', 'stabilised', 'boolean'),
    ('camera_lens', 'often_sold_as_kit', 'boolean not null default 0'),
    ('camera_lens_model', 'converter_factor', 'float'),
    ('camera_lens_model_name', 'version_id', 'bigint'),
]
INDEXES = [  # (name, table, columns, unique)
    ('uk_filter_system_name', 'filter_system', 'name', True),
    ('uk_camera_lens_version_filter_system', 'camera_lens_version_filter_system', 'version_id,filter_system_id', True),
    ('idx_camera_lens_version_filter_system_filter', 'camera_lens_version_filter_system', 'filter_system_id', False),
    ('uk_lens_hood_code', 'lens_hood', 'code', True),
    ('uk_focus_drive_name', 'focus_drive', 'name', True),
    ('idx_camera_lens_note_lens', 'camera_lens_note', 'lens_id', False),
    ('idx_camera_lens_price_version', 'camera_lens_price', 'version_id', False),
    ('idx_camera_lens_version_hood', 'camera_lens_version', 'hood_id', False),
    ('idx_camera_lens_focus_drive', 'camera_lens', 'focus_drive_id', False),
    ('idx_camera_lens_model_name_version', 'camera_lens_model_name', 'version_id', False),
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


def digest(conn, sql):
    text = '\n'.join('|'.join('' if v is None else str(v) for v in r) for r in conn.execute(sql))
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def before_digest(conn):
    """The lens and version rows as V0050 left them (the same in dev and snapshot)."""
    return digest(conn, """SELECT 'L', id, mount_id, source_key, application_area, mount_certainty, version_id,
                                  generation_id, name_addition, focal_kind, focal_min, focal_max,
                                  largest_aperture_wide, largest_aperture_tele, from_earliest, from_latest,
                                  from_circa, to_earliest, to_latest, to_ongoing, dating_certainty, dating_reason
                           FROM camera_lens
                           UNION ALL SELECT 'V', id, model_id, source_key, name, note, from_earliest, from_latest,
                                  from_circa, to_earliest, to_latest, to_ongoing, dating_certainty, dating_reason,
                                  NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL
                           FROM camera_lens_version ORDER BY 1, 2""")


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
            report.append(f'{table}.{col}: already there')
        else:
            conn.execute(f'ALTER TABLE {table} ADD COLUMN {col} {ddl}')
    for name, table, cols, unique in INDEXES:
        conn.execute(f'CREATE {"UNIQUE " if unique else ""}INDEX IF NOT EXISTS {name} ON {table} ({cols})')


def rows(conn, sql, args=()):
    return [tuple(r) for r in conn.execute(sql, args)]


def migrate(conn, report):
    importer = os.path.join(repo_root(), 'tools', 'importer')
    sys.path.insert(0, importer)
    from lensimport.checks import Importer  # noqa: E402
    from lensimport.export import load_file  # noqa: E402

    folder = os.path.join(importer, 'exports', SNAPSHOT)
    check_snapshot(folder)
    files = {name: load_file(os.path.join(folder, name)) for name in FILES}

    # ── before ──
    expect('models / versions / lenses before', (one(conn, 'SELECT COUNT(*) FROM camera_lens_model'),
                                                 one(conn, 'SELECT COUNT(*) FROM camera_lens_version'),
                                                 one(conn, 'SELECT COUNT(*) FROM camera_lens')), (7999, 7999, 11296))
    expect('lens and version rows as V0050 left them (no hand edit since the end of track A, IA)',
           before_digest(conn), BEFORE_DIGEST)
    expect('source key history before', one(conn, 'SELECT COUNT(*) FROM source_key_history'), 0)
    shutter_options = rows(conn, 'SELECT * FROM camera_lens_shutter_option ORDER BY id')
    lens_ids = {r[0] for r in conn.execute('SELECT id FROM camera_lens')}
    model_rows = digest(conn, """SELECT id, name, kind, producer_id, source_key, from_earliest, from_latest, from_circa,
                                 to_earliest, to_latest, to_ongoing, dating_certainty, dating_reason
                                 FROM camera_lens_model ORDER BY id""")
    names_before = one(conn, 'SELECT COUNT(*) FROM camera_lens_model_name')

    schema(conn, report)

    # ── data: the importer's B3 writer ──
    review = Importer(files, conn).run(['B3'], ['B3'])
    got = {part: (c['in'], c['stored'], c['skipped']) for (ph, part), c in review.counts.items() if ph == 'B3'}
    expect('B3 in / stored / skipped', got, COUNTS)
    kinds = {}
    for it in review.items:
        if it[0] == 'B3':
            kinds[(it[1], it[2])] = kinds.get((it[1], it[2]), 0) + 1
    expect('B3 review entries', kinds, REVIEW_KINDS)
    changes = [it[4] for it in review.items if it[0] == 'B3' and it[2] == 'info' and it[3] == 'changes']
    expect('B3 changes', changes, [CHANGES])

    # ── after ──
    expect('models, versions, lenses', (one(conn, 'SELECT COUNT(*) FROM camera_lens_model'),
                                        one(conn, 'SELECT COUNT(*) FROM camera_lens_version'),
                                        one(conn, 'SELECT COUNT(*) FROM camera_lens')), (7999, 9252, 14049))
    expect('no lens deleted (every lens id from before still there)',
           len(lens_ids - {r[0] for r in conn.execute('SELECT id FROM camera_lens')}), 0)
    expect('models unchanged (no merge, no split; the model dating stays B1\'s, IA)', digest(
        conn, """SELECT id, name, kind, producer_id, source_key, from_earliest, from_latest, from_circa,
                 to_earliest, to_latest, to_ongoing, dating_certainty, dating_reason
                 FROM camera_lens_model ORDER BY id"""), model_rows)
    # the new lenses on the Shutter mount get the one UNKNOWN option every Shutter lens has since A4a (V0036);
    # B4 replaces it where the export knows the shutter (decision SO, L18.33)
    added = conn.execute("""INSERT INTO camera_lens_shutter_option (lens_id, size_id, certainty)
        SELECT l.id, (SELECT id FROM camera_lens_shutter_size WHERE source_key = 'shutter:unknown:unknown'), 'UNKNOWN'
        FROM camera_lens l JOIN camera_lens_mount m ON m.id = l.mount_id WHERE m.kind = 'SHUTTER'
        AND NOT EXISTS (SELECT 1 FROM camera_lens_shutter_option o WHERE o.lens_id = l.id) ORDER BY l.id""").rowcount
    expect('new Shutter lenses given the unknown option', added, 201)
    report.append(f'{added} new Shutter lenses: one UNKNOWN shutter option each (as A4a)')
    expect('shutter options before unchanged (B4 comes next)',
           rows(conn, f'SELECT * FROM camera_lens_shutter_option WHERE id <= {max(r[0] for r in shutter_options)} ORDER BY id'),
           shutter_options)
    expect('one option per Shutter lens, none on another lens', (
        one(conn, """SELECT COUNT(*) FROM camera_lens l JOIN camera_lens_mount m ON m.id = l.mount_id
                     WHERE m.kind = 'SHUTTER'
                     AND (SELECT COUNT(*) FROM camera_lens_shutter_option o WHERE o.lens_id = l.id) <> 1"""),
        one(conn, """SELECT COUNT(*) FROM camera_lens_shutter_option o JOIN camera_lens l ON l.id = o.lens_id
                     JOIN camera_lens_mount m ON m.id = l.mount_id WHERE m.kind <> 'SHUTTER'"""),
        one(conn, 'SELECT COUNT(*) FROM camera_lens_shutter_option')), (0, 0, 826))
    expect('every lens on a version, mount and generation that exist', one(conn, """SELECT COUNT(*) FROM camera_lens l
           WHERE NOT EXISTS (SELECT 1 FROM camera_lens_version v WHERE v.id = l.version_id)
           OR NOT EXISTS (SELECT 1 FROM camera_lens_mount m WHERE m.id = l.mount_id)
           OR NOT EXISTS (SELECT 1 FROM camera_lens_mount_generation g WHERE g.id = l.generation_id
                          AND g.mount_id = l.mount_id)"""), 0)
    expect('every version of a model that exists, every model with a version /v1', (
        one(conn, """SELECT COUNT(*) FROM camera_lens_version v
                     WHERE NOT EXISTS (SELECT 1 FROM camera_lens_model m WHERE m.id = v.model_id)"""),
        one(conn, """SELECT COUNT(*) FROM camera_lens_model m WHERE NOT EXISTS (SELECT 1 FROM camera_lens_version v
                     WHERE v.model_id = m.id AND v.source_key = m.source_key || '/v1')""")), (0, 0))
    expect('versions without a lens', one(conn, """SELECT COUNT(*) FROM camera_lens_version v
           WHERE NOT EXISTS (SELECT 1 FROM camera_lens l WHERE l.version_id = v.id)"""), 0)
    expect('lens keys: new form / old key kept (exporter skipped)', (
        one(conn, "SELECT COUNT(*) FROM camera_lens WHERE source_key LIKE '%/v%@%'"),
        one(conn, "SELECT COUNT(*) FROM camera_lens WHERE source_key NOT LIKE '%/v%@%'")), (14034, 15))
    expect('source key history of B3 (one row per lens updated in place, RP)', rows(
        conn, "SELECT record_type, phase, COUNT(*) FROM source_key_history GROUP BY 1, 2"), [('LENS', 'B3', 11281)])
    expect('lenses by focal kind', rows(conn, 'SELECT focal_kind, COUNT(*) FROM camera_lens GROUP BY 1 ORDER BY 1'),
           [('RANGE', 686), ('UNIFOCAL', 8985), ('UNKNOWN', 1106), ('VARIOFOCAL', 3272)])
    expect('lenses on the Unknown mount', one(conn, """SELECT COUNT(*) FROM camera_lens l JOIN camera_lens_mount m
           ON m.id = l.mount_id WHERE m.source_key = 'mount:unknown'"""), 801)
    expect('lenses by aperture mechanism (RL)', rows(
        conn, 'SELECT aperture_mechanism, COUNT(*) FROM camera_lens GROUP BY 1 ORDER BY 1'),
           [('AUTOMATIC', 197), ('CAMERA_CONTROLLED', 1476), ('ELECTROMAGNETIC', 29), ('IN_SHUTTER', 4),
            ('MANUAL', 1093), ('PRESET', 355), ('ROTATING_DISC', 41), ('UNKNOWN', 10828), ('WATERHOUSE', 26)])
    expect('lenses by focus drive (RL)', rows(conn, """SELECT f.name, COUNT(*) FROM camera_lens l
           JOIN focus_drive f ON f.id = l.focus_drive_id GROUP BY 1 ORDER BY 1"""),
           [('Coreless ring motor (AF-I)', 4), ('Fixed focus', 10), ('Linear motor', 10), ('Manual helicoid', 107),
            ('Screw drive from the body', 100), ('Stepping motor', 81), ('Ultrasonic micro motor', 4),
            ('Ultrasonic ring motor', 20)])
    expect('focus drives', one(conn, 'SELECT COUNT(*) FROM focus_drive'), 8)
    expect('stabilised known / true, often sold as kit', tuple(conn.execute(
        'SELECT COUNT(stabilised), SUM(stabilised), SUM(often_sold_as_kit) FROM camera_lens').fetchone()),
           (1947, 561, 67))
    expect('lens notes by kind', rows(conn, 'SELECT kind, COUNT(*) FROM camera_lens_note GROUP BY 1 ORDER BY 1'),
           [('COATING', 561), ('EDITION', 266), ('FINISH', 387)])
    expect('version filters by kind (RL)', rows(conn, """SELECT f.kind, COUNT(*) FROM camera_lens_version_filter_system x
           JOIN filter_system f ON f.id = x.filter_system_id GROUP BY 1 ORDER BY 1"""),
           [('BUILT_IN', 4), ('DROP_IN', 75), ('FRONT', 6), ('REAR', 33), ('SCREW_IN', 4037), ('SERIES', 5),
            ('SLIP_ON', 10)])
    expect('filter systems', one(conn, 'SELECT COUNT(*) FROM filter_system'), 81)
    expect('versions with the note "filter kind not given"',
           one(conn, "SELECT COUNT(*) FROM camera_lens_version WHERE note LIKE '%filter kind not given%'"), 89)
    expect('lens hoods / versions with a hood', (one(conn, 'SELECT COUNT(*) FROM lens_hood'),
                                                 one(conn, 'SELECT COUNT(hood_id) FROM camera_lens_version')),
           (1125, 1719))
    expect('order codes (names of kind CODE on their version, VT)', (
        one(conn, "SELECT COUNT(*) FROM camera_lens_model_name WHERE kind = 'CODE'"),
        one(conn, """SELECT COUNT(*) FROM camera_lens_model_name n JOIN camera_lens_version v ON v.id = n.version_id
                     WHERE n.kind = 'CODE' AND v.model_id = n.model_id"""),
        one(conn, 'SELECT COUNT(*) FROM camera_lens_model_name') - names_before), (568, 568, 568))
    expect('prices when new', rows(conn, 'SELECT currency, COUNT(*) FROM camera_lens_price GROUP BY 1 ORDER BY 1'),
           [('EUR', 2), ('JPY', 59), ('USD', 1)])
    expect('version facts filled (weight, min focus, blades, magnification, smallest aperture, rounded blades, '
           'names, notes)', tuple(conn.execute("""SELECT COUNT(weight_g), COUNT(min_focus_m), COUNT(aperture_blades),
           COUNT(max_magnification), COUNT(smallest_aperture), COUNT(rounded_blades), COUNT(name), COUNT(note)
           FROM camera_lens_version""").fetchone()), (4966, 5218, 4255, 2663, 182, 167, 1746, 5565))
    expect('aperture scales', rows(conn, """SELECT aperture_scale, COUNT(*) FROM camera_lens_version
           WHERE aperture_scale IS NOT NULL GROUP BY 1 ORDER BY 1"""), [('F_NUMBER', 2), ('RELATIVE_EXPOSURE', 1)])
    expect('converter factors (LF)', one(conn, 'SELECT COUNT(converter_factor) FROM camera_lens_model'), 42)
    expect('dated versions (from) / with circa end year in the reason', (
        one(conn, 'SELECT COUNT(from_earliest) FROM camera_lens_version'),
        one(conn, "SELECT COUNT(*) FROM camera_lens_version WHERE dating_reason LIKE '%End year c. %'")), (9051, 32))
    expect('long ends (focal to, tele aperture) only on VARIOFOCAL and RANGE lenses', one(conn, """SELECT COUNT(*)
           FROM camera_lens WHERE focal_kind NOT IN ('VARIOFOCAL', 'RANGE')
           AND (focal_max IS NOT NULL OR largest_aperture_tele IS NOT NULL)"""), 0)
    expect('lenses with years (G10: none in the export)', one(
        conn, 'SELECT COUNT(*) FROM camera_lens WHERE from_earliest IS NOT NULL OR to_latest IS NOT NULL'), 0)
    sql = conn.execute("SELECT sql FROM sqlite_master WHERE name = 'uk_camera_lens_key'").fetchone()
    expect('unique lens key created again', sql is not None and 'UNIQUE' in sql[0].upper(), True)
    for name, table, cols, unique in INDEXES:
        row = conn.execute(f"""SELECT l."unique", (SELECT group_concat(name) FROM pragma_index_info(l.name))
                               FROM pragma_index_list(?) l WHERE l.name = ?""", (table, name)).fetchone()
        expect(f'index {name}', tuple(row) if row else None, (1 if unique else 0, cols))
    lens = one(conn, 'SELECT MIN(id) FROM camera_lens')
    v = one(conn, 'SELECT MIN(id) FROM camera_lens_version')
    expect('an unknown aperture mechanism refused', refused(
        conn, "UPDATE camera_lens SET aperture_mechanism = 'MAGIC' WHERE id = ?", (lens,)), True)
    expect('an empty aperture mechanism refused', refused(
        conn, 'UPDATE camera_lens SET aperture_mechanism = NULL WHERE id = ?', (lens,)), True)
    expect('an unknown aperture scale refused', refused(
        conn, "UPDATE camera_lens_version SET aperture_scale = 'T_STOP' WHERE id = ?", (v,)), True)
    expect('an unknown filter kind refused', refused(
        conn, "INSERT INTO filter_system (kind, name) VALUES ('BAYONET', 'x')"), True)
    expect('a filter system name twice refused', refused(
        conn, "INSERT INTO filter_system (kind, size, name) VALUES ('SCREW_IN', 52, 'Screw-in 52 mm')"), True)
    expect('a filter twice on a version refused', refused(
        conn, """INSERT INTO camera_lens_version_filter_system (version_id, filter_system_id)
                 SELECT version_id, filter_system_id FROM camera_lens_version_filter_system LIMIT 1"""), True)
    expect('a lens note of an unknown kind refused', refused(
        conn, "INSERT INTO camera_lens_note (lens_id, kind, text) VALUES (?, 'RUMOUR', 'x')", (lens,)), True)
    expect('a lens note without text refused', refused(
        conn, "INSERT INTO camera_lens_note (lens_id, kind) VALUES (?, 'COATING')", (lens,)), True)
    expect('a price without currency refused', refused(
        conn, 'INSERT INTO camera_lens_price (version_id, amount) VALUES (?, 1)', (v,)), True)
    expect('a hood code twice refused', refused(
        conn, 'INSERT INTO lens_hood (code) SELECT code FROM lens_hood LIMIT 1'), True)
    expect('a second lens with the same key refused', refused(
        conn, """INSERT INTO camera_lens (version_id, mount_id, generation_id, focal_kind, focal_min, application_area)
                 SELECT version_id, mount_id, generation_id, focal_kind, focal_min, application_area
                 FROM camera_lens WHERE id = ?""", (lens,)), True)
    expect('foreign key check', [tuple(r) for r in conn.execute('PRAGMA foreign_key_check')], [])
    expect('integrity check', [r[0] for r in conn.execute('PRAGMA integrity_check')], ['ok'])

    report += [f'B3 {part}: in {c[0]} = stored {c[1]} + skipped {c[2]}' for part, c in got.items()]
    report += [f'B3 changes: {c}' for c in changes]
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
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0050'").fetchone():
        raise Stop('needs V0050')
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
