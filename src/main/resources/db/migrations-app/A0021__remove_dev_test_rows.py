#!/usr/bin/env python3
"""V0021 Remove the dev-only test rows (topic CW51A, phase W9, app use
AU6; 2026-12-15; review 6 R6-5, decision N2; lenses.md L17.9).

  python3 V0021__remove_dev_test_rows.py <db> [--dry-run]

Hand-made test rows that exist only in the dev DB are deleted, each by
its id AND what it must hold (name, parent), children first:

  lens 11312 (model 7790, mount 1, 1900-1901)
  lens model 7790 "TestLens001"
  mount assignment 10 (camera producer 14, mount 1)
  camera producer 14 (the camera role of company 326, no years)
  company name 582 "TC01" (company 326)
  company 326 "TestCompany"

A row that is not there is skipped (the snapshot has none of them, so
the script is a no-op there and only writes its ledger row). A row whose
id exists but whose values do not match stops the script without
changing anything, and so does any other row still pointing at a row to
be deleted. Company 324 "testCP001" stays (both DBs; used by tests).
A real run is refused when the ledger already holds V0021; the ledger
row is written in the same transaction.
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0021'
NAME = 'remove_dev_test_rows'

# (table, id, expected values, label) in delete order (children first)
ROWS = [
    ('camera_lens', 11312, {'model_id': 7790, 'mount_id': 1, 'from_year': 1900, 'to_year': 1901}, 'lens 11312'),
    ('camera_lens_model', 7790, {'name': 'TestLens001'}, 'lens model 7790 TestLens001'),
    ('camera_lens_mount_2_camera_producer', 10, {'camera_producer_id': 14, 'camera_lens_mount_id': 1},
     'mount assignment 10'),
    ('camera_producer', 14, {'company_id': 326, 'from_year': None, 'to_year': None}, 'camera producer 14'),
    ('company_name', 582, {'company_id': 326, 'name': 'TC01'}, 'company name 582 TC01'),
    ('photo_equipment_company', 326, {'name': 'TestCompany'}, 'company 326 TestCompany'),
]

# Rows that would be left pointing at a deleted row: (table, column, deleted id, allowed own ids)
REFERENCES = [
    ('camera_lens', 'model_id', 7790, {11312}),
    ('camera', 'producer_id', 14, set()),
    ('camera', 'camera_lens_mount_2_camera_producer_id', 10, set()),
    ('camera_lens_mount_2_camera_producer', 'camera_producer_id', 14, {10}),
    ('company_name', 'company_id', 326, {582}),
    ('camera_producer', 'company_id', 326, {14}),
    ('camera_lens_producer', 'company_id', 326, set()),
]


class Stop(Exception):
    pass


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0020'").fetchone():
        raise Stop('needs V0020')
    report = []
    conn.execute('BEGIN')
    try:
        for table, column, target, own in REFERENCES:
            ids = {r[0] for r in conn.execute(f'SELECT id FROM {table} WHERE {column} = ?', (target,))}
            if ids - own:
                raise Stop(f'{table}.{column} = {target} still used by rows {sorted(ids - own)}')
        for table, row_id, expected, label in ROWS:
            columns = list(expected)
            row = conn.execute(f'SELECT {", ".join(columns)} FROM {table} WHERE id = ?', (row_id,)).fetchone()
            if row is None:
                report.append(f'{label}: not there, skipped')
                continue
            found = dict(zip(columns, row))
            if found != expected:
                raise Stop(f'{label}: found {found}, expected {expected}; nothing deleted')
            conn.execute(f'DELETE FROM {table} WHERE id = ?', (row_id,))
            report.append(f'{label}: deleted {found}')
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
