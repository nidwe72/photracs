#!/usr/bin/env python3
"""V0065 Read-only lists of records that belong elsewhere (lens bug fix
LB3 with LQ1 and LQ3; 2026-12-18; lenses.md "Bug fixes after the build",
gridElement.md G9.8.4).

Side: app

  python3 V0065__model_lens_list_read_only.py <db> [--dry-run]

The bug: the model form lists its lenses without "+" and without a row
form (a lens is added in its version's table), but every row still had the
delete icon, so a lens could be deleted from the model form. The same gap
had the construction form's model list and the line group form's line list
(a delete there removed a whole child lens line).

Fix (user, LB3 = A, LQ1 = A, LQ3 = A): a table whose existing setting
`Editable` is false is read-only: no "+", no edit, no delete (framework
code, gridElement.md G9.8.4). This script sets `Editable` from true to false
on the three tables:

  lensModelForm.lenses, constructionForm.models, lensLineForm.lines

Each must be a GRID without a row form (no `GridDataFormRef`) whose
`Editable` row is 'true', else the script stops. Rows are found by code and
type, never by id. "Already applied" and "predecessor present" are checked
by number (specifications.md L2): a real run is refused when the ledger
holds 0065, and it needs 0064. The ledger row is written in the same
transaction.
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0065'
NAME = 'model_lens_list_read_only'
PREDECESSOR = '0064'

TABLES = [('lensModelForm', 'lenses'), ('constructionForm', 'models'), ('lensLineForm', 'lines')]


class Stop(Exception):
    pass


def one(conn, sql, args, what):
    rows = conn.execute(sql, args).fetchall()
    if len(rows) != 1:
        raise Stop(f'{what}: expected one row, found {len(rows)}')
    return rows[0]


def children(conn, parent, type_code):
    return conn.execute("""SELECT o.id, o.code, o.enum_value FROM app_config_object o
                           JOIN app_config_type t ON t.id = o.type_id
                           WHERE o.parent_object_id = ? AND t.code = ?""", (parent, type_code)).fetchall()


def migrate(conn, report):
    for form_code, element_code in TABLES:
        what = f'{form_code}.{element_code}'
        (form,) = one(conn, """SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                               WHERE t.code = 'DataForm' AND o.code = ?""", (form_code,), f'form {form_code}')
        (element,) = one(conn, """SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                                  WHERE t.code = 'DataFormElement' AND o.parent_object_id = ? AND o.code = ?""",
                         (form, element_code), what)
        kinds = children(conn, element, 'DataFormElementType')
        if [k[2] for k in kinds] != ['GRID']:
            raise Stop(f'{what}: not a GRID ({kinds})')
        if children(conn, element, 'GridDataFormRef'):
            raise Stop(f'{what}: has a row form, expected a list without one')
        editable = children(conn, element, 'Editable')
        if len(editable) != 1 or editable[0][1] != 'true':
            raise Stop(f'{what}: expected one Editable row "true", found {editable}')
        conn.execute("UPDATE app_config_object SET code = 'false' WHERE id = ?", (editable[0][0],))
        report.append(f'{what} (element {element}): Editable {editable[0][0]} true -> false (read-only table)')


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
        migrate(conn, report)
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
