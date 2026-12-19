#!/usr/bin/env python3
"""V0044 Market prices of the new models (lens model update, B-Run 2, before
phase B2; 2026-12-18; lenses.md L18.16, L18.19 B5 and B1 "Found, open";
decisions MU, XF P6, UR; decided by Claude under AU = B).

  python3 V0044__market_prices_of_new_models.py <db> [--dry-run]

Data only. V0040 (B5) skipped 110 used-market price entries because their
model was not in photracs; 109 of them belong to models that V0042 (B1)
created. This script runs the importer's B5 writer again on the same price
snapshot `tools/importer/exports/lens-prices-2026-12-17/` (sha256 of its
SHA256SUMS pinned below, as in V0040), so exactly these 109 prices are
stored, each with its own thelensdb Source (an existing source is reused,
never overwritten). The B5 writer is idempotent (UR): a model that already
has a price from the same page is "already there", so the 3,766 prices of
V0040 are untouched.

Expected and checked: in 3,877 = stored 109 + skipped 3,768 (3,766 already
there, one model still not in photracs, `handevision-handevision-ibelux-40mm-f0.85-2013`,
and the entry "$3,9955" that is not a price); before 3,766 prices and 3,765
sources, after 3,875 prices and 3,874 sources (6 of the new prices with
a version text); every new price on one of the 210 models of V0042; the prices of V0040 unchanged (sha256 of their rows pinned); no
other review entry; every source still with a price; foreign key and
integrity checks clean. A real run is refused when the ledger already holds
V0044; the ledger row is written in the same transaction. No config rows
are touched (no Db helper). Undo only by the `_pre_V0044` backups.
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0044'
NAME = 'market_prices_of_new_models'

TABLE = 'camera_lens_market_price'
SNAPSHOT = 'lens-prices-2026-12-17'
SNAPSHOT_SUMS = '1b02f0a894620e1bafb8a668bef4030ce12989fd0a58efefb457fb53c7c30d3f'  # sha256 of its SHA256SUMS
ENTRIES, STORED = 3877, 109
ALREADY, NOT_IN_PHOTRACS, NOT_A_PRICE = 3766, 1, 1
PRICES_BEFORE, SOURCES_BEFORE = 3766, 3765
SOURCES_AFTER = 3874
STILL_MISSING = 'lens:handevision-handevision-ibelux-40mm-f0.85-2013'
# sha256 of the V0040 price rows (all columns, ordered by id) before this script
PRICES_DIGEST = 'b2009fa74b1823773b7d195388e916fbd4807c415059cf9e0e5e0c4cd78ee519'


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


def digest(conn, where='1'):
    rows = conn.execute(f"""SELECT id, model_id, low, high, currency, price_date, version_text, source_id
                            FROM {TABLE} WHERE {where} ORDER BY id""").fetchall()
    text = '\n'.join('|'.join('' if v is None else str(v) for v in r) for r in rows)
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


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
    expect('prices before', one(conn, f'SELECT COUNT(*) FROM {TABLE}'), PRICES_BEFORE)
    expect('sources before', one(conn, 'SELECT COUNT(*) FROM source'), SOURCES_BEFORE)
    max_before = one(conn, f'SELECT MAX(id) FROM {TABLE}')
    before = digest(conn)
    if PRICES_DIGEST is not None:
        expect('the V0040 prices (sha256)', before, PRICES_DIGEST)

    # ── data: the importer's B5 writer, a second time ──
    review = Importer({PRICES: data}, conn).run(['B5'], ['B5'])
    counts = review.counts[('B5', PRICES)]
    expect('B5 in = stored + skipped', (counts['in'], counts['stored'], counts['skipped']),
           (ENTRIES, STORED, ENTRIES - STORED))
    reasons = {}
    missing = []
    for (_, _, kind, key, text) in review.items:
        if kind == SKIP_KIND:
            if text == 'the model has a price from this page already':
                reason = 'already there'
            elif text == 'model not in photracs':
                reason = 'model not in photracs'
                missing.append(key)
            else:
                reason = 'not a price'
            reasons[reason] = reasons.get(reason, 0) + 1
    expect('skip reasons', reasons, {'already there': ALREADY, 'model not in photracs': NOT_IN_PHOTRACS,
                                     'not a price': NOT_A_PRICE})
    expect('the model still not in photracs', missing, [STILL_MISSING])
    others = [i for i in review.items if i[2] != SKIP_KIND]
    expect('other review entries', others, [])

    # ── after ──
    expect('prices', one(conn, f'SELECT COUNT(*) FROM {TABLE}'), PRICES_BEFORE + STORED)
    expect('the V0040 prices unchanged', digest(conn, f'id <= {max_before}'), before)
    expect('new prices not on a model of V0042 (a model with /v1 and no lens)', one(conn, f"""
           SELECT COUNT(*) FROM {TABLE} p WHERE p.id > ? AND (p.model_id <= 7789 OR EXISTS (
             SELECT 1 FROM camera_lens l JOIN camera_lens_version v ON v.id = l.version_id
             WHERE v.model_id = p.model_id))""", (max_before,)), 0)
    sources = one(conn, 'SELECT COUNT(*) FROM source')
    if SOURCES_AFTER is not None:
        expect('sources', sources, SOURCES_AFTER)
    expect('sources without a price', one(conn, f"""SELECT COUNT(*) FROM source s
           WHERE NOT EXISTS (SELECT 1 FROM {TABLE} p WHERE p.source_id = s.id)"""), 0)
    expect('new prices without source or with low > high or currency not USD',
           one(conn, f"""SELECT COUNT(*) FROM {TABLE} p LEFT JOIN source s ON s.id = p.source_id
                         WHERE p.id > ? AND (s.id IS NULL OR p.low > p.high OR p.low < 0 OR p.currency != 'USD'
                            OR p.price_date NOT GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]')""",
               (max_before,)), 0)
    expect('two prices of one model from one page',
           one(conn, f'SELECT COUNT(*) FROM (SELECT 1 FROM {TABLE} GROUP BY model_id, source_id HAVING COUNT(*) > 1)'),
           0)
    expect('foreign key check', [tuple(r) for r in conn.execute('PRAGMA foreign_key_check')], [])
    expect('integrity check', [r[0] for r in conn.execute('PRAGMA integrity_check')], ['ok'])

    texts = one(conn, f'SELECT COUNT(*) FROM {TABLE} WHERE id > ? AND version_text IS NOT NULL', (max_before,))
    report += [
        f'B5 {PRICES} ({SNAPSHOT}) again: in {counts["in"]} = stored {counts["stored"]} + skipped '
        f'{counts["skipped"]} ({", ".join(f"{k} {v}" for k, v in sorted(reasons.items()))})',
        f'prices {PRICES_BEFORE} -> {PRICES_BEFORE + STORED}, sources {SOURCES_BEFORE} -> {sources}, '
        f'new prices with a version text {texts}, V0040 prices sha256 {before}',
    ]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0043'").fetchone():
        raise Stop('needs V0043')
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
