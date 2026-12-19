#!/usr/bin/env python3
"""V0066 Relations to this model on the model form (lens bug fix LB6 with
LQ2; 2026-12-18; lenses.md "Bug fixes after the build", gridElement.md
G9.8.4).

Side: app

  python3 V0066__model_relations_to.py <db> [--dry-run]

The gap: a model relation is stored on one model (`fromModel`), e.g. model
105 "7Artisans 7,5 mm f/2,8 ED Fisheye II" SUCCESSOR to model 106. V0048
gave the model form only the table `relations` (the relations the model's
own record carries); its header left "a second table with the parent
reference `toModel`" for later, so the older model's form showed nothing.

Fix (user, LB6 = A, LQ2 = A): the model form `lensModelForm` gets a second,
read-only table `relationsTo` (the relations other models name it in) after
`relations`, before `marketPrices`:

- provider `relationsToModel` (CAMERA_LENS_MODEL_RELATION, sorted by kind);
- GRID `relationsTo`: columns Kind (`kind`), From model (`fromModel`,
  renderer lensModelCaption), Certainty, Note; parent reference `toModel`;
  no row form (a relation is added on the model that carries it);
  `Editable` false = a read-only table (no "+", no edit, no delete; V0065).

The label stays the element code (form labels come with the CW51B form
layout). `marketPrices` moves behind the new table (Db.move, as V0050). Rows
are found by code and parent, never by id; the script checks the form's
elements are as V0050 left them, the new codes do not exist and the
renderer lensModelCaption does, else it stops. "Already applied" and
"predecessor present" are checked by number (specifications.md L2): a real
run is refused when the ledger holds 0066, and it needs 0065. The ledger row
is written in the same transaction. The Db helper is a copy of V0050's.
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0066'
NAME = 'model_relations_to'
PREDECESSOR = '0065'

MODEL_FORM = 'lensModelForm'
MODEL_FORM_BEFORE = ['producer', 'company', 'soldUnder', 'name', 'kind', 'summary', 'description', 'fromEarliest',
                     'fromLatest', 'fromCirca', 'toEarliest', 'toLatest', 'toOngoing', 'datingCertainty',
                     'datingReason', 'format', 'imageCircleMm', 'converterFactor', 'note', 'milestone',
                     'milestoneReason', 'versions', 'lenses', 'names', 'constructions', 'lines', 'builders',
                     'relations', 'marketPrices']
MODEL_FORM_AFTER = MODEL_FORM_BEFORE[:-1] + ['relationsTo', 'marketPrices']

PROVIDER, PROVIDER_ENTITY, PROVIDER_SORTS = 'relationsToModel', 'CAMERA_LENS_MODEL_RELATION', ['kind']
TABLE = 'relationsTo'
COLUMNS = [  # (column code, key, header, renderer)
    ('col_kind', 'kind', 'Kind', None),
    ('col_fromModel', 'fromModel', 'From model', 'lensModelCaption'),
    ('col_certainty', 'certainty', 'Certainty', None),
    ('col_note', 'note', 'Note', None),
]
PARENT_REFERENCE = 'toModel'


class Stop(Exception):
    pass


class Db:
    def __init__(self, conn):
        self.conn = conn
        self.types = dict(conn.execute('SELECT code, id FROM app_config_type').fetchall())
        self.moved = []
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

    def subtree(self, root):
        out = [root]
        for c in self.children(root):
            out += self.subtree(c[0])
        return out

    def move(self, root):
        """Gives a whole subtree new ids above all others, in its own order (R6-4)."""
        first = None
        for old in self.subtree(root):
            new = self.conn.execute('SELECT MAX(id) + 1 FROM app_config_object').fetchone()[0]
            self.conn.execute('UPDATE app_config_object SET id = ? WHERE id = ?', (new, old))
            self.conn.execute('UPDATE app_config_object SET parent_object_id = ? WHERE parent_object_id = ?',
                              (new, old))
            first = first or new
            self.moved.append((old, new))
        return first


def by_code(db, parent, type_code, expected, what):
    rows = db.children(parent, type_code)
    codes = [r[1] for r in rows]
    if codes != expected:
        raise Stop(f'{what}: expected {expected}, found {codes}')
    return {r[1]: r[0] for r in rows}


def provider(db, root, code, entity, sorts):
    p = db.insert(code, None, root, 'EntityProvider')
    db.insert(entity, entity, p, 'EntityProviderEntityType')
    for i, field in enumerate(sorts, 1):
        s = db.insert(f'sortBy{i}', None, p, 'SortField')
        db.insert(field, None, s, 'SortFieldField')
        db.insert('ASC', 'ASC', s, 'SortDirection')


def read_only_table(db, form, code, columns, parent_reference, provider_ref):
    """A GRID without a row form and with Editable false: a read-only table (G9.8.4)."""
    g = db.insert(code, None, form, 'DataFormElement')
    db.insert('GRID', 'GRID', g, 'DataFormElementType')
    db.insert(provider_ref, None, g, 'EntityProviderRef')
    for c_code, key, header, renderer in columns:
        c = db.insert(c_code, None, g, 'GridTableColumn')
        db.insert(key, None, c, 'GridTableColumnKey')
        db.insert(header, None, c, 'GridTableColumnHeader')
        if renderer:
            db.insert(renderer, None, c, 'GridTableColumnRendererRef')
    db.insert('false', None, g, 'Editable')
    db.insert(parent_reference, None, g, 'ParentReference')
    return g


def migrate(db, report):
    conn = db.conn
    root = db.one("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                     WHERE t.code = 'AppConfig'""", (), 'AppConfig root')

    def node(type_code, code):
        return db.one("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                         WHERE t.code = ? AND o.code = ?""", (type_code, code), f'{type_code} {code}')

    def exists(type_code, code):
        return conn.execute("""SELECT 1 FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                               WHERE t.code = ? AND o.code = ?""", (type_code, code)).fetchone() is not None

    # ── the state before ──
    if exists('EntityProvider', PROVIDER):
        raise Stop(f'provider {PROVIDER} exists already')
    node('EntityRenderer', 'lensModelCaption')
    node('EntityProvider', 'relationsOfModel')
    model_form = node('DataForm', MODEL_FORM)
    elements = by_code(db, model_form, 'DataFormElement', MODEL_FORM_BEFORE, MODEL_FORM)

    # ── the new provider and table; marketPrices moves behind it ──
    provider(db, root, PROVIDER, PROVIDER_ENTITY, PROVIDER_SORTS)
    table = read_only_table(db, model_form, TABLE, COLUMNS, PARENT_REFERENCE, PROVIDER)
    db.move(elements['marketPrices'])

    # ── the state after ──
    by_code(db, model_form, 'DataFormElement', MODEL_FORM_AFTER, MODEL_FORM)
    report += [
        f'inserted {db.inserted} rows, moved {len(db.moved)}, ids up to '
        + str(conn.execute('SELECT MAX(id) FROM app_config_object').fetchone()[0]),
        f'provider {PROVIDER}, read-only table {MODEL_FORM}.{TABLE} (element {table}, parent reference '
        f'{PARENT_REFERENCE})',
        f'{MODEL_FORM}: ' + ', '.join(c[1] for c in db.children(model_form, 'DataFormElement')),
    ]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    number = VERSION[1:]
    if conn.execute('SELECT 1 FROM db_migration WHERE substr(version, 2) = ?', (number,)).fetchone() and not dry:
        raise Stop(f'{number} is already in the ledger of {path}')
    if not conn.execute('SELECT 1 FROM db_migration WHERE substr(version, 2) = ?', (PREDECESSOR,)).fetchone():
        raise Stop(f'needs {PREDECESSOR}')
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
