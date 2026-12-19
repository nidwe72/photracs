#!/usr/bin/env python3
"""V0014 The lenses list (lens phase L4b, 2026-12-14; lenses.md L6.1, L13).

  python3 V0014__lenses_view.py <db> [--dry-run]

Adds the view `lenses` (ENTITY_LIST on CameraLens, fixed id 21: the first
node of the view tree, before `lensModels` 22 and `companies` 35) with the
columns of L6.1 and the form `lensForm` (V0013); "+" stays active (default),
a lens created there chooses its model in the searchable model select.
The provider `lensesByProducer` sorts by the producer's company, the
model and the mount. Rows are found by (parent, type, code); a real run is
refused when the ledger already holds V0014; the ledger row is written in
the same transaction.
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0014'
NAME = 'lenses_view'


class Stop(Exception):
    pass


def N(type_code, code, enum=None, *children, id=None):
    return {'type': type_code, 'code': code, 'enum': enum, 'children': list(children), 'id': id}


def sort_field(code, field):
    return N('SortField', code, None, N('SortFieldField', field), N('SortDirection', 'ASC', 'ASC'))


def column(code, key, header):
    return N('TableColumn', code, None, N('TableColumnKey', key), N('TableColumnHeader', header))


CONFIG = [
    N('EntityProvider', 'lensesByProducer', None,
      N('EntityProviderEntityType', 'CAMERA_LENS', 'CAMERA_LENS'),
      sort_field('sortByProducer', 'model.producer.company.name'),
      sort_field('sortByModel', 'model.name'),
      sort_field('sortByMount', 'mount.name')),
    N('ViewNode', 'lenses', None,
      N('ViewNodeType', 'lenses_type', 'ENTITY_LIST'),
      N('ViewNodeLabel', 'Lenses'),
      N('ViewNodeProviderRef', 'lensesByProducer'),
      N('ViewNodeDataFormRef', 'lensForm'),
      column('col_producer', 'model.producer.company.name', 'Producer'),
      column('col_lens', 'model.name', 'Lens'),
      column('col_mount', 'mount.name', 'Mount'),
      column('col_focal', 'model.focal', 'Focal length'),
      column('col_aperture', 'model.aperture', 'Aperture'),
      column('col_kind', 'model.kind', 'Kind'),
      column('col_year', 'model.year', 'Year'),
      id=21),
]


def ensure(conn, types, parent_id, n, added):
    t = types[n['type']]
    row = conn.execute('SELECT id FROM app_config_object WHERE parent_object_id = ? AND type_id = ? AND code = ?',
                       (parent_id, t, n['code'])).fetchone()
    if row:
        node_id = row[0]
    elif n['id'] is not None:
        taken = conn.execute('SELECT code FROM app_config_object WHERE id = ?', (n['id'],)).fetchone()
        if taken:
            raise Stop(f'id {n["id"]} for {n["code"]} is taken by {taken[0]}')
        conn.execute('INSERT INTO app_config_object (id, code, enum_value, parent_object_id, type_id) VALUES (?, ?, ?, ?, ?)',
                     (n['id'], n['code'], n['enum'], parent_id, t))
        node_id = n['id']
        added.append(n['code'])
    else:
        node_id = conn.execute('INSERT INTO app_config_object (code, enum_value, parent_object_id, type_id) VALUES (?, ?, ?, ?)',
                               (n['code'], n['enum'], parent_id, t)).lastrowid
        added.append(n['code'])
    for c in n['children']:
        ensure(conn, types, node_id, c, added)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    db, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(db, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {db}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0013'").fetchone():
        raise Stop('needs V0013 (lensForm)')
    types = dict(conn.execute('SELECT code, id FROM app_config_type'))
    added = []
    conn.execute('BEGIN')
    try:
        root = conn.execute("SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id "
                            "WHERE t.code = 'AppConfig' AND o.code = 'default'").fetchone()[0]
        for n in CONFIG:
            ensure(conn, types, root, n, added)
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
    print(f'{"DRY RUN (nothing written)" if dry else "applied"}: {db}: {len(added)} configuration rows added')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv))
    except Stop as e:
        print(f'{VERSION}: {e}', file=sys.stderr)
        sys.exit(2)
