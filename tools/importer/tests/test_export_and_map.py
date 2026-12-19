"""Export reading (G1, G9) and the field map (IA)."""
import os
import unittest

from helpers import PILOT, TempDir, write_export

from lensimport import fieldmap
from lensimport.export import (ExportError, YearError, load_dir, load_file, parse_dating, parse_year,
                               relation_target, relation_years)


class YearsTest(unittest.TestCase):
    def test_the_three_forms_of_g9(self):
        self.assertEqual(parse_year(1975, 'from'), (1975, 1975, False, False))
        self.assertEqual(parse_year({'earliest': 1971, 'latest': 1992}, 'from'), (1971, 1992, False, False))
        self.assertEqual(parse_year({'earliest': 1931, 'latest': 1931, 'circa': True}, 'from'),
                         (1931, 1931, True, False))
        self.assertEqual(parse_year('ongoing', 'to', allow_ongoing=True), (None, None, False, True))
        self.assertEqual(parse_year(None, 'from'), (None, None, False, False))

    def test_broken_years_are_refused(self):
        for bad in ('1975', 1975.0, {'earliest': 1990, 'latest': 1980}, {'from': 1}, True):
            with self.assertRaises(YearError):
                parse_year(bad, 'from')
        with self.assertRaises(YearError):
            parse_year('ongoing', 'from')

    def test_dating_follows_the_photracs_save_rules(self):
        d = parse_dating({'from': {'earliest': 1964, 'latest': 1965, 'circa': True}, 'to': 'ongoing',
                          'dating_certainty': 'SURE', 'dating_reason': 'r'})
        self.assertEqual(d, {'from_earliest': 1964, 'from_latest': 1965, 'from_circa': True, 'to_earliest': None,
                             'to_latest': None, 'to_ongoing': True, 'dating_certainty': 'SURE',
                             'dating_reason': 'r'})
        self.assertEqual(parse_dating({})['dating_certainty'], 'UNKNOWN')
        for bad in ({'from': 1990, 'to': 1980}, {'to': {'earliest': 1, 'latest': 2, 'circa': True}},
                    {'dating_certainty': 'wahrscheinlich'}, {'dating_reason': 'x' * 256}):
            with self.assertRaises(YearError):
                parse_dating(bad)

    def test_company_relations_accept_the_pilot_and_the_full_form(self):
        pilot = {'to': 'maker:rietzschel', 'kind': 'TAKEOVER', 'from': 1925}
        full = {'to': 'maker:rietzschel', 'kind': 'TAKEOVER', 'from_year': 1925, 'to_year': 1930}
        self.assertEqual(relation_years(pilot), (1925, None))
        self.assertEqual(relation_years(full), (1925, 1930))
        self.assertEqual(relation_target(pilot), 'maker:rietzschel')
        self.assertEqual(relation_target(full), 'maker:rietzschel')


class LoadTest(unittest.TestCase):
    def test_the_header_is_checked(self):
        with TempDir() as d:
            write_export(d, {'mounts.yaml': []})
            self.assertEqual(load_file(os.path.join(d, 'mounts.yaml'))['records'], [])
            with open(os.path.join(d, 'lens.yaml'), 'w') as f:
                f.write('export: mounts.yaml\nformat_version: 1\ngenerated: x\nmakers: []\nrecords: []\n')
            with self.assertRaises(ExportError):
                load_file(os.path.join(d, 'lens.yaml'))
            with open(os.path.join(d, 'lens.yaml'), 'w') as f:
                f.write('export: lens.yaml\nformat_version: 2\ngenerated: x\nmakers: []\nrecords: []\n')
            with self.assertRaises(ExportError):
                load_file(os.path.join(d, 'lens.yaml'))

    def test_unknown_files_are_listed_not_read(self):
        with TempDir() as d:
            write_export(d, {'mounts.yaml': []})
            with open(os.path.join(d, 'cameras.yaml'), 'w') as f:
                f.write('nonsense: [')
            files, unknown = load_dir(d)
            self.assertEqual(list(files), ['mounts.yaml'])
            self.assertEqual(unknown, ['cameras.yaml'])


class FieldMapTest(unittest.TestCase):
    def test_the_map_is_well_formed(self):
        self.assertEqual(fieldmap.check_map(), [])

    def test_every_field_of_the_pilot_has_a_phase(self):
        files, _ = load_dir(PILOT)
        unmapped = set()
        for name, data in files.items():
            for r in data['records']:
                unmapped |= {(name, 'record', k) for k in r if fieldmap.phase_of(name, 'record', k) is None}
                for (f, lvl) in fieldmap.NESTED:
                    if f == name:
                        for c in r.get(lvl) or []:
                            unmapped |= {(name, lvl, k) for k in c if fieldmap.phase_of(name, lvl, k) is None}
            for top in data:
                if top not in ('export', 'format_version', 'generated', 'makers', 'records', 'skipped'):
                    self.assertIn((name, top), fieldmap.TOP_LISTS)
        self.assertEqual(unmapped, set())

    def test_files_feed_the_phases_of_ia(self):
        # round 119 example: lens_model.yaml feeds B2, B3, B6, B7 and B8 (and B12
        # with its sources); lens.yaml feeds B3 and B4
        self.assertEqual(fieldmap.phases_of_file('lens_model.yaml'), ['B2', 'B3', 'B6', 'B7', 'B8', 'B12'])
        self.assertEqual(fieldmap.phases_of_file('lens.yaml'), ['B3', 'B4', 'B12'])
        self.assertEqual(fieldmap.phase_of('lens_model.yaml', 'record', 'producer'), 'B6')
        self.assertEqual(fieldmap.phase_of('lens.yaml', 'lenses', 'shutter_options'), 'B4')
        self.assertEqual(fieldmap.main_phase('sources.yaml'), 'B0')


if __name__ == '__main__':
    unittest.main()
