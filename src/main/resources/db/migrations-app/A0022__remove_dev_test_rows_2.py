#!/usr/bin/env python3
"""V0022 Remove the last dev-only test rows (lens model update, phase R0,
decision IR; 2026-12-17; lenses.md L18.19).

  python3 V0022__remove_dev_test_rows_2.py <db> [--dry-run]

Test rows entered by hand in the dev DB after V0021 are deleted, each by
its id AND what it must hold (name, parent), children first, so that dev
and snapshot hold the same rows (7,789 models, 11,311 lenses, 321 lens
producers, 13 camera producers):

  lens 11312 (model 7790, mount 1, no years)
  lens model 7790 "TestLensModel" (lens producer 322)
  lens producer 322 (the lens role of company 324, 2026-2026)
  camera producer 14 (the camera role of company 324, 2026-2026)

A row that is not there is skipped (the snapshot has none of them, so
the script is a no-op there and only writes its ledger row). A row whose
id exists but whose values do not match stops the script without
changing anything, and so does any other row still pointing at a row to
be deleted. Company 324 "testCP001" stays (both DBs; used by tests).
A real run is refused when the ledger already holds V0022; the ledger
row is written in the same transaction.
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0022'
NAME = 'remove_dev_test_rows_2'

# (table, id, expected values, label) in delete order (children first)
ROWS = [
    ('camera_lens', 11312, {'model_id': 7790, 'mount_id': 1, 'from_year': None, 'to_year': None}, 'lens 11312'),
    ('camera_lens_model', 7790, {'name': 'TestLensModel', 'producer_id': 322}, 'lens model 7790 TestLensModel'),
    ('camera_lens_producer', 322, {'company_id': 324, 'from_year': 2026, 'to_year': 2026}, 'lens producer 322'),
    ('camera_producer', 14, {'company_id': 324, 'from_year': 2026, 'to_year': 2026}, 'camera producer 14'),
]

# Rows that would be left pointing at a deleted row: (table, column, deleted id, allowed own ids)
REFERENCES = [
    ('camera_lens', 'model_id', 7790, {11312}),
    ('camera_lens_model', 'producer_id', 322, {7790}),
    ('camera', 'producer_id', 14, set()),
    ('camera_lens_mount', 'producer_id', 14, set()),
    ('camera_lens_mount_2_camera_producer', 'camera_producer_id', 14, set()),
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
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0021'").fetchone():
        raise Stop('needs V0021')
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
