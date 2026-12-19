"""The importer on a copy of the UI-test snapshot (with V0039): key history
(RP), hand edits (IA), the B0 writer, the review list and the pilot run."""
import contextlib
import importlib.util
import io
import os
import sqlite3
import unittest

from helpers import MIGRATIONS_APP, PILOT, TempDir, snapshot_copy, write_export

import lens_import
from lensimport.checks import Importer
from lensimport.export import load_dir
from lensimport.review import CONFLICT, HAND_EDIT, MISSING, MODEL_WIDE, SKIPPED, UNMATCHED
from lensimport.store import Baseline, change_key, connect, has_table, history_lookup, key_kind, write_source

_spec = importlib.util.spec_from_file_location('V0051', os.path.join(
    MIGRATIONS_APP, 'A0051__versions_lenses_facts.py'))
V0051 = importlib.util.module_from_spec(_spec)  # its schema() gives the snapshot copy the B3 tables
_spec.loader.exec_module(V0051)
_spec = importlib.util.spec_from_file_location('V0059', os.path.join(
    MIGRATIONS_APP, 'A0059__lens_setup_data.py'))
V0059 = importlib.util.module_from_spec(_spec)  # its schema() gives the snapshot copy the B9 tables
_spec.loader.exec_module(V0059)
_spec = importlib.util.spec_from_file_location('V0061', os.path.join(
    MIGRATIONS_APP, 'A0061__lens_lines.py'))
V0061 = importlib.util.module_from_spec(_spec)  # its schema() gives the snapshot copy the B10 tables
_spec.loader.exec_module(V0061)

MODEL = 'lens:elmarit-r-35mm-f2-8-1964'
OLD_LENS = f'{MODEL}@leica-r'
B5_SOURCES = 3874  # the thelensdb pages of the market prices (V0040, phase B5, and V0044)


def run_cli(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = lens_import.main(list(args))
    return code, out.getvalue()


def undo_b3_of_the_elmarit(conn, commit=False):
    """Puts the Elmarit-R 35 mm back as it was before B3 (V0051): one version /v1 without facts and the one
    lens OLD_LENS (id 3485) on generation leica-r#unknown, no key history for it; so the tests of the
    key change and of the B3 writer start from photracs' old state."""
    versions = [r[0] for r in conn.execute('SELECT id FROM camera_lens_version WHERE source_key LIKE ?',
                                           (f'{MODEL}/v%',))]
    marks = ','.join('?' * len(versions))
    lenses = [r[0] for r in conn.execute(f'SELECT id FROM camera_lens WHERE version_id IN ({marks}) AND id <> 3485',
                                         versions)]
    lmarks = ','.join('?' * len(lenses))
    for sql, args in [
            (f'DELETE FROM camera_lens_note WHERE lens_id IN ({lmarks}) OR lens_id = 3485', lenses),
            (f'DELETE FROM camera_lens_shutter_option WHERE lens_id IN ({lmarks})', lenses),
            (f'DELETE FROM camera_lens WHERE id IN ({lmarks})', lenses),
            (f'DELETE FROM camera_lens_version_filter_system WHERE version_id IN ({marks})', versions),
            (f'DELETE FROM camera_lens_price WHERE version_id IN ({marks})', versions),
            (f'DELETE FROM camera_lens_model_name WHERE version_id IN ({marks})', versions),
            ("DELETE FROM camera_lens_version WHERE source_key LIKE ? AND source_key <> ?", (f'{MODEL}/v%', f'{MODEL}/v1')),
            ("DELETE FROM source_key_history WHERE record_type = 'LENS' AND record_id = 3485", ()),
            ('''UPDATE camera_lens SET source_key = ?, version_id = (SELECT id FROM camera_lens_version WHERE source_key = ?),
                generation_id = (SELECT id FROM camera_lens_mount_generation WHERE source_key = 'leica-r#unknown'),
                aperture_mechanism = 'UNKNOWN', focus_drive_id = NULL WHERE id = 3485''', (OLD_LENS, f'{MODEL}/v1')),
            ('''UPDATE camera_lens_version SET name = NULL, note = NULL, weight_g = NULL, diameter_mm = NULL,
                length_mm = NULL, min_focus_m = NULL, max_magnification = NULL, aperture_blades = NULL,
                rounded_blades = NULL, smallest_aperture = NULL, aperture_scale = NULL, hood_id = NULL,
                from_earliest = NULL, from_latest = NULL, to_earliest = NULL, to_latest = NULL,
                dating_certainty = 'UNKNOWN', dating_reason = NULL WHERE source_key = ?''', (f'{MODEL}/v1',))]:
        conn.execute(sql, list(args))
    if commit:
        conn.commit()


class StoreTest(unittest.TestCase):
    def test_key_kinds(self):
        self.assertEqual(key_kind(MODEL), 'model')
        self.assertEqual(key_kind(f'{MODEL}/v3'), 'version')
        self.assertEqual(key_kind(f'{MODEL}/v3@leica-r#3-cam'), 'lens')
        self.assertEqual(key_kind(OLD_LENS), 'lens')
        self.assertEqual(key_kind('leica-r#rom'), 'generation')
        self.assertEqual(key_kind('shutter:copal'), 'shutter')
        self.assertEqual(key_kind('shutter:copal:3'), 'shutter_size')
        self.assertEqual(key_kind('url:https://x'), 'source')
        self.assertEqual(key_kind('patent:DE74437'), 'patent')

    def test_a_key_change_keeps_the_row_and_writes_the_history(self):
        with TempDir() as d:
            conn = connect(snapshot_copy(d))
            undo_b3_of_the_elmarit(conn)
            rid = conn.execute('SELECT id FROM camera_lens WHERE source_key = ?', (OLD_LENS,)).fetchone()[0]
            new = f'{MODEL}/v1@leica-r#1-cam'
            self.assertEqual(change_key(conn, 'lens', rid, new, 'B3'), OLD_LENS)
            self.assertEqual(conn.execute('SELECT source_key FROM camera_lens WHERE id = ?', (rid,)).fetchone()[0], new)
            h = conn.execute('SELECT record_type, record_id, old_key, new_key, phase FROM source_key_history'
                             ' WHERE record_id = ?', (rid,)).fetchall()
            self.assertEqual([tuple(r) for r in h], [('LENS', rid, OLD_LENS, new, 'B3')])
            self.assertEqual(history_lookup(conn, OLD_LENS), new)
            # a second change follows the chain; a retired key leads nowhere
            change_key(conn, 'lens', rid, new + '~35', 'B3')
            self.assertEqual(history_lookup(conn, OLD_LENS), new + '~35')
            mid = conn.execute('SELECT id FROM camera_lens_model WHERE source_key = ?', (MODEL,)).fetchone()[0]
            change_key(conn, 'model', mid, None, 'B3')
            self.assertIsNone(history_lookup(conn, MODEL))
            self.assertIsNone(history_lookup(conn, 'lens:never-there'))

    def test_hand_edits_are_found_against_the_baseline(self):
        with TempDir() as d:
            base = snapshot_copy(d)
            work = os.path.join(d, 'work.db')
            with open(base, 'rb') as a, open(work, 'wb') as b:
                b.write(a.read())
            conn = connect(work)
            conn.execute("UPDATE camera_lens_model SET from_earliest = 1963 WHERE source_key = ?", (MODEL,))
            conn.execute("INSERT INTO camera_lens_mount (name, kind) VALUES ('new', 'BAYONET')")
            new_id = conn.execute('SELECT max(id) FROM camera_lens_mount').fetchone()[0]
            bl = Baseline(conn, base)
            self.assertEqual(bl.changed('camera_lens_model', 2361, ['from_earliest', 'from_latest']), ['from_earliest'])
            self.assertEqual(bl.changed('camera_lens_mount', new_id, ['name']), ['(new row)'])
            bl.detach()

    def test_a_source_is_stored_once_and_never_overwritten(self):
        with TempDir() as d:
            conn = connect(snapshot_copy(d))
            rec = {'key': 'url:https://x', 'link': 'https://x', 'kind': 'WEBSITE', 'title': 'X'}
            self.assertEqual(write_source(conn, rec)[0], 'stored')
            self.assertEqual(write_source(conn, rec)[0], 'same')
            self.assertEqual(write_source(conn, dict(rec, title='Y')), ('conflict', ['title']))
            self.assertEqual(conn.execute("SELECT title FROM source WHERE source_key = 'url:https://x'").fetchone()[0],
                             'X')


def small_export(d):
    v1 = {'key': f'{MODEL}/v1', 'model': MODEL, 'name': 'I', 'from': 1964, 'to': 1974, 'certainty': 'PROBABLE',
          'sources': ['url:https://a'],
          'lenses': [
              {'key': f'{MODEL}/v1@leica-r#1-cam', 'replaces': OLD_LENS, 'mount': 'mount:leica-r',
               'generation': 'leica-r#1-cam', 'application_area': 'CAMERA', 'focal_kind': 'UNIFOCAL',
               'focal_min': 35, 'focal_max': 35, 'mount_certainty': 'PROBABLE', 'certainty': 'PROBABLE'},
              {'key': f'{MODEL}/v1@leica-r#2-cam', 'replaces': OLD_LENS, 'mount': 'mount:leica-r',
               'generation': 'leica-r#2-cam', 'focal_kind': 'UNIFOCAL', 'focal_min': 35, 'focal_max': 35},
              {'key': f'{MODEL}/v1@leica-r#9-cam', 'mount': 'mount:leica-r', 'generation': 'leica-r#9-cam',
               'focal_kind': 'UNIFOCAL'},
          ]}
    v3 = {'key': f'{MODEL}/v3', 'model': MODEL, 'from': 1979, 'to': 1970, 'lenses': []}
    return write_export(d, {
        'sources.yaml': [{'key': 'url:https://a', 'link': 'https://a', 'kind': 'WEBSITE'},
                         {'key': 'url:https://b', 'kind': 'PATENT'}],
        'mounts.yaml': [{'key': 'mount:leica-r', 'name': 'Leica R', 'kind': 'BAYONET', 'flange_mm': 47.1,
                         'generations': [{'key': 'leica-r#1-cam', 'name': '1-cam'},
                                         {'key': 'leica-r#2-cam', 'name': '2-cam'},
                                         {'key': 'leica-r#unknown', 'name': 'unknown'}]}],
        'lens_model_dating.yaml': [{'key': MODEL, 'from': 1964, 'to': 1996, 'dating_certainty': 'SURE'},
                                   {'key': 'lens:nowhere-1999', 'from': 1999}],
        'lens.yaml': [v1, v3],
        'lens_model.yaml': [{'key': MODEL, 'name': 'Elmarit-R 35 mm f/2.8', 'producer': 'maker:leitz',
                             'kind': 'WIDE', 'model_wide': {'weight_g': 310}}],
    })


class ImporterTest(unittest.TestCase):
    def test_the_review_list_of_a_small_export(self):
        with TempDir() as d:
            db = snapshot_copy(d)
            files, _ = load_dir(small_export(os.path.join(d, 'x')))
            conn = connect(db)
            conn.execute("UPDATE camera_lens_model SET dating_reason = 'by hand' WHERE source_key = ?", (MODEL,))
            base = os.path.join(d, 'base.db')
            sqlite3.connect(f'file:{db}?mode=ro', uri=True).backup(sqlite3.connect(base))
            conn.execute("UPDATE camera_lens_model SET dating_reason = 'edited later' WHERE source_key = ?", (MODEL,))
            imp = Importer(files, conn, Baseline(conn, base))
            review = imp.run(['B0', 'B1', 'B2', 'B3'], write=['B0'])
            self.assertEqual(review.balanced(), [])
            c = review.counts
            self.assertEqual(c[('B0', 'sources.yaml')], {'in': 2, 'stored': 1, 'skipped': 1})
            # the hand-edited model is listed and skipped, not overwritten (IA; B1 writer since V0042)
            self.assertEqual(c[('B1', 'lens_model_dating.yaml')], {'in': 2, 'stored': 0, 'skipped': 2})
            self.assertEqual(c[('B3', 'lens.yaml')], {'in': 2, 'stored': 1, 'skipped': 1})
            self.assertEqual(c[('B3', 'lens.yaml lenses')], {'in': 3, 'stored': 1, 'skipped': 2})
            # two versions of the model in the export: the model-wide weight fits none (UF)
            self.assertEqual(c[('B3', 'lens_model.yaml model_wide')], {'in': 1, 'stored': 0, 'skipped': 1})
            self.assertEqual(len(review.of('B3', MODEL_WIDE)), 1)
            texts = {(i[0], i[2], i[3]): i[4] for i in review.items}
            self.assertIn('not a source kind', texts[('B0', SKIPPED, 'url:https://b')])
            self.assertIn('not marked new', texts[('B1', SKIPPED, 'lens:nowhere-1999')])
            self.assertIn('dating_reason', texts[('B1', HAND_EDIT, MODEL)])
            self.assertIn('hand edit', texts[('B1', SKIPPED, MODEL)])
            self.assertIn('flange_mm', texts[('B2', CONFLICT, 'mount:leica-r')])
            self.assertIn('from 1979 after to 1970', texts[('B3', SKIPPED, f'{MODEL}/v3')])
            self.assertIn('already replaced', texts[('B3', SKIPPED, f'{MODEL}/v1@leica-r#2-cam')])
            self.assertIn('in neither mounts.yaml nor photracs', texts[('B3', SKIPPED, f'{MODEL}/v1@leica-r#9-cam')])
            self.assertEqual(conn.execute('SELECT count(*) FROM source').fetchone()[0], B5_SOURCES + 1)

    def test_the_b1_writer_dates_models_and_creates_new_ones(self):
        with TempDir() as d:
            conn = connect(snapshot_copy(d))
            new = 'lens:leitz-test-new-50mm-f2-2001'
            files, _ = load_dir(write_export(os.path.join(d, 'x'), {'lens_model_dating.yaml': [
                {'key': MODEL, 'from': {'earliest': 1963, 'latest': 1964, 'circa': True}, 'to': 'ongoing',
                 'dating_reason': 'test reason', 'dating_certainty': 'PROBABLE'},
                {'key': new, 'new': True, 'name': 'Test 50 mm f/2', 'producer': 'maker:fujifilm', 'kind': 'NORMAL',
                 'from': 2001, 'dating_reason': 'new', 'dating_certainty': 'SURE'},
                {'key': 'lens:leitz-test-other-2002', 'new': True, 'name': 'X', 'producer': 'maker:nobody',
                 'kind': 'NORMAL'},
            ]}))
            producers = conn.execute('SELECT count(*) FROM camera_lens_producer').fetchone()[0]
            review = Importer(files, conn).run(['B1'], ['B1'])
            self.assertEqual(review.counts[('B1', 'lens_model_dating.yaml')], {'in': 3, 'stored': 2, 'skipped': 1})
            texts = {(i[2], i[3]): i[4] for i in review.items}
            self.assertIn('not a photracs company', texts[(SKIPPED, 'lens:leitz-test-other-2002')])
            row = conn.execute("""SELECT from_earliest, from_latest, from_circa, to_earliest, to_latest, to_ongoing,
                                         dating_certainty, dating_reason FROM camera_lens_model WHERE source_key = ?""",
                               (MODEL,)).fetchone()
            self.assertEqual(tuple(row), (1963, 1964, 1, None, None, 1, 'PROBABLE', 'test reason'))
            m = conn.execute("""SELECT m.id, m.name, m.kind, m.milestone, m.from_earliest, m.from_latest, c.source_key
                                FROM camera_lens_model m JOIN camera_lens_producer p ON p.id = m.producer_id
                                JOIN photo_equipment_company c ON c.id = p.company_id WHERE m.source_key = ?""",
                             (new,)).fetchone()
            self.assertEqual(tuple(m)[1:], ('Test 50 mm f/2', 'NORMAL', 0, 2001, 2001, 'maker:fujifilm'))
            self.assertEqual(tuple(conn.execute('SELECT source_key, dating_certainty FROM camera_lens_version WHERE model_id = ?',
                                                (m[0],)).fetchone()), (new + '/v1', 'UNKNOWN'))
            # the company's existing lens-producer role is used (Fujifilm got one in B1, V0042)
            self.assertEqual(conn.execute('SELECT count(*) FROM camera_lens_producer').fetchone()[0], producers)
            # one import per area (UR): a second run stores nothing
            again = Importer(files, conn).run(['B1'], ['B1'])
            self.assertEqual(again.counts[('B1', 'lens_model_dating.yaml')], {'in': 3, 'stored': 0, 'skipped': 3})

    def test_the_b2_writer_creates_mounts_formats_generations_and_fills_only_empty_columns(self):
        with TempDir() as d:
            conn = connect(snapshot_copy(d))
            # C-Mount (photracs id 20) has no years, producer or note: B2 fills them; M42 keeps its producer
            conn.execute("UPDATE camera_lens_mount SET note = NULL, from_year = NULL WHERE source_key = 'mount:c-mount'")
            files, _ = load_dir(write_export(os.path.join(d, 'x'), {
                'image_formats.yaml': [{'key': 'format:test-9x9', 'name': 'Test 9×9', 'width_mm': 9, 'height_mm': 9,
                                        'certainty': 'PROBABLE', 'sources': []}],
                'mounts.yaml': [
                    {'key': 'mount:test-new', 'name': 'Test mount', 'kind': 'BAYONET', 'producer': 'maker:agfa',
                     'flange_mm': 40.5, 'from': 1960, 'to': 'ongoing', 'default_format': 'format:test-9x9',
                     'certainty': 'PROBABLE', 'sources': [],
                     'generations': [{'key': 'test-new#unknown', 'name': 'unknown'},
                                     {'key': 'test-new#a', 'name': 'A', 'from': 1960, 'to': 1970, 'note': 'first'}]},
                    {'key': 'mount:c-mount', 'name': 'C-Mount', 'kind': 'THREAD', 'from': 1920, 'note': 'cine thread',
                     'thread_size': '1 in × 32', 'certainty': 'PROBABLE', 'sources': [],
                     'generations': [{'key': 'c-mount#unknown', 'name': 'unknown'}]},
                    {'key': 'mount:canon-ex', 'name': 'Canon EX', 'kind': 'UNKNOWN', 'certainty': 'PROBABLE',
                     'sources': [], 'generations': [{'key': 'canon-ex#unknown', 'name': 'unknown'}]},
                ]}))
            review = Importer(files, conn).run(['B2'], ['B2'])
            self.assertEqual(review.counts[('B2', 'image_formats.yaml')], {'in': 1, 'stored': 1, 'skipped': 0})
            self.assertEqual(review.counts[('B2', 'mounts.yaml')], {'in': 3, 'stored': 2, 'skipped': 1})
            self.assertEqual(review.counts[('B2', 'mounts.yaml generations')], {'in': 4, 'stored': 2, 'skipped': 2})
            m = conn.execute("""SELECT m.name, m.kind, m.flange_mm, m.from_year, m.to_year, f.source_key, c.source_key
                                FROM camera_lens_mount m JOIN image_format f ON f.id = m.default_format_id
                                JOIN camera_producer p ON p.id = m.producer_id
                                JOIN photo_equipment_company c ON c.id = p.company_id
                                WHERE m.source_key = 'mount:test-new'""").fetchone()
            self.assertEqual(tuple(m), ('Test mount', 'BAYONET', 40.5, 1960, None, 'format:test-9x9', 'maker:agfa'))
            self.assertEqual([tuple(r) for r in conn.execute("""SELECT g.source_key, g.name, g.from_year, g.note
                FROM camera_lens_mount_generation g JOIN camera_lens_mount m ON m.id = g.mount_id
                WHERE m.source_key = 'mount:test-new' ORDER BY g.id""")],
                             [('test-new#unknown', 'unknown', None, None), ('test-new#a', 'A', 1960, 'first')])
            self.assertEqual(tuple(conn.execute("""SELECT from_year, note, thread_size FROM camera_lens_mount
                WHERE source_key = 'mount:c-mount'""").fetchone()), (1920, 'cine thread', '1 in × 32'))
            # photracs' own value is kept and listed (MK, FG)
            self.assertEqual(conn.execute("SELECT kind FROM camera_lens_mount WHERE source_key = 'mount:canon-ex'")
                             .fetchone()[0], 'ATTACHMENT')
            self.assertTrue(any(i[3] == 'mount:canon-ex' and 'not overwritten' in i[4] for i in review.of('B2', CONFLICT)))
            # one import per area (UR): a second run stores nothing
            again = Importer(files, conn).run(['B2'], ['B2'])
            self.assertEqual([c['stored'] for (p, _), c in again.counts.items() if p == 'B2'], [0, 0, 0])

    def test_the_b7_writer_stores_texts_names_and_relations_and_never_renames(self):
        with TempDir() as d:
            conn = connect(snapshot_copy(d))
            other = 'lens:summicron-r-50mm-f2-1964'
            for key in (MODEL, other):
                conn.execute("""UPDATE camera_lens_model SET summary = NULL, description = NULL, milestone_reason = NULL,
                                note = NULL, milestone = 0 WHERE source_key = ?""", (key,))
                conn.execute('DELETE FROM camera_lens_model_name WHERE model_id = (SELECT id FROM camera_lens_model '
                             'WHERE source_key = ?)', (key,))
                conn.execute('DELETE FROM camera_lens_model_relation WHERE from_model_id = (SELECT id FROM '
                             'camera_lens_model WHERE source_key = ?)', (key,))
            conn.execute("UPDATE camera_lens_model SET note = 'Focal: 35' WHERE source_key = ?", (MODEL,))
            files, _ = load_dir(write_export(os.path.join(d, 'x'), {'lens_model.yaml': [
                {'key': MODEL, 'name': 'Elmarit-R 35 mm f/2,8', 'kind': 'WIDE', 'summary': 'A test line.',
                 'description': 'A test intro.', 'note': 'An English note.', 'milestone': True,
                 'milestone_reason': 'first', 'certainty': 'SURE',
                 'names': [{'name': 'Elmarit-R 1:2,8/35', 'kind': 'ENGRAVED', 'from': 1964, 'to': 1979},
                           {'name': 'Elmarit 35', 'kind': 'CATALOGUE',
                            'from': {'earliest': 1970, 'latest': 1972, 'circa': True}}],
                 'relations': [{'kind': 'SUCCESSOR', 'to_model': other, 'certainty': 'PROBABLE', 'note': 'n'},
                               {'kind': 'LICENSED', 'to_maker': 'maker:leitz'},
                               {'kind': 'UNCLEAR', 'to_model': other, 'to_maker': 'maker:leitz'}]},
                {'key': other, 'name': 'Summicron-R 50 mm f/2 (renamed)', 'kind': 'NORMAL', 'summary': 'Other.'},
                {'key': 'lens:apo-summicron-r-90mm-f2-2002', 'name': 'x', 'kind': 'TELE',
                 'relations': [{'kind': 'LICENSED', 'to_maker': 'maker:nobody'}]},
            ]}))
            review = Importer(files, conn).run(['B7'], ['B7'])
            self.assertEqual(review.counts[('B7', 'lens_model.yaml')], {'in': 3, 'stored': 2, 'skipped': 1})
            texts = {(i[2], i[3]): i[4] for i in review.items}
            self.assertIn('maker:nobody', texts[(SKIPPED, 'lens:apo-summicron-r-90mm-f2-2002')])
            self.assertIn('not overwritten (ND)', texts[(CONFLICT, other)])
            m = conn.execute("""SELECT id, summary, description, note, milestone, milestone_reason FROM camera_lens_model
                                WHERE source_key = ?""", (MODEL,)).fetchone()
            self.assertEqual(tuple(m)[1:], ('A test line.', 'A test intro.', 'Focal: 35 · An English note.', 1, 'first'))
            self.assertEqual(conn.execute('SELECT name FROM camera_lens_model WHERE source_key = ?', (other,))
                             .fetchone()[0], 'Summicron-R 50 mm f/2')
            self.assertEqual([tuple(r) for r in conn.execute("""SELECT name, kind, from_year, to_year, note
                FROM camera_lens_model_name WHERE model_id = ? ORDER BY id""", (m[0],))],
                             [('Elmarit-R 1:2,8/35', 'ENGRAVED', 1964, 1979, None),
                              ('Elmarit 35', 'CATALOGUE', 1970, None, 'from c. 1970–1972')])
            rels = [tuple(r) for r in conn.execute("""SELECT r.kind, t.source_key, c.source_key, r.certainty, r.note
                FROM camera_lens_model_relation r LEFT JOIN camera_lens_model t ON t.id = r.to_model_id
                LEFT JOIN photo_equipment_company c ON c.id = r.to_company_id WHERE r.from_model_id = ? ORDER BY r.id""",
                                                    (m[0],))]
            # the company of a relation to a model is not repeated when it is the model's producer
            self.assertEqual(rels, [('SUCCESSOR', other, None, 'PROBABLE', 'n'),
                                    ('LICENSED', None, 'maker:leitz', 'UNKNOWN', None),
                                    ('UNCLEAR', other, None, 'UNKNOWN', None)])
            # one import per area (UR): a second run stores nothing
            again = Importer(files, conn).run(['B7'], ['B7'])
            self.assertEqual(again.counts[('B7', 'lens_model.yaml')], {'in': 3, 'stored': 0, 'skipped': 3})
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM camera_lens_model_relation WHERE from_model_id = ?',
                                          (m[0],)).fetchone()[0], 3)

    def test_the_b6_writer_stores_companies_relations_brands_and_builders(self):
        with TempDir() as d:
            conn = connect(snapshot_copy(d))
            nokton, chinon = 'lens:cv-nokton-50mm-f1.5-1999', 'lens:chinon-17mm-f3.5-1978u'
            cid = lambda key: conn.execute('SELECT id FROM photo_equipment_company WHERE source_key = ?',
                                           (key,)).fetchone()
            aimex = cid('maker:aimex')[0]
            conn.execute('DELETE FROM company_relation WHERE company_id IN (?, ?) OR other_company_id = ?',
                         (cid('maker:vivitar')[0], aimex, aimex))
            conn.execute('DELETE FROM company_name WHERE company_id = ?', (aimex,))
            conn.execute('DELETE FROM photo_equipment_company WHERE id = ?', (aimex,))
            conn.execute("UPDATE photo_equipment_company SET note = NULL WHERE source_key = 'maker:aldis'")
            conn.execute('DELETE FROM brand_ownership')
            conn.execute('DELETE FROM brand')
            for key in (nokton, chinon):
                conn.execute('DELETE FROM camera_lens_model_builder WHERE model_id = (SELECT id FROM camera_lens_model '
                             'WHERE source_key = ?)', (key,))
            companies = conn.execute('SELECT COUNT(*) FROM photo_equipment_company').fetchone()[0]
            files, _ = load_dir(write_export(os.path.join(d, 'x'), {
                'companies.yaml': {'records': [
                    {'key': 'maker:vivitar', 'certainty': 'PROBABLE', 'relations': [
                        {'to': 'maker:hanimex', 'kind': 'TAKEOVER', 'from_year': 1985, 'certainty': 'PROBABLE',
                         'note': 'Hanimex Group buys Vivitar'},
                        {'to': 'maker:aimex', 'kind': 'PARTNER', 'from_year': 1994}]},
                    {'key': 'maker:aimex', 'name': 'Aimex (Test)', 'new': True, 'from': 1994, 'to': 1994,
                     'names': [{'name': 'Aimex', 'from': 1994, 'to': 1994}], 'certainty': 'PROBABLE'},
                    {'key': 'maker:aldis', 'certainty': 'PROBABLE', 'notes': [
                        {'kind': 'training', 'to': 'maker:dallmeyer', 'text': 'Designer at Dallmeyer',
                         'from_year': 1901}]},
                    {'key': 'maker:leitz', 'certainty': 'PROBABLE', 'relations': [
                        {'to': 'maker:nobody', 'kind': 'PARTNER'}]},
                    {'key': 'maker:polaroid', 'name': 'Polaroid', 'new': True, 'from': 1999, 'certainty': 'SURE'}],
                    'skipped': [{'source': 'yashica -> contax (Lizenz 1974)', 'reason': 'brand licence: in brands.yaml'}]},
                'brands.yaml': {'records': [
                    {'key': 'brand:voigtlaender', 'name': 'Voigtländer', 'certainty': 'PROBABLE', 'ownerships': [
                        {'company': 'maker:rollei', 'kind': 'OWNER', 'from': 1972, 'to': 1999},
                        {'company': 'maker:cosina', 'kind': 'LICENCE', 'from': 1999, 'certainty': 'PROBABLE'}]}],
                    'skipped': [{'source': 'maker:vivitar', 'reason': 'trade_brand: stays a company'}]},
                'lens_model.yaml': [
                    {'key': nokton, 'producer': 'maker:voigtlaender', 'builders': [
                        {'company': 'maker:cosina', 'text': 'Cosina', 'from': 1999, 'certainty': 'PROBABLE'}]},
                    {'key': chinon, 'producer': 'maker:chinon', 'builders': [
                        {'text': 'Tokina', 'certainty': 'GUESSED'}, {'text': 'a workshop in Korea'}]},
                    {'key': 'lens:elmarit-r-35mm-f2-8-1964', 'producer': 'maker:leitz'}],
            }))
            review = Importer(files, conn).run(['B6'], ['B6'])
            self.assertEqual(review.balanced(), [])
            c = review.counts
            self.assertEqual(c[('B6', 'companies.yaml')], {'in': 5, 'stored': 3, 'skipped': 2})
            self.assertEqual(c[('B6', 'brands.yaml')], {'in': 1, 'stored': 1, 'skipped': 0})
            self.assertEqual(c[('B6', 'lens_model.yaml')], {'in': 3, 'stored': 2, 'skipped': 1})
            texts = {(i[2], i[3]): i[4] for i in review.items}
            self.assertIn('maker:nobody', texts[(SKIPPED, 'maker:leitz')])
            self.assertIn('another name, years or name history', texts[(CONFLICT, 'maker:polaroid')])
            self.assertIn('no such brand', texts[(MISSING, 'yashica -> contax (Lizenz 1974)')])
            self.assertIn('linked to maker:tokina', texts[('info', chinon)])
            new = conn.execute("""SELECT id, name, full_name, founded_year, closed_year FROM photo_equipment_company
                                  WHERE source_key = 'maker:aimex'""").fetchone()
            self.assertEqual(tuple(new)[1:], ('Aimex', 'Aimex (Test)', 1994, 1994))
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM photo_equipment_company').fetchone()[0], companies + 1)
            self.assertEqual(conn.execute('SELECT name FROM company_name WHERE company_id = ?', (new[0],)).fetchall()[0][0],
                             'Aimex')
            rels = [tuple(r) for r in conn.execute("""SELECT o.source_key, r.kind, r.from_year, r.certainty, r.note
                FROM company_relation r JOIN photo_equipment_company o ON o.id = r.other_company_id
                WHERE r.company_id = ? ORDER BY r.id""", (cid('maker:vivitar')[0],))]
            self.assertEqual(rels, [('maker:hanimex', 'TAKEOVER', 1985, 'PROBABLE', 'Hanimex Group buys Vivitar'),
                                    ('maker:aimex', 'PARTNER', 1994, 'UNKNOWN', None)])
            self.assertEqual(conn.execute("SELECT note FROM photo_equipment_company WHERE source_key = 'maker:aldis'")
                             .fetchone()[0], 'Designer at Dallmeyer (training, Dallmeyer, 1901)')
            self.assertEqual(conn.execute("SELECT name FROM photo_equipment_company WHERE source_key = 'maker:polaroid'")
                             .fetchone()[0], 'Polaroid', 'never overwritten')
            self.assertEqual([tuple(r) for r in conn.execute("""SELECT c.source_key, o.kind, o.from_year, o.to_year,
                o.certainty FROM brand_ownership o JOIN photo_equipment_company c ON c.id = o.company_id ORDER BY o.id""")],
                [('maker:rollei', 'OWNER', 1972, 1999, 'UNKNOWN'), ('maker:cosina', 'LICENCE', 1999, None, 'PROBABLE')])
            builders = [tuple(r) for r in conn.execute("""SELECT m.source_key, c.source_key, b.text, b.from_year,
                b.certainty FROM camera_lens_model_builder b JOIN camera_lens_model m ON m.id = b.model_id
                LEFT JOIN photo_equipment_company c ON c.id = b.company_id WHERE m.source_key IN (?, ?) ORDER BY b.id""",
                                                       (nokton, chinon))]
            self.assertEqual(builders, [(nokton, 'maker:cosina', None, 1999, 'PROBABLE'),
                                        (chinon, 'maker:tokina', None, None, 'GUESSED'),
                                        (chinon, None, 'a workshop in Korea', None, 'UNKNOWN')])
            # one import per area (UR): a second run stores nothing
            again = Importer(files, conn).run(['B6'], ['B6'])
            self.assertEqual(again.counts[('B6', 'companies.yaml')], {'in': 5, 'stored': 0, 'skipped': 5})
            self.assertEqual(again.counts[('B6', 'brands.yaml')], {'in': 1, 'stored': 0, 'skipped': 1})
            self.assertEqual(again.counts[('B6', 'lens_model.yaml')], {'in': 3, 'stored': 0, 'skipped': 3})

    def test_a_model_wide_value_fills_the_only_version(self):
        with TempDir() as d:
            db = snapshot_copy(d)
            folder = small_export(os.path.join(d, 'x'))
            files, _ = load_dir(folder)
            del files['lens.yaml']['records'][1]
            imp = Importer(files, connect(db))
            review = imp.run(['B3'])
            self.assertEqual(review.counts[('B3', 'lens_model.yaml model_wide')], {'in': 1, 'stored': 1, 'skipped': 0})
            self.assertEqual(review.of('B3', MODEL_WIDE), [])

    def test_the_b3_writer_updates_lenses_in_place_and_stores_versions_and_facts(self):
        with TempDir() as d:
            db = snapshot_copy(d)
            files, _ = load_dir(small_export(os.path.join(d, 'x')))
            undo_b3_of_the_elmarit(connect(db), commit=True)
            v1 = files['lens.yaml']['records'][0]
            v1.update({'weight_g': 310, 'min_focus_m': 0.3, 'aperture_blades': 6, 'filters': ['Series 6'],
                       'hood': '12564', 'order_codes': ['11 101'],
                       'prices_new': [{'amount': 420, 'currency': 'DEM', 'year': 1965, 'country': 'Germany'}]})
            v1['lenses'][0].update({'aperture_mechanism': 'automatic diaphragm', 'focus_drive': 'manual helicoid',
                                    'notes': [{'kind': 'FINISH', 'from': 1964, 'text': 'black'}]})
            files['lens.yaml']['records'][1]['to'] = 1996  # v3 valid: a new version
            conn = connect(db)
            if not has_table(conn, 'filter_system'):
                V0051.schema(conn, [])
            review = Importer(files, conn).run(['B3'], ['B3'])
            self.assertEqual(review.counts[('B3', 'lens.yaml')], {'in': 2, 'stored': 2, 'skipped': 0})
            # the second lens replaces the same old lens, the third has a generation nobody knows
            self.assertEqual(review.counts[('B3', 'lens.yaml lenses')], {'in': 3, 'stored': 1, 'skipped': 2})
            # model-wide values fit no single version of two (UF)
            self.assertEqual(review.counts[('B3', 'lens_model.yaml model_wide')], {'in': 1, 'stored': 0, 'skipped': 1})
            old = conn.execute('SELECT id FROM camera_lens WHERE source_key = ?', (f'{MODEL}/v1@leica-r#1-cam',)).fetchone()
            self.assertEqual(old[0], 3485, 'the old lens, updated in place with its new key (RP)')
            self.assertEqual(history_lookup(conn, OLD_LENS), f'{MODEL}/v1@leica-r#1-cam')
            lens = conn.execute('''SELECT l.aperture_mechanism, d.name, g.name, l.focal_max FROM camera_lens l
                                   JOIN focus_drive d ON d.id = l.focus_drive_id
                                   JOIN camera_lens_mount_generation g ON g.id = l.generation_id
                                   WHERE l.id = 3485''').fetchone()
            self.assertEqual(tuple(lens), ('AUTOMATIC', 'Manual helicoid', '1-cam', None))
            self.assertEqual([tuple(r) for r in conn.execute('SELECT kind, from_year, text FROM camera_lens_note WHERE lens_id = 3485').fetchall()],
                             [('FINISH', 1964, 'black')])
            version = conn.execute('''SELECT v.name, v.weight_g, v.aperture_blades, h.code FROM camera_lens_version v
                                      JOIN lens_hood h ON h.id = v.hood_id WHERE v.source_key = ?''',
                                   (f'{MODEL}/v1',)).fetchone()
            self.assertEqual(tuple(version), ('I', 310.0, 6, '12564'))
            self.assertEqual([tuple(r) for r in conn.execute('''SELECT f.kind, f.size, f.name FROM filter_system f
                                             JOIN camera_lens_version_filter_system j ON j.filter_system_id = f.id
                                             WHERE j.version_id = 2361''').fetchall()], [('SERIES', 6.0, 'Series 6')])
            self.assertEqual([tuple(r) for r in conn.execute('''SELECT n.name, n.kind FROM camera_lens_model_name n
                                             WHERE n.version_id = 2361''').fetchall()], [('11 101', 'CODE')])
            self.assertEqual([tuple(r) for r in conn.execute('SELECT amount, currency, year, market FROM camera_lens_price WHERE version_id = 2361').fetchall()],
                             [(420.0, 'DEM', 1965, 'Germany')])
            self.assertEqual(tuple(conn.execute('SELECT from_earliest, to_latest FROM camera_lens_version WHERE source_key = ?',
                                          (f'{MODEL}/v3',)).fetchone()), (1979, 1996))
            # one import per area (UR): a second run stores nothing
            again = Importer(files, conn).run(['B3'], ['B3'])
            self.assertEqual(again.counts[('B3', 'lens.yaml')], {'in': 2, 'stored': 0, 'skipped': 2})
            self.assertEqual(again.counts[('B3', 'lens.yaml lenses')], {'in': 3, 'stored': 0, 'skipped': 3})

    def test_the_b4_writer_stores_shutters_and_replaces_the_unknown_option(self):
        with TempDir() as d:
            conn = connect(snapshot_copy(d))
            placeholder = [r[0] for r in conn.execute("""
                SELECT l.source_key FROM camera_lens l JOIN camera_lens_mount m ON m.id = l.mount_id
                WHERE m.kind = 'SHUTTER' AND (SELECT COUNT(*) FROM camera_lens_shutter_option o
                    JOIN camera_lens_shutter_size z ON z.id = o.size_id WHERE o.lens_id = l.id
                    AND z.source_key = 'shutter:unknown:unknown' AND o.certainty = 'UNKNOWN') = 1
                AND (SELECT COUNT(*) FROM camera_lens_shutter_option o WHERE o.lens_id = l.id) = 1
                ORDER BY l.id LIMIT 3""")]
            named, same, edited = placeholder
            ids = {k: conn.execute('SELECT id FROM camera_lens WHERE source_key = ?', (k,)).fetchone()[0]
                   for k in placeholder}
            # a hand edit: a second option on the third lens (IA: not overwritten)
            conn.execute("""INSERT INTO camera_lens_shutter_option (lens_id, size_id, certainty)
                            SELECT ?, id, 'SURE' FROM camera_lens_shutter_size
                            WHERE source_key = 'shutter:unknown:unknown'""", (ids[edited],))
            lens = {'mount': 'mount:shutter', 'generation': 'shutter#unknown', 'focal_kind': 'UNIFOCAL'}
            files, _ = load_dir(write_export(os.path.join(d, 'x'), {
                'shutters.yaml': [
                    {'key': 'shutter:test-compur', 'name': 'Test-Compur', 'producer': 'maker:deckel', 'from': 1930,
                     'certainty': 'PROBABLE', 'note': 'general knowledge',
                     'sizes': [{'key': 'shutter:test-compur:1', 'size': '1', 'cell_thread': 'M39×0.75'},
                               {'key': 'shutter:test-compur:unknown', 'size': 'unknown'}]},
                    {'key': 'shutter:nobody', 'name': 'Nobody', 'producer': 'maker:nobody', 'sizes': []}],
                'lens.yaml': [{'key': 'lens:x/v1', 'model': 'lens:x', 'lenses': [
                    dict(lens, key=named, shutter_options=[
                        {'size': 'shutter:test-compur:1', 'certainty': 'PROBABLE'},
                        {'size': 'unknown', 'certainty': 'PROBABLE'}]),
                    dict(lens, key=same, shutter_options=[{'size': 'unknown', 'certainty': 'UNKNOWN'}]),
                    dict(lens, key=edited, shutter_options=[{'size': 'shutter:test-compur:1', 'certainty': 'SURE'}]),
                    dict(lens, key='lens:nowhere/v1@shutter#unknown',
                         shutter_options=[{'size': 'shutter:test-compur:9', 'certainty': 'SURE'}])]}],
            }))
            review = Importer(files, conn).run(['B4'], ['B4'])
            self.assertEqual(review.counts[('B4', 'shutters.yaml')], {'in': 2, 'stored': 1, 'skipped': 1})
            self.assertEqual(review.counts[('B4', 'shutters.yaml sizes')], {'in': 2, 'stored': 2, 'skipped': 0})
            self.assertEqual(review.counts[('B4', 'lens.yaml lenses')], {'in': 4, 'stored': 1, 'skipped': 3})
            texts = {(i[2], i[3]): i[4] for i in review.items if i[0] == 'B4'}
            self.assertIn('not a company', texts[(SKIPPED, 'shutter:nobody')])
            self.assertEqual(texts[(SKIPPED, same)], 'already in photracs, the same')
            self.assertIn('not overwritten', texts[(HAND_EDIT, edited)])
            self.assertIn('matches nothing', texts[(SKIPPED, 'lens:nowhere/v1@shutter#unknown')])
            shutter = conn.execute("""SELECT s.name, s.from_year, c.source_key FROM camera_lens_shutter s
                JOIN camera_lens_shutter_producer p ON p.id = s.producer_id
                JOIN photo_equipment_company c ON c.id = p.company_id
                WHERE s.source_key = 'shutter:test-compur'""").fetchone()
            self.assertEqual(tuple(shutter), ('Test-Compur', 1930, 'maker:deckel'))
            self.assertEqual([tuple(r) for r in conn.execute("""SELECT size, cell_thread FROM camera_lens_shutter_size
                WHERE source_key LIKE 'shutter:test-compur:%' ORDER BY id""")], [('1', 'M39×0.75'), ('unknown', None)])
            options = """SELECT z.source_key, o.certainty FROM camera_lens_shutter_option o
                         JOIN camera_lens_shutter_size z ON z.id = o.size_id WHERE o.lens_id = ? ORDER BY o.id"""
            self.assertEqual([tuple(r) for r in conn.execute(options, (ids[named],))],
                             [('shutter:test-compur:1', 'PROBABLE'), ('shutter:unknown:unknown', 'PROBABLE')])
            self.assertEqual([tuple(r) for r in conn.execute(options, (ids[same],))],
                             [('shutter:unknown:unknown', 'UNKNOWN')])
            self.assertEqual(len(conn.execute(options, (ids[edited],)).fetchall()), 2)
            # one import per area (UR): a second run stores nothing
            again = Importer(files, conn).run(['B4'], ['B4'])
            self.assertEqual(again.counts[('B4', 'shutters.yaml')], {'in': 2, 'stored': 0, 'skipped': 2})
            self.assertEqual(again.counts[('B4', 'lens.yaml lenses')], {'in': 4, 'stored': 0, 'skipped': 4})

    def test_the_b6_writer_with_the_export_v2_sets_the_direction(self):
        with TempDir() as d:
            conn = connect(snapshot_copy(d))
            if 'directed' not in [r[1] for r in conn.execute('PRAGMA table_info(company_relation)')]:
                conn.execute('ALTER TABLE company_relation ADD COLUMN directed boolean not null default 0')
            cid = {k: conn.execute('SELECT id FROM photo_equipment_company WHERE source_key = ?', (k,)).fetchone()[0]
                   for k in ('maker:agfa', 'maker:chinon', 'maker:leitz', 'maker:nikon', 'maker:canon', 'maker:sony')}
            conn.execute('DELETE FROM company_relation')
            conn.execute('DELETE FROM brand_ownership')
            conn.execute('DELETE FROM brand')
            rel = 'INSERT INTO company_relation (company_id, other_company_id, kind, from_year, certainty, note) VALUES (?, ?, ?, ?, ?, ?)'
            conn.execute(rel, (cid['maker:chinon'], cid['maker:agfa'], 'TAKEOVER', 1980, 'PROBABLE', 'turned'))
            conn.execute(rel, (cid['maker:leitz'], cid['maker:nikon'], 'CONTRACT', 1970, 'PROBABLE', 'kept'))
            conn.execute(rel, (cid['maker:nikon'], cid['maker:leitz'], 'CONTRACT', 1970, 'PROBABLE', 'other side'))
            conn.execute(rel, (cid['maker:canon'], cid['maker:sony'], 'MERGER', 2000, 'PROBABLE', 'a'))
            conn.execute(rel, (cid['maker:sony'], cid['maker:canon'], 'MERGER', 2000, 'PROBABLE', 'b'))
            files, _ = load_dir(write_export(os.path.join(d, 'x'), {
                'companies.yaml': {'relation_direction': 'record = acting party', 'records': [
                    {'key': 'maker:agfa', 'relations': [
                        {'to': 'maker:chinon', 'kind': 'TAKEOVER', 'from_year': 1980, 'certainty': 'PROBABLE'}]},
                    {'key': 'maker:leitz', 'relations': [
                        {'to': 'maker:nikon', 'kind': 'CONTRACT', 'from_year': 1970, 'certainty': 'PROBABLE'},
                        {'to': 'maker:canon', 'kind': 'CONTRACT', 'from_year': 1990, 'certainty': 'GUESSED'}]},
                    {'key': 'maker:canon', 'relations': [{'to': 'maker:sony', 'kind': 'MERGER', 'from_year': 2000}]},
                    {'key': 'maker:sony', 'relations': [{'to': 'maker:canon', 'kind': 'MERGER', 'from_year': 2000}]}]},
                'brands.yaml': [{'key': 'brand:test', 'name': 'Test', 'note': 'a label',
                                 'ownerships': [{'company': 'maker:leitz', 'kind': 'OWNER', 'from': 1950}]}],
            }))
            review = Importer(files, conn).run(['B6'], ['B6'])
            self.assertEqual(review.counts[('B6', 'companies.yaml')], {'in': 4, 'stored': 2, 'skipped': 2})
            rows = sorted(tuple(r) for r in conn.execute("""SELECT a.source_key, b.source_key, r.kind, r.directed,
                r.note FROM company_relation r JOIN photo_equipment_company a ON a.id = r.company_id
                JOIN photo_equipment_company b ON b.id = r.other_company_id"""))
            self.assertEqual(rows, [
                ('maker:agfa', 'maker:chinon', 'TAKEOVER', 1, 'turned'),           # turned round, id kept
                ('maker:canon', 'maker:sony', 'MERGER', 0, 'a'),                   # no direction, both sides kept
                ('maker:leitz', 'maker:canon', 'CONTRACT', 1, None),               # new
                ('maker:leitz', 'maker:nikon', 'CONTRACT', 1, 'kept · other side'),  # duplicate removed, note kept
                ('maker:sony', 'maker:canon', 'MERGER', 0, 'b')])
            self.assertEqual(tuple(conn.execute("SELECT name, note FROM brand WHERE source_key = 'brand:test'").fetchone()),
                             ('Test', 'a label'))
            # one import per area (UR): a second run stores nothing
            again = Importer(files, conn).run(['B6'], ['B6'])
            self.assertEqual(again.counts[('B6', 'companies.yaml')], {'in': 4, 'stored': 0, 'skipped': 4})
            self.assertEqual(again.counts[('B6', 'brands.yaml')], {'in': 1, 'stored': 0, 'skipped': 1})

    def test_the_b8_writer_stores_types_patents_constructions_and_makes_bare_ones(self):
        with TempDir() as d:
            conn = connect(snapshot_copy(d))
            bare_model, unknown_model = 'lens:summar-plate-f4.5-1905', 'lens:summilux-23mm-f1-7-x-2014'
            # the model's count columns as before V0058 (NH), for the photracs side of the writer
            for col, ddl in (('element_count', 'integer'), ('group_count', 'integer'),
                             ('elements_groups', 'varchar(255)')):
                conn.execute(f'ALTER TABLE camera_lens_model ADD COLUMN {col} {ddl}')
            conn.execute("UPDATE camera_lens_model SET element_count = 4, elements_groups = 'Satz aus 4 Linsen' "
                         "WHERE source_key = ?", (bare_model,))
            conn.execute("UPDATE camera_lens_model SET elements_groups = 'unbekannt' WHERE source_key = ?",
                         (unknown_model,))
            conn.execute('UPDATE camera_lens_model SET element_count = 99, group_count = 1 WHERE source_key = ?',
                         (MODEL,))
            files, _ = load_dir(write_export(os.path.join(d, 'x'), {
                'construction_types.yaml': {'records': [
                    {'key': 'ctype:test-type', 'name': 'Test type', 'parent': 'ctype:anastigmat', 'from': 1900,
                     'certainty': 'PROBABLE'}], 'bauart_lines': [{'line': 'leitz: X', 'type': None, 'note': 'n'}]},
                'patents.yaml': [
                    {'key': 'patent:DE99999', 'country': 'DE', 'number': '99999', 'raw_number': ['DE0099999', 'DE99999C'],
                     'assignee': ['Leitz'], 'inventor': ['A', 'B'], 'kind_code': 'C', 'certainty': 'PROBABLE'},
                    {'key': 'patent:DE0123', 'country': 'DE', 'number': '0123', 'raw_number': ['x'],
                     'certainty': 'PROBABLE'}],
                'constructions.yaml': {'records': [
                    {'key': 'construction:test-design', 'element_count': 7, 'group_count': 5, 'type': 'ctype:test-type',
                     'type_certainty': 'PROBABLE', 'features': ['ED'], 'designer': {'person': 'W. Mandler'},
                     'patents': [{'patent': 'patent:DE99999', 'example': 3}], 'certainty': 'SURE',
                     'models': [{'model': MODEL, 'kind': 'TYPE_EXAMPLE', 'certainty': 'SURE', 'evidence': 'e'}]},
                    {'key': 'construction:test-orphan', 'element_count': 3, 'group_count': 3, 'certainty': 'SURE',
                     'models': [{'model': 'lens:nobody', 'kind': 'OWN_DESIGN', 'certainty': 'SURE'}]}],
                    'refuted_links': [{'model': MODEL, 'design': 'construction:test-design', 'evidence': 'no'}]},
                'lens_model.yaml': [{'key': bare_model, 'construction_type': 'ctype:test-type', 'certainty': 'SURE'}],
            }))
            review = Importer(files, conn).run(['B8'], ['B8'])
            got = {p: (c['in'], c['stored'], c['skipped']) for (ph, p), c in review.counts.items() if ph == 'B8'}
            self.assertEqual(got['construction_types.yaml'], (1, 1, 0))
            self.assertEqual(got['patents.yaml'], (2, 1, 1), 'a number with a leading zero is refused (XF P5)')
            self.assertEqual(got['constructions.yaml'], (2, 1, 1), 'a model that is not in photracs')
            self.assertEqual(got['constructions.yaml refuted_links'], (1, 1, 0))
            c = conn.execute("""SELECT c.id, c.name, c.element_count, c.group_count, t.source_key, c.type_certainty,
                c.designer FROM camera_lens_construction c JOIN camera_lens_construction_type t ON t.id = c.type_id
                WHERE c.source_key = 'construction:test-design'""").fetchone()
            self.assertEqual(tuple(c)[1:], ('test-design', 7, 5, 'ctype:test-type', 'PROBABLE', 'W. Mandler'))
            self.assertEqual(conn.execute("""SELECT p.raw_number, p.inventor, l.example_number
                FROM camera_lens_construction_patent l JOIN patent p ON p.id = l.patent_id
                WHERE l.construction_id = ?""", (c[0],)).fetchone()[:], ('DE0099999; DE99999C', 'A; B', '3'))
            self.assertEqual(conn.execute("""SELECT p.source_key FROM camera_lens_construction_type t
                JOIN camera_lens_construction_type p ON p.id = t.parent_id WHERE t.source_key = 'ctype:test-type'"""
                                          ).fetchone()[0], 'ctype:anastigmat')
            self.assertIn('Refuted construction test-design (no)', conn.execute(
                'SELECT note FROM camera_lens_model WHERE source_key = ?', (MODEL,)).fetchone()[0])
            # EG: the model with counts, a type and a real design text but no construction gets a bare one
            bare = conn.execute("""SELECT c.element_count, c.group_count, t.source_key, c.type_certainty, c.note, l.kind
                FROM camera_lens_construction c JOIN camera_lens_model_construction l ON l.construction_id = c.id
                LEFT JOIN camera_lens_construction_type t ON t.id = c.type_id
                WHERE c.source_key = 'construction:bare:summar-plate-f4.5-1905'""").fetchone()
            self.assertEqual(tuple(bare), (4, None, 'ctype:test-type', 'GUESSED',
                                           'Old photracs design text: Satz aus 4 Linsen', 'OWN_DESIGN'))
            # "unknown" texts go; differing counts are listed and kept in the link note (NH, NHD)
            self.assertIsNone(conn.execute("SELECT 1 FROM camera_lens_construction WHERE source_key = ?",
                                           ('construction:bare:summilux-23mm-f1-7-x-2014',)).fetchone())
            self.assertTrue(any(MODEL == i[3] and 'model 99/1' in i[4] for i in review.of('B8', CONFLICT)))
            self.assertEqual(conn.execute("""SELECT COUNT(*) FROM camera_lens_model_construction l
                JOIN camera_lens_model m ON m.id = l.model_id WHERE m.source_key = ? AND l.kind = 'OWN_DESIGN'
                AND l.note = 'Old photracs counts of the model: 99/1'""", (MODEL,)).fetchone()[0], 1)
            # one import per area (UR): a second run stores nothing new
            again = Importer(files, conn).run(['B8'], ['B8'])
            self.assertEqual(again.counts[('B8', 'constructions.yaml')], {'in': 2, 'stored': 0, 'skipped': 2})
            self.assertEqual(again.counts[('B8', 'constructions.yaml refuted_links')], {'in': 1, 'stored': 0, 'skipped': 1})
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM camera_lens_construction WHERE source_key LIKE "
                                          "'construction:bare:summar-plate%'").fetchone()[0], 1)

    def test_the_b9_writer_copies_the_setup_by_design_id(self):
        with TempDir() as d:
            conn = connect(snapshot_copy(d))
            if not has_table(conn, 'camera_lens_surface'):
                V0059.schema(conn, [])
            for t in ('camera_lens_zoom_gap', 'camera_lens_zoom_position', 'camera_lens_aspheric_coefficient',
                      'camera_lens_surface'):
                conn.execute(f'DELETE FROM {t}')  # the snapshot may hold V0059's rows already
            setup = os.path.join(d, 'lenses.sqlite')
            src = sqlite3.connect(setup)
            src.executescript("""
                CREATE TABLE design (id TEXT PRIMARY KEY);
                CREATE TABLE surface (design_id TEXT, idx INTEGER, r REAL, d REAL, nd REAL, vd REAL, sd REAL,
                                      stop INTEGER, mirror INTEGER, k REAL, extra TEXT);
                CREATE TABLE asph_coef (design_id TEXT, idx INTEGER, power INTEGER, value REAL);
                CREATE TABLE zoom_position (design_id TEXT, pos INTEGER, f REAL, bf REAL, fno REAL);
                CREATE TABLE zoom_gap (design_id TEXT, pos INTEGER, surface_idx INTEGER, d REAL);
                INSERT INTO design VALUES ('af-dc-nikkor-135mm-f2-1990'), ('us4908639a'), ('nobody');
                INSERT INTO surface VALUES ('af-dc-nikkor-135mm-f2-1990', 1, 58.0, 14.5, 1.620409, 60.14, NULL, 0, 0,
                                            NULL, NULL),
                                           ('af-dc-nikkor-135mm-f2-1990', 2, NULL, 3.0, NULL, NULL, 9.5, 1, 0, -1.2,
                                            '{"glass": "x"}'),
                                           ('us4908639a', 1, 57.0, 14.5, NULL, NULL, NULL, 0, 0, NULL, NULL),
                                           ('nobody', 1, 1.0, 1.0, NULL, NULL, NULL, 0, 0, NULL, NULL);
                INSERT INTO asph_coef VALUES ('af-dc-nikkor-135mm-f2-1990', 2, 4, 1.5e-05),
                                             ('af-dc-nikkor-135mm-f2-1990', 2, 6, -2e-08);
                INSERT INTO zoom_position VALUES ('af-dc-nikkor-135mm-f2-1990', 1, 135.0, 61.1, 2.0),
                                                 ('af-dc-nikkor-135mm-f2-1990', 2, 140.0, NULL, NULL);
                INSERT INTO zoom_gap VALUES ('af-dc-nikkor-135mm-f2-1990', 1, 1, 14.5),
                                            ('af-dc-nikkor-135mm-f2-1990', 2, 1, 12.0);""")
            src.commit()
            src.close()
            files, _ = load_dir(write_export(os.path.join(d, 'x'), {'constructions.yaml': [
                {'key': 'construction:af-dc-nikkor-135mm-f2-1990', 'element_count': 7, 'group_count': 6,
                 'merged_design_ids': ['af-dc-nikkor-135mm-f2-1990', 'us4908639a'], 'certainty': 'PROBABLE',
                 'models': []}]}))
            review = Importer(files, conn, setup=setup).run(['B9'], ['B9'])
            self.assertEqual(review.counts[('B9', 'lenses.sqlite design')], {'in': 3, 'stored': 1, 'skipped': 2})
            reasons = {i[3]: i[4] for i in review.of('B9', SKIPPED)}
            self.assertIn('merged by the export into construction:af-dc-nikkor-135mm-f2-1990', reasons['us4908639a'])
            self.assertIn('(other surfaces)', reasons['us4908639a'])
            self.assertIn('no construction in photracs', reasons['nobody'])
            cid = conn.execute("SELECT id FROM camera_lens_construction WHERE source_key = ?",
                               ('construction:af-dc-nikkor-135mm-f2-1990',)).fetchone()[0]
            self.assertEqual([tuple(r) for r in conn.execute(
                """SELECT surface_index, radius, thickness, nd, vd, semi_diameter, stop, mirror, conic, extra
                   FROM camera_lens_surface WHERE construction_id = ? ORDER BY surface_index""", (cid,))],
                [(1, 58.0, 14.5, 1.620409, 60.14, None, 0, 0, None, None),
                 (2, None, 3.0, None, None, 9.5, 1, 0, -1.2, '{"glass": "x"}')])
            self.assertEqual([tuple(r) for r in conn.execute(
                """SELECT s.surface_index, a.power, a.coefficient FROM camera_lens_aspheric_coefficient a
                   JOIN camera_lens_surface s ON s.id = a.surface_id ORDER BY a.power""")],
                [(2, 4, 1.5e-05), (2, 6, -2e-08)])
            self.assertEqual([tuple(r) for r in conn.execute(
                """SELECT p.position, p.focal, p.back_focus, p.f_number, g.surface_index, g.distance
                   FROM camera_lens_zoom_position p JOIN camera_lens_zoom_gap g ON g.zoom_position_id = p.id
                   WHERE p.construction_id = ? ORDER BY p.position""", (cid,))],
                [(1, 135.0, 61.1, 2.0, 1, 14.5), (2, 140.0, None, None, 1, 12.0)])
            # one import per area (UR): a second run stores nothing, the rows stay
            again = Importer(files, conn, setup=setup).run(['B9'], ['B9'])
            self.assertEqual(again.counts[('B9', 'lenses.sqlite design')], {'in': 3, 'stored': 0, 'skipped': 3})
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM camera_lens_surface').fetchone()[0], 2)

    def test_the_b10_writer_stores_lines_groups_and_members(self):
        with TempDir() as d:
            conn = connect(snapshot_copy(d))
            if not has_table(conn, 'camera_lens_line'):
                V0061.schema(conn, [])
            conn.execute('DELETE FROM camera_lens_line_member')  # the snapshot may hold V0061's rows already
            conn.execute('DELETE FROM camera_lens_line')
            other = 'lens:af-nikkor-50mm-f1.8-1986'  # a Nikon model
            files, _ = load_dir(write_export(os.path.join(d, 'x'), {
                'lines.yaml': {'records': [
                    {'key': 'line:leitz:r-group', 'name': 'R', 'producer': 'maker:leitz', 'kind': 'GROUP',
                     'certainty': 'PROBABLE'},
                    {'key': 'line:leitz:r-series', 'name': 'R series', 'producer': 'maker:leitz', 'kind': 'SERIES',
                     'parent': 'line:leitz:r-group', 'from': 1964, 'note': 'n', 'members': [MODEL, other],
                     'certainty': 'PROBABLE'},
                    {'key': 'line:leitz:tele', 'name': 'Tele', 'producer': 'maker:leitz', 'kind': 'TELE',
                     'certainty': 'PROBABLE'},
                    {'key': 'line:leitz:ghost', 'name': 'Ghost', 'producer': 'maker:leitz', 'kind': 'SERIES',
                     'members': ['lens:nobody'], 'certainty': 'PROBABLE'}],
                    'system_lines': [{'line': 'leitz: R', 'target': 'mount:leica-r', 'note': None, 'members': 1},
                                     {'line': 'leitz: S', 'target': 'line:leitz:r-series', 'note': None, 'members': 2},
                                     {'line': 'leitz: X', 'target': 'mount:nowhere', 'note': None, 'members': 1}]},
            }))
            review = Importer(files, conn).run(['B10'], ['B10'])
            self.assertEqual(review.counts[('B10', 'lines.yaml')], {'in': 4, 'stored': 2, 'skipped': 2},
                             'a rule kind (LKD) and a member not in photracs are refused')
            self.assertEqual(review.counts[('B10', 'lines.yaml system_lines')], {'in': 3, 'stored': 2, 'skipped': 1})
            row = conn.execute("""SELECT l.name, l.kind, p.source_key, l.from_year, l.note, c.source_key
                FROM camera_lens_line l JOIN camera_lens_line p ON p.id = l.parent_id
                JOIN camera_lens_producer r ON r.id = l.producer_id JOIN photo_equipment_company c ON c.id = r.company_id
                WHERE l.source_key = 'line:leitz:r-series'""").fetchone()
            self.assertEqual(tuple(row), ('R series', 'SERIES', 'line:leitz:r-group', 1964, 'n', 'maker:leitz'))
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM camera_lens_line_member').fetchone()[0], 2)
            self.assertTrue(any(i[3] == 'line:leitz:r-series' and other in i[4] for i in review.of('B10', CONFLICT)),
                            'a member of another producer is stored and listed (LNP)')
            again = Importer(files, conn).run(['B10'], ['B10'])
            self.assertEqual(again.counts[('B10', 'lines.yaml')], {'in': 4, 'stored': 0, 'skipped': 4})
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM camera_lens_line').fetchone()[0], 2)

    def test_only_built_writers_can_write(self):
        with TempDir() as d:
            files, _ = load_dir(small_export(os.path.join(d, 'x')))
            with self.assertRaises(ValueError):
                Importer(files, connect(snapshot_copy(d))).run(['B11'], write=['B11'])


class PilotTest(unittest.TestCase):
    """The pilot export (snapshot in exports/, PL) on a copy of the snapshot DB."""

    def test_the_pilot_import_balances_and_stores_the_sources(self):
        with TempDir() as d:
            db = snapshot_copy(d)
            base = os.path.join(d, 'base')
            os.makedirs(base)
            base = snapshot_copy(base)
            review_md = os.path.join(d, 'pilot_review.md')
            code, out = run_cli(db, PILOT, '--write', 'B0', '--baseline', base, '--review', review_md)
            self.assertEqual(code, 0, out)
            self.assertNotIn('NOT BALANCED', out)
            self.assertNotIn('warning', out)
            # since B5 (V0040) the snapshot holds 3,765 thelensdb pages; 558 of the pilot's
            # sources are such pages: 490 the same, 68 without a title in the pilot
            self.assertIn('B0   sources.yaml                       in  1622 = stored/would store  1064 + skipped  558', out)
            conn = sqlite3.connect(db)
            self.assertEqual(conn.execute('SELECT count(*) FROM source').fetchone()[0], B5_SOURCES + 1064)
            self.assertEqual(conn.execute('SELECT count(*) FROM source WHERE kind IS NULL').fetchone()[0], 0)
            self.assertTrue(os.path.getsize(review_md) > 0)
            # a second run stores nothing again: every source is "already there"
            code, out = run_cli(db, PILOT, '--phase', 'B0', '--write', 'B0')
            self.assertIn('in  1622 = stored/would store     0 + skipped 1622', out)
            self.assertEqual(conn.execute('SELECT count(*) FROM source').fetchone()[0], B5_SOURCES + 1064)

    def test_the_pilot_review_names_the_known_weaknesses(self):
        with TempDir() as d:
            files, _ = load_dir(PILOT)
            review = Importer(files, connect(snapshot_copy(d))).run(
                ['B0', 'B1', 'B2', 'B3', 'B4', 'B6', 'B7', 'B8', 'B10', 'B12', 'B13'])
            self.assertEqual(review.balanced(), [])
            # the pilot's mounts.yaml holds only the mounts of its five makers: every other photracs mount is
            # listed by B2 (a full export covers them all but C-Mount, V0045)
            self.assertEqual([i for i in review.of(kind=MISSING) if i[0] != 'B2'], [])
            self.assertTrue(all('is not in mounts.yaml' in i[4] for i in review.of('B2', MISSING)))
            # the 7 Fuji X lenses carry replaces of keys photracs never had; since B3 (V0051) the snapshot
            # has these lenses under their new keys, so they are not listed as unmatched any more
            self.assertEqual(len([i for i in review.of('B3', UNMATCHED) if '@fujifilm-x' in i[4]]), 0)
            # weakness (3): the extra key `shutter` in shutter options
            self.assertTrue(any("['shutter']" in i[4] for i in review.of('B4')))
            # weakness (1): models whose versions share all mounts
            self.assertEqual(len([i for i in review.of('B3') if 'not restricted per version' in i[4]]), 9)

    def test_dry_run_and_missing_v0039(self):
        with TempDir() as d:
            db = snapshot_copy(d)
            code, out = run_cli(db, PILOT, '--phase', 'B0', '--write', 'B0', '--dry-run')
            self.assertEqual(code, 0, out)
            self.assertEqual(sqlite3.connect(db).execute('SELECT count(*) FROM source').fetchone()[0], B5_SOURCES)
            old = os.path.join(d, 'old')
            os.makedirs(old)
            code, out = run_cli(snapshot_copy(old, with_v0039=False) if not _snapshot_has_v0039() else db,
                                PILOT, '--phase', 'B0', '--write', 'B0')
            if not _snapshot_has_v0039():
                self.assertEqual(code, 1)
                self.assertIn('apply V0039 first', out)


def _snapshot_has_v0039():
    from helpers import SNAPSHOT
    c = sqlite3.connect(f'file:{SNAPSHOT}?mode=ro', uri=True)
    return c.execute("SELECT 1 FROM db_migration WHERE version = 'V0039'").fetchone() is not None


if __name__ == '__main__':
    unittest.main()
