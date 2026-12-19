#!/usr/bin/env python3
"""V0040 Used-market prices: schema and data (lens model update, phase B5;
2026-12-17; lenses.md L18.13, L18.16, L18.19 B5; decisions MD, MU, XF P6,
UR, IA, KS).

  python3 V0040__market_prices.py <db> [--dry-run]

The user sees nothing yet (the screens come with V0041). One transaction:

 1. Table `camera_lens_market_price` as Hibernate exports the entity
    CameraLensMarketPrice (CREATE ... IF NOT EXISTS, the V0007 way; an
    existing table must be empty and have the intended columns): model
    (required), low and high (required, whole units), currency (required),
    price_date (ISO text), version_text, source; an index on model and on
    source.
 2. The prices, written by the importer's B5 writer
    (`tools/importer/lensimport`, phase B5): knowhowAi `lens-prices/*.yaml`
    is read directly (XF P6, no export file), from its snapshot in git
    `tools/importer/exports/lens-prices-2026-12-17/` (UR; knowhowAi itself
    is not versioned). The script refuses another snapshot: the sha256 of
    the files' SHA256SUMS text is pinned below, so the ledger checksum of
    this script covers the data. One `CameraLensMarketPrice` per entry on
    the model with the entry's key (`lens:<id>`, old keys through
    `source_key_history`, RP), low / high from `used_usd` ("$352–$429", a
    single "$999" gives low = high), currency USD, the date, and one
    `Source` per thelensdb page (key `url:<URL>`, title = the page's lens
    name, link, kind DATABASE; two entries on one page share it, L18.13);
    an entry with `variant: true` keeps its name as `version_text`.

Expected and checked (both DBs hold the same 7,789 models): in 3,877 =
stored 3,766 + skipped 111 (110 models not in photracs and one entry whose
price "$3,9955" is not a price; never guessed); 3,765 sources, all of
kind DATABASE; 272 prices with a version text; every price has a source,
low <= high, currency USD. Before: V0039 applied, `source` empty, no
prices. After: in rolled-back savepoints a price without model, low, high
or currency is refused; PRAGMA foreign_key_check and integrity_check
clean. Any difference stops it with nothing written. A real run is refused
when the ledger already holds V0040; the ledger row is written in the same
transaction. No config rows are touched, so V0019's Db helper is not
copied (as V0036, V0039). Undo only by the `_pre_V0040` backups.
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0040'
NAME = 'market_prices'

TABLE = 'camera_lens_market_price'
COLUMNS = [  # (column, DDL as Hibernate exports the entity)
    ('id', 'integer'),
    ('model_id', 'bigint not null'),
    ('low', 'integer not null'),
    ('high', 'integer not null'),
    ('currency', 'varchar(255) not null'),
    ('price_date', 'varchar(255)'),
    ('version_text', 'varchar(1000)'),
    ('source_id', 'bigint'),
]
INDEXES = [
    ('idx_camera_lens_market_price_model', 'model_id'),
    ('idx_camera_lens_market_price_source', 'source_id'),
]

SNAPSHOT = 'lens-prices-2026-12-17'
SNAPSHOT_SUMS = '1b02f0a894620e1bafb8a668bef4030ce12989fd0a58efefb457fb53c7c30d3f'  # sha256 of its SHA256SUMS
MODELS = 7789
ENTRIES, STORED, SKIPPED, NOT_IN_PHOTRACS = 3877, 3766, 111, 110
SOURCES, VERSION_TEXTS = 3765, 272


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


def table_columns(conn):
    return [r[1] for r in conn.execute(f'PRAGMA table_info({TABLE})')]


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


def migrate(conn, report):
    importer = os.path.join(repo_root(), 'tools', 'importer')
    sys.path.insert(0, importer)
    from lensimport.checks import Importer  # noqa: E402
    from lensimport.export import PRICES, load_prices  # noqa: E402
    from lensimport.review import SKIPPED as SKIP_KIND  # noqa: E402

    folder = os.path.join(importer, 'exports', SNAPSHOT)
    with open(os.path.join(folder, 'SHA256SUMS'), 'rb') as f:
        expect('sha256 of the snapshot SHA256SUMS', hashlib.sha256(f.read()).hexdigest(), SNAPSHOT_SUMS)
    data, sums = load_prices(folder)
    expect('the snapshot files against its SHA256SUMS', hashlib.sha256(sums.encode('utf-8')).hexdigest(),
           SNAPSHOT_SUMS)

    # ── before ──
    expect('models', one(conn, 'SELECT COUNT(*) FROM camera_lens_model'), MODELS)
    expect('sources before', one(conn, 'SELECT COUNT(*) FROM source'), 0)
    have = table_columns(conn)
    if have:
        expect(f'columns of the existing {TABLE}', sorted(have), sorted(c for c, _ in COLUMNS))
        expect(f'rows in the existing {TABLE}', one(conn, f'SELECT COUNT(*) FROM {TABLE}'), 0)
        report.append(f'{TABLE}: already there (empty)')

    # ── schema ──
    conn.execute(f'CREATE TABLE IF NOT EXISTS {TABLE} ('
                 + ', '.join(f'{c} {d}' for c, d in COLUMNS) + ', primary key (id))')
    for name, column in INDEXES:
        conn.execute(f'CREATE INDEX IF NOT EXISTS {name} ON {TABLE} ({column})')

    # ── data: the importer's B5 writer ──
    review = Importer({PRICES: data}, conn).run(['B5'], ['B5'])
    counts = review.counts[('B5', PRICES)]
    expect('B5 in = stored + skipped', (counts['in'], counts['stored'], counts['skipped']),
           (ENTRIES, STORED, SKIPPED))
    reasons = {}
    for (_, _, kind, _, text) in review.items:
        if kind == SKIP_KIND:
            reason = 'model not in photracs' if text == 'model not in photracs' else 'not a price'
            reasons[reason] = reasons.get(reason, 0) + 1
    expect('skip reasons', reasons, {'model not in photracs': NOT_IN_PHOTRACS, 'not a price': SKIPPED - NOT_IN_PHOTRACS})
    others = [i for i in review.items if i[2] != SKIP_KIND]
    expect('other review entries', others, [])

    # ── after ──
    expect(f'columns of {TABLE}', table_columns(conn), [c for c, _ in COLUMNS])
    for name, column in INDEXES:
        row = conn.execute(f"""SELECT l."unique", (SELECT group_concat(name) FROM pragma_index_info(l.name))
                               FROM pragma_index_list(?) l WHERE l.name = ?""", (TABLE, name)).fetchone()
        expect(f'index {name}', tuple(row) if row else None, (0, column))
    expect('prices', one(conn, f'SELECT COUNT(*) FROM {TABLE}'), STORED)
    expect('sources', one(conn, 'SELECT COUNT(*) FROM source'), SOURCES)
    expect('sources by kind', [tuple(r) for r in conn.execute('SELECT kind, COUNT(*) FROM source GROUP BY kind')],
           [('DATABASE', SOURCES)])
    expect('sources not keyed url:https://thelensdb.com/',
           one(conn, "SELECT COUNT(*) FROM source WHERE source_key NOT LIKE 'url:https://thelensdb.com/%' "
                     "OR link IS NULL OR 'url:' || link != source_key OR title IS NULL"), 0)
    expect('sources without a price', one(conn, f"""SELECT COUNT(*) FROM source s
           WHERE NOT EXISTS (SELECT 1 FROM {TABLE} p WHERE p.source_id = s.id)"""), 0)
    expect('prices without source, model or with low > high or currency not USD',
           one(conn, f"""SELECT COUNT(*) FROM {TABLE} p LEFT JOIN source s ON s.id = p.source_id
                         LEFT JOIN camera_lens_model m ON m.id = p.model_id
                         WHERE s.id IS NULL OR m.id IS NULL OR p.low > p.high OR p.low < 0
                            OR p.currency != 'USD' OR p.price_date NOT GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'"""),
           0)
    expect('prices with a version text', one(conn, f'SELECT COUNT(*) FROM {TABLE} WHERE version_text IS NOT NULL'),
           VERSION_TEXTS)
    expect('two prices of one model from one page',
           one(conn, f'SELECT COUNT(*) FROM (SELECT 1 FROM {TABLE} GROUP BY model_id, source_id HAVING COUNT(*) > 1)'),
           0)
    ins = f'INSERT INTO {TABLE} (model_id, low, high, currency) VALUES (?, ?, ?, ?)'
    mid = one(conn, 'SELECT MIN(id) FROM camera_lens_model')
    expect('price without model refused', refused(conn, ins, (None, 1, 2, 'USD')), True)
    expect('price without low refused', refused(conn, ins, (mid, None, 2, 'USD')), True)
    expect('price without high refused', refused(conn, ins, (mid, 1, None, 'USD')), True)
    expect('price without currency refused', refused(conn, ins, (mid, 1, 2, None)), True)
    expect('price with model, low, high and currency accepted', refused(conn, ins, (mid, 1, 2, 'EUR')), False)
    expect('foreign key check', [tuple(r) for r in conn.execute('PRAGMA foreign_key_check')], [])
    expect('integrity check', [r[0] for r in conn.execute('PRAGMA integrity_check')], ['ok'])

    report += [
        f'{TABLE}: created',
        f'B5 {PRICES} ({SNAPSHOT}): in {counts["in"]} = stored {counts["stored"]} + skipped {counts["skipped"]} '
        f'({", ".join(f"{k} {v}" for k, v in sorted(reasons.items()))})',
        f'sources {SOURCES} (kind DATABASE), prices with a version text {VERSION_TEXTS}',
    ] + [f'skipped {key}: {text}' for (_, _, kind, key, text) in review.items
         if kind == SKIP_KIND and text != 'model not in photracs']


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0039'").fetchone():
        raise Stop('needs V0039')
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
