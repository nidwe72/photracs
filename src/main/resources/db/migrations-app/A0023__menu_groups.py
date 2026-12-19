#!/usr/bin/env python3
"""V0023 Menu groups for today's 10 lists (lens model update, phase A0,
decisions UN and IC; 2026-12-17; lenses.md L18.19).

  python3 V0023__menu_groups.py <db> [--dry-run]

Four ViewNodes of ViewNodeType GROUP, each with a ViewNodeLabel, are
added under the root, and the ten list views move into them:

  grpLenses     "Lenses"               lenses, lensModels
  grpMounts     "Mounts and shutters"  cameraLensMounts, lensMountMappings
  grpCompanies  "Companies"            companies, cameraProducers
  grpCameras    "Cameras"              cameras, Nikon, Minolta, chinonCameras

The group codes start with "grp" because view codes are unique in the
whole tree and `lenses`, `companies` and `cameras` already exist
(review 8 F3). The list views are found by code under the root, never by
id (review 8 F16), and only their parent changes: a child view keeps its
type and children (AppConfigTreeBuilder.buildViewNode). No Db.move: the
groups get the highest ids, so after A0 the root holds only the four
groups in this order, and inside each group the order already follows
the ids of the lists (review 8 F3).

The script checks that the root holds exactly these ten views and no
view with a group code, else it stops without changing anything. A real
run is refused when the ledger already holds V0023; the ledger row is
written in the same transaction.
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0023'
NAME = 'menu_groups'

# (group code, label, list view codes in today's id order)
GROUPS = [
    ('grpLenses', 'Lenses', ['lenses', 'lensModels']),
    ('grpMounts', 'Mounts and shutters', ['cameraLensMounts', 'lensMountMappings']),
    ('grpCompanies', 'Companies', ['companies', 'cameraProducers']),
    ('grpCameras', 'Cameras', ['cameras', 'Nikon', 'Minolta', 'chinonCameras']),
]


class Stop(Exception):
    pass


class Db:
    """Row helper, copied from V0019 (the ledger checksum covers it)."""

    def __init__(self, conn):
        self.conn = conn
        self.types = dict(conn.execute('SELECT code, id FROM app_config_type').fetchall())
        self.inserted = 0

    def insert(self, code, enum_value, parent, type_code):
        if type_code not in self.types:
            raise Stop(f'no type {type_code}')
        cur = self.conn.execute(
            'INSERT INTO app_config_object (code, enum_value, parent_object_id, type_id) VALUES (?, ?, ?, ?)',
            (code, enum_value, parent, self.types[type_code]))
        self.inserted += 1
        return cur.lastrowid

    def children(self, parent, type_code=None):
        sql = """SELECT o.id, o.code, o.enum_value, t.code FROM app_config_object o
                 JOIN app_config_type t ON t.id = o.type_id WHERE o.parent_object_id = ?"""
        args = [parent]
        if type_code:
            sql += ' AND t.code = ?'
            args.append(type_code)
        return self.conn.execute(sql + ' ORDER BY o.id', args).fetchall()

    def one(self, sql, args, what):
        rows = self.conn.execute(sql, args).fetchall()
        if len(rows) != 1:
            raise Stop(f'{what}: expected one row, found {len(rows)}')
        return rows[0][0]


def migrate(db, report):
    root = db.one("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                     WHERE o.parent_object_id IS NULL AND t.code = 'AppConfig'""", [], 'root AppConfig')
    views = db.children(root, 'ViewNode')
    codes = [v[1] for v in views]
    expected = [c for _, _, lists in GROUPS for c in lists]
    if sorted(codes) != sorted(expected):
        raise Stop(f'root views are {codes}, expected {sorted(expected)}')
    all_views = {r[0] for r in db.conn.execute(
        """SELECT o.code FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
           WHERE t.code = 'ViewNode'""")}
    taken = [g for g, _, _ in GROUPS if g in all_views]
    if taken:
        raise Stop(f'view codes already used: {taken}')
    by_code = {v[1]: v[0] for v in views}
    for code, label, lists in GROUPS:
        group = db.insert(code, None, root, 'ViewNode')
        db.insert(f'{code}_type', 'GROUP', group, 'ViewNodeType')
        db.insert(label, None, group, 'ViewNodeLabel')
        ids = [by_code[c] for c in lists]
        if ids != sorted(ids):
            raise Stop(f'{code}: lists {lists} are not in id order {ids}; would need Db.move')
        for c in lists:
            db.conn.execute('UPDATE app_config_object SET parent_object_id = ? WHERE id = ?', (group, by_code[c]))
        report.append(f'{code} ({group}) "{label}": {", ".join(f"{c} ({by_code[c]})" for c in lists)}')
    left = [v[1] for v in db.children(root, 'ViewNode')]
    if left != [g for g, _, _ in GROUPS]:
        raise Stop(f'root views after the move are {left}')
    report.append(f'{db.inserted} rows inserted, {len(expected)} views re-parented')


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0022'").fetchone():
        raise Stop('needs V0022')
    report = []
    conn.execute('BEGIN')
    try:
        migrate(Db(conn), report)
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
