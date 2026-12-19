#!/usr/bin/env python3
"""V0055 The direction of a company relation on the screens (lens model
update, phase B6b; 2026-12-18; lenses.md L18.9, L18.19 B6b, L18.33 RDR).

  python3 V0055__company_relation_direction_screens.py <db> [--dry-run]

V0054 stored `company_relation.directed` (true: the company acts on the
other company: TAKEOVER buyer -> bought, SPIN_OFF parent -> new firm,
CONTRACT client -> builder, DISTRIBUTION distributor -> maker; false: no
direction, MERGER and PARTNER). It becomes visible and editable:

- relation form `companyRelationForm`: `directed` (CHECKBOX) after
  `otherCompany`, before the years (fromYear, toYear, certainty and note
  move behind it, Db.move);
- company form `companyForm`, table `relations` (the company acts when
  directed): column Directed (`directed`) after Other company; table
  `relationsTo` (the other company acts on it when directed): column
  Directed after Company; the later columns move behind it.

Labels stay element codes (form layout is CW51B). Rows are found by code and
parent, never by id; the script checks the form and the two tables are as
V0050 left them and V0054 is applied, else it stops. A real run is refused
when the ledger already holds V0055; the ledger row is written in the same
transaction. The Db helper is a copy of V0019's (ledger checksum, L18.19).
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0055'
NAME = 'company_relation_direction_screens'

RELATION_FORM = 'companyRelationForm'
RELATION_FORM_BEFORE = ['company', 'kind', 'otherCompany', 'fromYear', 'toYear', 'certainty', 'note']
RELATION_FORM_AFTER = RELATION_FORM_BEFORE[:3] + ['directed'] + RELATION_FORM_BEFORE[3:]
COMPANY_FORM = 'companyForm'
TABLES = {  # table -> (columns before, the column after which Directed goes)
    'relations': (['col_kind', 'col_other', 'col_from', 'col_to', 'col_certainty', 'col_note'], 'col_other'),
    'relationsTo': (['col_kind', 'col_company', 'col_from', 'col_to', 'col_certainty', 'col_note'], 'col_company'),
}


class Stop(Exception):
    pass


# ── rows (copy of V0019's Db helper) ────────────────────────────────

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


def migrate(db, report):
    conn = db.conn

    def node(type_code, code):
        return db.one("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                         WHERE t.code = ? AND o.code = ?""", (type_code, code), f'{type_code} {code}')

    # ── the state before ──
    if 'directed' not in [r[1] for r in conn.execute('PRAGMA table_info(company_relation)')]:
        raise Stop('company_relation has no column directed (V0054)')
    rf = node('DataForm', RELATION_FORM)
    elements = by_code(db, rf, 'DataFormElement', RELATION_FORM_BEFORE, RELATION_FORM)
    cf = node('DataForm', COMPANY_FORM)
    grids = {r[1]: r[0] for r in db.children(cf, 'DataFormElement') if r[1] in TABLES}
    if sorted(grids) != sorted(TABLES):
        raise Stop(f'{COMPANY_FORM}: tables {sorted(TABLES)} expected, found {sorted(grids)}')
    columns = {t: by_code(db, grids[t], 'GridTableColumn', TABLES[t][0], f'{COMPANY_FORM}.{t}') for t in TABLES}

    # ── the relation form ──
    e = db.insert('directed', None, rf, 'DataFormElement')
    db.insert('directed_type', 'CHECKBOX', e, 'DataFormElementType')
    db.insert('directed', None, e, 'DataBinding')
    db.insert('true', None, e, 'Editable')
    for code in RELATION_FORM_BEFORE[3:]:
        db.move(elements[code])

    # ── the two tables of the company form ──
    for t, (before, after) in TABLES.items():
        c = db.insert('col_directed', None, grids[t], 'GridTableColumn')
        db.insert('directed', None, c, 'GridTableColumnKey')
        db.insert('Directed', None, c, 'GridTableColumnHeader')
        for code in before[before.index(after) + 1:]:
            db.move(columns[t][code])

    # ── the result, read back ──
    by_code(db, rf, 'DataFormElement', RELATION_FORM_AFTER, f'{RELATION_FORM} after')
    for t, (before, after) in TABLES.items():
        i = before.index(after) + 1
        by_code(db, grids[t], 'GridTableColumn', before[:i] + ['col_directed'] + before[i:], f'{COMPANY_FORM}.{t} after')
    report += [
        f'inserted {db.inserted} rows, moved {len(db.moved)}, ids up to '
        + str(conn.execute('SELECT MAX(id) FROM app_config_object').fetchone()[0]),
        f'{RELATION_FORM}: ' + ', '.join(RELATION_FORM_AFTER),
    ]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0054'").fetchone():
        raise Stop('needs V0054')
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
