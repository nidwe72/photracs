"""Phase B5: the used-market prices of knowhowAi lens-prices/*.yaml, read
directly (decision XF P6), on a copy of the UI-test snapshot (which holds
them since V0040)."""
import contextlib
import hashlib
import io
import os
import sqlite3
import unittest

import yaml

from helpers import IMPORTER, TempDir, snapshot_copy

import lens_import
from lensimport import fieldmap
from lensimport.checks import Importer, parse_used_usd
from lensimport.export import PRICES, load_prices
from lensimport.review import CONFLICT, INFO, SKIPPED
from lensimport.store import change_key, connect

SNAPSHOT_PRICES = os.path.join(IMPORTER, 'exports', 'lens-prices-2026-12-17')
MODEL = 'lens:elmarit-r-35mm-f2-8-1964'


def write_prices(folder, maker_files):
    os.makedirs(folder, exist_ok=True)
    for name, body in maker_files.items():
        with open(os.path.join(folder, name), 'w', encoding='utf-8') as f:
            yaml.safe_dump(body, f, allow_unicode=True)
    return folder


def entry(url, used='$100–$200', variant=False, name='Leica Elmarit-R 35mm F/2.8'):
    return {'thelensdb': {'date': '2026-12-04', 'name': name, 'url': url, 'used_usd': used, 'variant': variant}}


def empty_prices(conn):
    conn.execute('DELETE FROM camera_lens_market_price')
    conn.execute('DELETE FROM source')


def prices_of(conn, key):
    return [tuple(r) for r in conn.execute("""
        SELECT p.low, p.high, p.currency, p.price_date, p.version_text, s.source_key, s.title, s.kind
        FROM camera_lens_market_price p JOIN camera_lens_model m ON m.id = p.model_id
        LEFT JOIN source s ON s.id = p.source_id WHERE m.source_key = ? ORDER BY p.id""", (key,))]


class PriceFormatTest(unittest.TestCase):
    def test_ranges_and_single_prices(self):
        self.assertEqual(parse_used_usd('$352–$429'), (352, 429))
        self.assertEqual(parse_used_usd('$999'), (999, 999))
        self.assertEqual(parse_used_usd('$1,250–$12,000'), (1250, 12000))

    def test_what_is_not_a_price(self):
        for bad in ('$3,9955', '$5–$3', '352–429', '', None, '$12.50'):
            with self.assertRaises(ValueError, msg=bad):
                parse_used_usd(bad)

    def test_the_field_map_gives_every_price_field_to_b5(self):
        self.assertEqual(fieldmap.main_phase(PRICES), 'B5')
        for f in ('price_source', 'date', 'name', 'url', 'used_usd', 'variant'):
            self.assertEqual(fieldmap.phase_of(PRICES, 'record', f), 'B5')


class SnapshotTest(unittest.TestCase):
    def test_the_snapshot_is_complete_and_unchanged(self):
        data, sums = load_prices(SNAPSHOT_PRICES)
        with open(os.path.join(SNAPSHOT_PRICES, 'SHA256SUMS'), encoding='utf-8') as f:
            self.assertEqual(sums, f.read())
        self.assertEqual(sums.count('\n'), 174)
        recs = data['records']
        self.assertEqual(len(recs), 3877)
        self.assertEqual({r['price_source'] for r in recs}, {'thelensdb'})
        self.assertEqual(sum(1 for r in recs if r['variant']), 278)
        self.assertEqual(len({r['url'] for r in recs}), 3876)  # one page has two models

    def test_the_full_import_on_an_empty_copy(self):
        with TempDir() as d:
            conn = connect(snapshot_copy(d))
            empty_prices(conn)
            data, _ = load_prices(SNAPSHOT_PRICES)
            review = Importer({PRICES: data}, conn).run(['B5'], ['B5'])
            # V0040 stored 3,766 and skipped 111 (110 models not in photracs); since B1 (V0042) photracs has
            # 109 of those 110 models (new models of the full export), so on today's snapshot 109 more are stored
            self.assertEqual(review.counts[('B5', PRICES)], {'in': 3877, 'stored': 3875, 'skipped': 2})
            skipped = review.of('B5', SKIPPED)
            self.assertEqual([i[3] for i in skipped if i[4] == 'model not in photracs'],
                             ['lens:handevision-handevision-ibelux-40mm-f0.85-2013'])
            self.assertEqual([i[3] for i in skipped if i[4] != 'model not in photracs'],
                             ['lens:mc-rf-rokkor-1600mm-f11-1974'])
            one = lambda sql: conn.execute(sql).fetchone()[0]  # noqa: E731
            self.assertEqual(one('SELECT count(*) FROM camera_lens_market_price'), 3875)
            self.assertEqual(one('SELECT count(*) FROM source'), 3874)
            self.assertEqual(one('SELECT count(*) FROM camera_lens_market_price WHERE version_text IS NOT NULL'), 278)
            # the shared page: two models, one source
            self.assertEqual(one("""SELECT count(*) FROM camera_lens_market_price p JOIN source s ON s.id = p.source_id
                                    WHERE s.link = 'https://thelensdb.com/lenses/kaleinar-5n-100mm-f28-mc'"""), 2)
            self.assertEqual(prices_of(conn, 'lens:1-nikkor-10mm-f2.8-2011'), [
                (115, 400, 'USD', '2026-12-04', 'Nikon 1 Nikkor AW 10mm f/2.8',
                 'url:https://thelensdb.com/lenses/nikon-1-nikkor-aw-10mm-f-2-8', 'Nikon 1 Nikkor AW 10mm f/2.8',
                 'DATABASE')])
            # one import per area (UR): a second run stores nothing
            again = Importer({PRICES: data}, conn).run(['B5'], ['B5'])
            self.assertEqual(again.counts[('B5', PRICES)], {'in': 3877, 'stored': 0, 'skipped': 3877})
            self.assertEqual(one('SELECT count(*) FROM camera_lens_market_price'), 3875)


class WriterTest(unittest.TestCase):
    def test_old_keys_variants_and_existing_sources(self):
        with TempDir() as d:
            conn = connect(snapshot_copy(d))
            empty_prices(conn)
            mid = conn.execute('SELECT id FROM camera_lens_model WHERE source_key = ?', (MODEL,)).fetchone()[0]
            change_key(conn, 'model', mid, MODEL + '-renamed', 'B3')
            conn.execute("INSERT INTO source (title, link, kind, source_key) VALUES "
                         "('Other title', 'https://thelensdb.com/b', 'DATABASE', 'url:https://thelensdb.com/b')")
            folder = write_prices(os.path.join(d, 'p'), {'leitz.yaml': {
                'elmarit-r-35mm-f2-8-1964': entry('https://thelensdb.com/a', '$1,200', variant=True),
                'nowhere-1999': entry('https://thelensdb.com/c'),
            }, 'zeiss.yaml': {'summicron-r-50mm-f2-1964': entry('https://thelensdb.com/b')}, 'empty.yaml': {}})
            data, sums = load_prices(folder)
            self.assertEqual(sums.count('\n'), 3)
            review = Importer({PRICES: data}, conn).run(['B5'], ['B5'])
            self.assertEqual(review.counts[('B5', PRICES)], {'in': 3, 'stored': 2, 'skipped': 1})
            texts = {(i[2], i[3]): i[4] for i in review.items}
            self.assertEqual(texts[(SKIPPED, 'lens:nowhere-1999')], 'model not in photracs')
            self.assertIn(MODEL + '-renamed', texts[(INFO, MODEL)])
            self.assertIn('other title', texts[(CONFLICT, 'url:https://thelensdb.com/b')])
            self.assertEqual(prices_of(conn, MODEL + '-renamed'), [
                (1200, 1200, 'USD', '2026-12-04', 'Leica Elmarit-R 35mm F/2.8', 'url:https://thelensdb.com/a',
                 'Leica Elmarit-R 35mm F/2.8', 'DATABASE')])
            # the existing source is reused and not overwritten; no variant: no version text
            self.assertEqual(prices_of(conn, 'lens:summicron-r-50mm-f2-1964'), [
                (100, 200, 'USD', '2026-12-04', None, 'url:https://thelensdb.com/b', 'Other title', 'DATABASE')])

    def test_cli_dry_run_and_the_snapshot_warning(self):
        with TempDir() as d:
            db = snapshot_copy(d)
            conn = sqlite3.connect(db)
            empty_prices(conn)
            conn.commit()
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = lens_import.main([db, '--prices', SNAPSHOT_PRICES, '--phase', 'B5', '--write', 'B5',
                                         '--dry-run'])
            self.assertEqual(code, 0, out.getvalue())
            with open(os.path.join(SNAPSHOT_PRICES, 'SHA256SUMS'), 'rb') as f:
                digest = hashlib.sha256(f.read()).hexdigest()
            self.assertIn(f'174 files, sha256 of their SHA256SUMS {digest[:16]}', out.getvalue())
            self.assertIn('in  3877 = stored/would store  3875 + skipped    2  ok', out.getvalue())  # since B1
            self.assertNotIn('warning', out.getvalue())
            self.assertEqual(conn.execute('SELECT count(*) FROM camera_lens_market_price').fetchone()[0], 0)
            other = write_prices(os.path.join(d, 'elsewhere'), {'leitz.yaml': {}})
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                lens_import.main([db, '--prices', other, '--phase', 'B5'])
            self.assertIn('is not a snapshot', out.getvalue())


if __name__ == '__main__':
    unittest.main()
