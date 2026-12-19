#!/usr/bin/env python3
"""V0015 Lens enum fields as dropdowns (topic CW51A, phase W3, app use AU1;
2026-12-15; lenses.md L8 point 1).

  python3 V0015__lens_enum_selects.py <db> [--dry-run]

Since the framework fills the options of a SELECT bound to an enum from
the enum's constants (dataForms.md, "Options of SELECT and RADIO_GROUP
from an enum binding"), the two enum fields that V0013 made read-only
text become editable dropdowns:

- `lensModelForm.kind` (CameraLensModel.kind, CameraLensKind),
- `lensForm.mountCertainty` (CameraLens.mountCertainty, MountCertainty):

their DataFormElementType goes from INPUT_STRING to SELECT and their
Editable from false to true. Rows are found by (form code, element code,
type code), never by id; a row that does not hold the expected old value
stops the script. A real run is refused when the ledger already holds
V0015; the ledger row is written in the same transaction.
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0015'
NAME = 'lens_enum_selects'

# (form, element, child type, column, old value, new value)
CHANGES = [
    ('lensModelForm', 'kind', 'DataFormElementType', 'enum_value', 'INPUT_STRING', 'SELECT'),
    ('lensModelForm', 'kind', 'Editable', 'code', 'false', 'true'),
    ('lensForm', 'mountCertainty', 'DataFormElementType', 'enum_value', 'INPUT_STRING', 'SELECT'),
    ('lensForm', 'mountCertainty', 'Editable', 'code', 'false', 'true'),
]


class Stop(Exception):
    pass


def child_row(conn, form, element, child_type):
    rows = conn.execute("""
        SELECT c.id, c.code, c.enum_value
        FROM app_config_object f
        JOIN app_config_type ft ON ft.id = f.type_id AND ft.code = 'DataForm'
        JOIN app_config_object e ON e.parent_object_id = f.id AND e.code = ?
        JOIN app_config_type et ON et.id = e.type_id AND et.code = 'DataFormElement'
        JOIN app_config_object c ON c.parent_object_id = e.id
        JOIN app_config_type ct ON ct.id = c.type_id AND ct.code = ?
        WHERE f.code = ?""", (element, child_type, form)).fetchall()
    if len(rows) != 1:
        raise Stop(f'{form}.{element}: expected one {child_type} row, found {len(rows)}')
    return rows[0]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    db, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(db, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {db}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0013'").fetchone():
        raise Stop('needs V0013 (lensModelForm, lensForm)')
    changed = []
    conn.execute('BEGIN')
    try:
        for form, element, child_type, column, old, new in CHANGES:
            row_id, code, enum_value = child_row(conn, form, element, child_type)
            current = code if column == 'code' else enum_value
            if current != old:
                raise Stop(f'{form}.{element} {child_type} (row {row_id}) is {current!r}, expected {old!r}')
            conn.execute(f'UPDATE app_config_object SET {column} = ? WHERE id = ?', (new, row_id))
            changed.append(f'{form}.{element} {child_type} row {row_id}: {old} -> {new}')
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
    for c in changed:
        print(f'  {c}')
    print(f'{"DRY RUN (nothing written)" if dry else "applied"}: {db}: {len(changed)} configuration rows changed')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv))
    except Stop as e:
        print(f'{VERSION}: {e}', file=sys.stderr)
        sys.exit(2)
