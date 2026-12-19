#!/usr/bin/env python3
"""V0027 Model dating: expand and data (lens model update, phase A2b;
2026-12-17; lenses.md L18.12, L18.18, L18.19; decisions DC, DF, YI, UM2,
MDT, IB; R1 answer Q1).

  python3 V0027__model_dating.py <db> [--dry-run]

Model years become ranges with a certainty; the old `year`, `year_to`
and `doubtful` stay until A2d. One transaction:

 1. camera_lens_model gets the eight dating columns of MDT (PRAGMA
    guard: a column that already exists must have the intended NOT NULL
    and default, else the script stops): from_earliest, from_latest
    (integer), from_circa (boolean NOT NULL DEFAULT 0), to_earliest,
    to_latest (integer), to_ongoing (boolean NOT NULL DEFAULT 0),
    dating_certainty (varchar(255) NOT NULL DEFAULT 'UNKNOWN', CHECK over
    SURE, PROBABLE, GUESSED, UNKNOWN), dating_reason (varchar(255)).
 2. Exact year (6,062): from_earliest = from_latest = year.
    year_to (1,639): to_earliest = to_latest = year_to.
 3. The 1,691 models without a year get the source's year_min / year_max
    (tools/migrations/lenses/lenses.sqlite, sha-pinned below; matched by
    source key lens:<id>) as from_earliest / from_latest (IB). R1 answer
    Q1 (2026-12-17): year_min / year_max bound the year of first
    appearance; with a sourced `to` (the 13 models with year_to),
    from_latest = min(year_max, year_to). It changes two models, the
    Rikenon-P zooms 5273 and 5279 (from 1984-1999 -> 1984-1987, to 1987).
    5 models have only year_min (from_latest empty).
 4. Dating certainty (DF, UM2, YI): not doubtful -> SURE (2,661);
    doubtful with a year -> PROBABLE (3,401); doubtful with a range ->
    GUESSED (1,691); doubtful without any year -> UNKNOWN (36).
    from_circa and to_ongoing stay false; dating_reason stays empty (the
    export adds them, B1).

The script checks the frozen state first (7,789 models, the year / year_to
/ doubtful counts, every yearless model found in the source and the
exact years equal to the source) and the result (the counts per
certainty, earliest = latest for exact years, the MDT save rules
fromEarliest <= fromLatest, toEarliest <= toLatest, fromEarliest <=
toLatest and no ongoing with to years on every model, NULL certainty
refused, a new row gets UNKNOWN / false / false); any difference stops
it with nothing written. A real run is refused when the ledger already
holds V0027; the ledger row is written in the same transaction. No
config rows are touched, so V0019's Db helper is not copied (as V0024).
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0027'
NAME = 'model_dating'

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.normpath(os.path.join(HERE, '../../../../../tools/migrations/lenses/lenses.sqlite'))
SOURCE_SHA256 = '876ece5ec3eb30e711231bc5b351361f5dec6587024988dbfd01220608660402'  # as in sources.sha256

CERTAINTIES = ('SURE', 'PROBABLE', 'GUESSED', 'UNKNOWN')
COLUMNS = [  # name, DDL, notnull, default as in PRAGMA table_info
    ('from_earliest', 'integer', 0, None),
    ('from_latest', 'integer', 0, None),
    ('from_circa', 'boolean not null default 0', 1, '0'),
    ('to_earliest', 'integer', 0, None),
    ('to_latest', 'integer', 0, None),
    ('to_ongoing', 'boolean not null default 0', 1, '0'),
    ('dating_certainty', "varchar(255) not null default 'UNKNOWN' check ((dating_certainty in ("
     + ','.join(f"'{c}'" for c in CERTAINTIES) + ')))', 1, "'UNKNOWN'"),
    ('dating_reason', 'varchar(255)', 0, None),
]

MODELS = 7789
EXACT = 6062
YEAR_TO = 1639
DOUBTFUL = 5128
RANGES = 1691
RANGES_WITH_YEAR_TO = 13
CAPPED = {5273: (1984, 1999, 1987), 5279: (1984, 1999, 1987)}  # id: year_min, year_max, year_to
AFTER = {'SURE': 2661, 'PROBABLE': 3401, 'GUESSED': 1691, 'UNKNOWN': 36}


class Stop(Exception):
    pass


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def one(conn, sql, args=()):
    return conn.execute(sql, args).fetchone()[0]


def check_before(conn):
    got = conn.execute("""SELECT count(*), sum(year IS NOT NULL), sum(year_to IS NOT NULL), sum(doubtful),
                                 sum(year IS NULL AND doubtful = 0), sum(year IS NULL AND year_to IS NOT NULL)
                          FROM camera_lens_model""").fetchone()
    want = (MODELS, EXACT, YEAR_TO, DOUBTFUL, 0, RANGES_WITH_YEAR_TO)
    if got != want:
        raise Stop(f'models before (all, year, year_to, doubtful, yearless not doubtful, yearless with year_to): '
                   f'expected {want}, found {got}')


def add_columns(conn, report):
    have = {r[1]: r for r in conn.execute('PRAGMA table_info(camera_lens_model)')}
    for name, ddl, notnull, default in COLUMNS:
        if name in have:
            col = have[name]
            if col[3] != notnull or col[4] != default:
                raise Stop(f'camera_lens_model.{name} exists but is not as intended: {col}')
            report.append(f'camera_lens_model.{name}: already there')
            continue
        conn.execute(f'ALTER TABLE camera_lens_model ADD COLUMN {name} {ddl}')
    filled = one(conn, """SELECT count(*) FROM camera_lens_model WHERE from_earliest IS NOT NULL
                          OR from_latest IS NOT NULL OR to_earliest IS NOT NULL OR to_latest IS NOT NULL
                          OR from_circa <> 0 OR to_ongoing <> 0 OR dating_certainty <> 'UNKNOWN'
                          OR dating_reason IS NOT NULL""")
    if filled:
        raise Stop(f'{filled} models already have dating values')


def fill(conn, report):
    conn.execute('UPDATE camera_lens_model SET from_earliest = year, from_latest = year WHERE year IS NOT NULL')
    conn.execute('UPDATE camera_lens_model SET to_earliest = year_to, to_latest = year_to WHERE year_to IS NOT NULL')

    src = sqlite3.connect(f'file:{SOURCE}?mode=ro', uri=True)
    source = {f'lens:{r[0]}': (r[1], r[2], r[3], r[4])
              for r in src.execute('SELECT id, year, year_to, year_min, year_max FROM lens')}
    src.close()
    capped = {}
    ranges = 0
    min_only = 0
    for mid, key, year, year_to in conn.execute(
            'SELECT id, source_key, year, year_to FROM camera_lens_model ORDER BY id').fetchall():
        if key not in source:
            raise Stop(f'model {mid}: source key {key!r} not in the source')
        s_year, s_year_to, y_min, y_max = source[key]
        if (year, year_to) != (s_year, s_year_to):
            raise Stop(f'model {mid}: year / year_to {year}/{year_to} differ from the source {s_year}/{s_year_to}')
        if year is not None:
            continue
        if y_min is None:
            if y_max is not None:
                raise Stop(f'model {mid}: year_max without year_min')
            continue
        latest = y_max
        if year_to is not None and y_max is not None and y_max > year_to:   # R1 Q1: min(year_max, to)
            latest = year_to
            capped[mid] = (y_min, y_max, year_to)
        if y_max is None:
            min_only += 1
        conn.execute('UPDATE camera_lens_model SET from_earliest = ?, from_latest = ? WHERE id = ?',
                     (y_min, latest, mid))
        ranges += 1
    if ranges != RANGES:
        raise Stop(f'ranges: expected {RANGES}, found {ranges}')
    if capped != CAPPED:
        raise Stop(f'from latest capped by year_to (R1 Q1): expected {CAPPED}, found {capped}')
    report.append(f'year ranges from the source: {ranges} ({min_only} with year_min only); '
                  f'from_latest capped by year_to (R1 Q1): {sorted(capped)}')

    conn.execute("UPDATE camera_lens_model SET dating_certainty = 'SURE' WHERE doubtful = 0")
    conn.execute("UPDATE camera_lens_model SET dating_certainty = 'PROBABLE' WHERE doubtful = 1 AND year IS NOT NULL")
    conn.execute("""UPDATE camera_lens_model SET dating_certainty = 'GUESSED'
                    WHERE doubtful = 1 AND year IS NULL AND from_earliest IS NOT NULL""")
    # doubtful without any year keeps the default UNKNOWN


def check_after(conn):
    got = dict(conn.execute('SELECT dating_certainty, count(*) FROM camera_lens_model GROUP BY 1').fetchall())
    if got != AFTER:
        raise Stop(f'dating certainties: expected {AFTER}, found {got}')
    checks = {
        'exact year not earliest = latest = year':
            'year IS NOT NULL AND NOT (from_earliest = year AND from_latest = year)',
        'year_to not to earliest = latest = year_to':
            'year_to IS NOT NULL AND NOT (to_earliest = year_to AND to_latest = year_to)',
        'to years without year_to': 'year_to IS NULL AND (to_earliest IS NOT NULL OR to_latest IS NOT NULL)',
        'fromEarliest > fromLatest': 'from_earliest > from_latest',
        'toEarliest > toLatest': 'to_earliest > to_latest',
        'fromEarliest > toLatest': 'from_earliest > to_latest',
        'ongoing with to years': 'to_ongoing <> 0 AND (to_earliest IS NOT NULL OR to_latest IS NOT NULL)',
        'circa or ongoing set': 'from_circa <> 0 OR to_ongoing <> 0',
        'reason set': 'dating_reason IS NOT NULL',
        'GUESSED without from years': "dating_certainty = 'GUESSED' AND from_earliest IS NULL",
        'UNKNOWN with years': "dating_certainty = 'UNKNOWN' AND (from_earliest IS NOT NULL OR to_latest IS NOT NULL)",
    }
    for what, where in checks.items():
        n = one(conn, f'SELECT count(*) FROM camera_lens_model WHERE {where}')
        if n:
            raise Stop(f'{n} models: {what}')
    if one(conn, 'SELECT count(*) FROM camera_lens_model') != MODELS:
        raise Stop('model count changed')
    for mid, (y_min, _, y_to) in CAPPED.items():
        row = conn.execute('SELECT from_earliest, from_latest, to_earliest, to_latest, dating_certainty '
                           'FROM camera_lens_model WHERE id = ?', (mid,)).fetchone()
        if row != (y_min, y_to, y_to, y_to, 'GUESSED'):
            raise Stop(f'model {mid}: {row}')
    row = conn.execute('SELECT from_earliest, from_latest, from_circa, to_earliest, to_latest, to_ongoing, '
                       "dating_certainty, dating_reason FROM camera_lens_model WHERE id = 2361").fetchone()
    if row != (1964, 1964, 0, 1996, 1996, 0, 'SURE', None):
        raise Stop(f'model 2361 (MDT example): {row}')
    # NULL and an unknown certainty are refused; a new row gets the defaults
    mid = one(conn, 'SELECT min(id) FROM camera_lens_model')
    for column, value in (('dating_certainty', None), ('dating_certainty', 'CERTAIN'),
                          ('from_circa', None), ('to_ongoing', None)):
        conn.execute('SAVEPOINT probe')
        try:
            conn.execute(f'UPDATE camera_lens_model SET {column} = ? WHERE id = ?', (value, mid))
            raise Stop(f'{column} {value!r} was accepted')
        except sqlite3.IntegrityError:
            pass
        finally:
            conn.execute('ROLLBACK TO probe')
            conn.execute('RELEASE probe')
    conn.execute('SAVEPOINT probe')
    try:
        conn.execute("INSERT INTO camera_lens_model (name) VALUES ('V0027 probe')")
        new = conn.execute('SELECT from_circa, to_ongoing, dating_certainty FROM camera_lens_model '
                           'WHERE id = last_insert_rowid()').fetchone()
    finally:
        conn.execute('ROLLBACK TO probe')
        conn.execute('RELEASE probe')
    if new != (0, 0, 'UNKNOWN'):
        raise Stop(f'a new model gets {new}, not (0, 0, UNKNOWN)')
    if one(conn, 'SELECT count(*) FROM camera_lens_model') != MODELS:
        raise Stop('the probe row was not rolled back')


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    if sha256_file(SOURCE) != SOURCE_SHA256:
        raise Stop(f'{SOURCE} does not match its pinned checksum')
    conn = sqlite3.connect(path, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0026'").fetchone():
        raise Stop('needs V0026')
    report = []
    conn.execute('BEGIN')
    try:
        check_before(conn)
        add_columns(conn, report)
        fill(conn, report)
        check_after(conn)
        if dry:
            conn.execute('ROLLBACK')
        else:
            conn.execute('INSERT INTO db_migration(version, name, sha256, applied_at) VALUES (?, ?, ?, ?)',
                         (VERSION, NAME, sha256_file(os.path.abspath(__file__)),
                          datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')))
            conn.execute('COMMIT')
    except BaseException:
        conn.execute('ROLLBACK')
        raise
    print('  camera_lens_model: eight dating columns (MDT); exact years 6,062, to years 1,639')
    for line in report:
        print(f'  {line}')
    print('  dating_certainty: SURE 2,661, PROBABLE 3,401, GUESSED 1,691, UNKNOWN 36')
    print(f'{"DRY RUN (nothing written)" if dry else "applied"}: {path}')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv))
    except Stop as e:
        print(f'{VERSION}: {e}', file=sys.stderr)
        sys.exit(2)
