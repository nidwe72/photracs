#!/usr/bin/env python3
"""V0017 Year fields as year pickers with validity rules (topic CW51A,
phase W7, app uses AU2 and AU3 without the lens model's number rules;
2026-12-15; validity.md, dataForms.md "Year picker").

  python3 V0017__year_pickers_and_rules.py <db> [--dry-run]

The 10 editable year elements of the photo app's forms (YEARS below)

- change their DataFormElementType from INPUT_NUMBER to YEAR_PICKER;
- get a ValidityRule (`<element>_validity`) naming a generated
  BOOLEAN_VALUE expression (INJECTABLE_CLASS with its own message,
  review 6 R6-9):
  - every year: empty, or 1700 .. next year, the next year computed when
    the rule runs ("Year must be between 1700 and <next year>.");
  - a "to" year also: not before its "from" year of the same record
    ("Must not be before <from label>.", the label the form shows,
    which is the element code).

Not touched: the two locked dotted years of the cameraProducer form
(company.foundedYear/closedYear, Editable false): they stay INPUT_NUMBER
without rules (review 4 R4-10; a locked field's rule would be skipped
anyway, validity.md VR5.4), and camera.releaseYear (a year-month).

Only rows are added (rule children at the end of each element, the
expressions under the root) and one value per element changed, so the
order of elements (row id) stays as it is (review 6 R6-4). Rows are found
by (form code, element code, type code), never by id; an element whose
type is not INPUT_NUMBER, or that already has a ValidityRule, or an
expression code that exists already, stops the script. A real run is
refused when the ledger already holds V0017; the ledger row is written in
the same transaction.
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0017'
NAME = 'year_pickers_and_rules'

# (form, element, entity class, getter, from element, from getter, expression code)
YEARS = [
    ('companyForm', 'foundedYear', 'PhotoEquipmentCompany', 'getFoundedYear', None, None, 'companyFoundedYearValid'),
    ('companyForm', 'closedYear', 'PhotoEquipmentCompany', 'getClosedYear', 'foundedYear', 'getFoundedYear', 'companyClosedYearValid'),
    ('companyNameForm', 'fromYear', 'CompanyName', 'getFromYear', None, None, 'companyNameFromYearValid'),
    ('companyNameForm', 'toYear', 'CompanyName', 'getToYear', 'fromYear', 'getFromYear', 'companyNameToYearValid'),
    ('lensProducerForm', 'fromYear', 'CameraLensProducer', 'getFromYear', None, None, 'lensProducerFromYearValid'),
    ('lensProducerForm', 'toYear', 'CameraLensProducer', 'getToYear', 'fromYear', 'getFromYear', 'lensProducerToYearValid'),
    ('lensForm', 'fromYear', 'CameraLens', 'getFromYear', None, None, 'lensFromYearValid'),
    ('lensForm', 'toYear', 'CameraLens', 'getToYear', 'fromYear', 'getFromYear', 'lensToYearValid'),
    ('lensModelForm', 'year', 'CameraLensModel', 'getYear', None, None, 'lensModelYearValid'),
    ('lensModelForm', 'yearTo', 'CameraLensModel', 'getYearTo', 'year', 'getYear', 'lensModelYearToValid'),
]

FIRST_YEAR = 1700


def body(entity, getter, from_element, from_getter):
    """The expression: an INJECTABLE_CLASS body with execute() and getMessage()."""
    lines = [
        'private String message;',
        '',
        '@Override',
        'public void execute() {',
        f'    {entity} r = ({entity}) getInjectionContext().getEditorEntity();',
        f'    Integer year = r == null ? null : r.{getter}();',
        '    if (year == null) { setResult(true); return; }',
        '    int y = year.intValue();',
        '    int last = Year.now().getValue() + 1;',
        f'    if (y < {FIRST_YEAR} || y > last) {{',
        f'        message = "Year must be between {FIRST_YEAR} and " + last + ".";',
        '        setResult(false);',
        '        return;',
        '    }',
    ]
    if from_element:
        lines += [
            f'    Integer from = r.{from_getter}();',
            f'    message = "Must not be before {from_element}.";',
            '    setResult(from == null || y >= from.intValue());',
        ]
    else:
        lines += ['    setResult(true);']
    lines += [
        '}',
        '',
        '@Override',
        'public String getMessage() { return message; }',
    ]
    return '\n'.join(lines)


def description(form, element, from_element):
    text = f'{form}.{element}: empty, or {FIRST_YEAR} .. next year'
    if from_element:
        text += f', and not before {from_element}'
    return text + ' (validity rule, CW51A W7)'


class Stop(Exception):
    pass


def type_id(conn, code):
    row = conn.execute('SELECT id FROM app_config_type WHERE code = ?', (code,)).fetchone()
    if not row:
        raise Stop(f'no type {code}')
    return row[0]


def element_id(conn, form, element):
    rows = conn.execute("""
        SELECT e.id
        FROM app_config_object f
        JOIN app_config_type ft ON ft.id = f.type_id AND ft.code = 'DataForm'
        JOIN app_config_object e ON e.parent_object_id = f.id AND e.code = ?
        JOIN app_config_type et ON et.id = e.type_id AND et.code = 'DataFormElement'
        WHERE f.code = ?""", (element, form)).fetchall()
    if len(rows) != 1:
        raise Stop(f'{form}.{element}: expected one element, found {len(rows)}')
    return rows[0][0]


def children(conn, parent_id, type_code):
    return conn.execute("""
        SELECT c.id, c.code, c.enum_value FROM app_config_object c
        JOIN app_config_type t ON t.id = c.type_id AND t.code = ?
        WHERE c.parent_object_id = ?""", (type_code, parent_id)).fetchall()


def insert(conn, code, enum_value, parent_id, type_code):
    cur = conn.execute('INSERT INTO app_config_object (code, enum_value, parent_object_id, type_id) VALUES (?, ?, ?, ?)',
                       (code, enum_value, parent_id, type_id(conn, type_code)))
    return cur.lastrowid


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    db, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(db, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {db}')
    for needed in ('V0013', 'V0016'):
        if not conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (needed,)).fetchone():
            raise Stop(f'needs {needed}')
    roots = conn.execute("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                            WHERE t.code = 'AppConfig'""").fetchall()
    if len(roots) != 1:
        raise Stop(f'expected one AppConfig root, found {len(roots)}')
    root = roots[0][0]
    report = []
    conn.execute('BEGIN')
    try:
        for form, element, entity, getter, from_element, from_getter, expr in YEARS:
            eid = element_id(conn, form, element)
            types = children(conn, eid, 'DataFormElementType')
            if len(types) != 1 or types[0][2] != 'INPUT_NUMBER':
                raise Stop(f'{form}.{element} (element {eid}): type is {types}, expected INPUT_NUMBER')
            if children(conn, eid, 'ValidityRule'):
                raise Stop(f'{form}.{element} (element {eid}) already has a ValidityRule')
            if conn.execute("""SELECT 1 FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                               WHERE t.code = 'Expression' AND o.code = ?""", (expr,)).fetchone():
                raise Stop(f'expression {expr} exists already')

            conn.execute("UPDATE app_config_object SET enum_value = 'YEAR_PICKER' WHERE id = ?", (types[0][0],))

            x = insert(conn, expr, None, root, 'Expression')
            insert(conn, 'INJECTABLE_CLASS', 'INJECTABLE_CLASS', x, 'ExpressionType')
            insert(conn, 'BOOLEAN_VALUE', 'BOOLEAN_VALUE', x, 'InjectableBaseClass')
            insert(conn, body(entity, getter, from_element, from_getter), None, x, 'ExpressionBody')
            insert(conn, description(form, element, from_element), None, x, 'ExpressionDescription')

            rule = insert(conn, f'{element}_validity', None, eid, 'ValidityRule')
            ref = insert(conn, expr, None, rule, 'ValidityExpressionRef')
            report.append(f'{form}.{element} (element {eid}): type row {types[0][0]} INPUT_NUMBER -> YEAR_PICKER; '
                          f'rule {rule} -> ref {ref} -> expression {expr} ({x}..{x + 4})')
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
    print(f'{"DRY RUN (nothing written)" if dry else "applied"}: {db}: {len(report)} year elements')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv))
    except Stop as e:
        print(f'{VERSION}: {e}', file=sys.stderr)
        sys.exit(2)
