#!/usr/bin/env python3
"""V0020 Camera Role form and the role years (topic CW51A, phase W9, app
use AU5; 2026-12-15; lenses.md L17.9; mock-up camera-role-mockup.html,
validity.md, dataForms.md "Year picker").

  python3 V0020__camera_role_form.py <db> [--dry-run]

- New form `cameraRoleForm` (label "Camera Role", entity CAMERA_PRODUCER),
  the same shape as the lens role form `lensProducerForm`: company
  (ENTITY_SELECT over allCompanies, mandatory; locked by the table's
  ParentReference company), fromYear, toYear.
- `companyForm.cameraRoles` opens it: its GridDataFormRef changes from
  `cameraProducer` to `cameraRoleForm` (the ParentReference `company`
  stays).
- The `cameraProducer` form gets the role's own years `roleFromYear` and
  `roleToYear` (bindings fromYear/toYear) after the company's locked
  years and BEFORE the mount table: the table `lensMountMappings` is
  MOVED to new ids as a whole subtree, never deleted and created again
  (order = row id, review 6 R6-4), so it keeps its rows and settings.
- These 4 year elements are YEAR_PICKER with a ValidityRule exactly like
  V0017 (W7): empty, or 1700 .. next year (computed when the rule runs),
  "Year must be between 1700 and <next year>."; a "to" year also not
  before its "from" year, "Must not be before <from label>." (the label
  the form shows, which is the element code).
- `lensMountMappingForm` gets the element `comment` (INPUT_STRING,
  binding comment), so the column Comment of the mount table can be
  filled (W0 finding F2).

The script checks the parts are exactly as V0013-V0019 left them (element
codes in order, the grid's row form), else it stops. A real run is
refused when the ledger already holds V0020; the ledger row is written in
the same transaction.
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0020'
NAME = 'camera_role_form'

FIRST_YEAR = 1700
ROLE_FORM = 'cameraRoleForm'

# (form, element, binding, getter, from element, from getter, expression code)
YEARS = [
    (ROLE_FORM, 'fromYear', 'fromYear', 'getFromYear', None, None, 'cameraRoleFromYearValid'),
    (ROLE_FORM, 'toYear', 'toYear', 'getToYear', 'fromYear', 'getFromYear', 'cameraRoleToYearValid'),
    ('cameraProducer', 'roleFromYear', 'fromYear', 'getFromYear', None, None, 'cameraProducerRoleFromYearValid'),
    ('cameraProducer', 'roleToYear', 'toYear', 'getToYear', 'roleFromYear', 'getFromYear',
     'cameraProducerRoleToYearValid'),
]
ENTITY = 'CameraProducer'


class Stop(Exception):
    pass


def body(getter, from_element, from_getter):
    """The expression, as V0017 writes it: an INJECTABLE_CLASS with execute() and getMessage()."""
    lines = [
        'private String message;',
        '',
        '@Override',
        'public void execute() {',
        f'    {ENTITY} r = ({ENTITY}) getInjectionContext().getEditorEntity();',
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
    lines += ['}', '', '@Override', 'public String getMessage() { return message; }']
    return '\n'.join(lines)


def description(form, element, from_element):
    text = f'{form}.{element}: empty, or {FIRST_YEAR} .. next year'
    if from_element:
        text += f', and not before {from_element}'
    return text + ' (validity rule, CW51A W9)'


class Db:
    def __init__(self, conn):
        self.conn = conn
        self.types = dict(conn.execute('SELECT code, id FROM app_config_type').fetchall())
        self.moved = []
        self.inserted = []

    def insert(self, code, enum_value, parent, type_code):
        if type_code not in self.types:
            raise Stop(f'no type {type_code}')
        cur = self.conn.execute(
            'INSERT INTO app_config_object (code, enum_value, parent_object_id, type_id) VALUES (?, ?, ?, ?)',
            (code, enum_value, parent, self.types[type_code]))
        self.inserted.append(cur.lastrowid)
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
        """Gives a whole subtree new ids above all others, in its own order (R6-4, as V0019)."""
        first = None
        for old in self.subtree(root):
            new = self.conn.execute('SELECT MAX(id) + 1 FROM app_config_object').fetchone()[0]
            self.conn.execute('UPDATE app_config_object SET id = ? WHERE id = ?', (new, old))
            self.conn.execute('UPDATE app_config_object SET parent_object_id = ? WHERE parent_object_id = ?',
                              (new, old))
            first = first or new
            self.moved.append((old, new))
        return first

    def form(self, code):
        return self.one("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                           WHERE t.code = 'DataForm' AND o.code = ?""", (code,), f'form {code}')

    def elements(self, form, expected, what):
        rows = self.children(form, 'DataFormElement')
        codes = [r[1] for r in rows]
        if codes != expected:
            raise Stop(f'{what}: expected elements {expected}, found {codes}')
        return {r[1]: r[0] for r in rows}

    def value(self, parent, type_code):
        rows = self.children(parent, type_code)
        return (rows[0][2] or rows[0][1]) if len(rows) == 1 else None


def year_element(db, form, code, binding, rule):
    e = db.insert(code, None, form, 'DataFormElement')
    db.insert(f'{code}_type', 'YEAR_PICKER', e, 'DataFormElementType')
    db.insert(binding, None, e, 'DataBinding')
    db.insert('true', None, e, 'Editable')
    v = db.insert(f'{code}_validity', None, e, 'ValidityRule')
    db.insert(rule, None, v, 'ValidityExpressionRef')
    return e


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0019'").fetchone():
        raise Stop('needs V0019')
    conn.execute('BEGIN')
    try:
        db = Db(conn)
        root = db.one("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                         WHERE t.code = 'AppConfig'""", (), 'AppConfig root')
        if conn.execute("""SELECT 1 FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                           WHERE t.code = 'DataForm' AND o.code = ?""", (ROLE_FORM,)).fetchone():
            raise Stop(f'form {ROLE_FORM} exists already')
        for _, _, _, _, _, _, expr in YEARS:
            if conn.execute("""SELECT 1 FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                               WHERE t.code = 'Expression' AND o.code = ?""", (expr,)).fetchone():
                raise Stop(f'expression {expr} exists already')

        company_form = db.form('companyForm')
        roles = db.elements(company_form, ['name', 'fullName', 'foundedYear', 'closedYear', 'names', 'cameraRoles',
                                           'lensRoles'], 'companyForm')['cameraRoles']
        refs = db.children(roles, 'GridDataFormRef')
        if len(refs) != 1 or refs[0][1] != 'cameraProducer':
            raise Stop(f'companyForm.cameraRoles: row form is {refs}, expected cameraProducer')
        if db.value(roles, 'ParentReference') != 'company':
            raise Stop('companyForm.cameraRoles: ParentReference is not company')

        producer = db.form('cameraProducer')
        pel = db.elements(producer, ['company', 'foundedYear', 'closedYear', 'lensMountMappings'], 'cameraProducer')
        if db.value(pel['lensMountMappings'], 'DataFormElementType') != 'GRID':
            raise Stop('cameraProducer.lensMountMappings is not a GRID')
        mapping = db.form('lensMountMappingForm')
        db.elements(mapping, ['cameraProducer', 'cameraLensMount'], 'lensMountMappingForm')

        lens_role = db.form('lensProducerForm')
        company_el = db.elements(lens_role, ['company', 'fromYear', 'toYear'], 'lensProducerForm')['company']
        provider = db.value(company_el, 'EntityProviderRef')
        renderer = db.value(company_el, 'EntityRendererRef')
        if (provider, renderer) != ('allCompanies', 'companyName'):
            raise Stop(f'lensProducerForm.company: provider/renderer {provider}/{renderer}')

        # Expressions under the root (their order does not matter)
        for form, element, _, getter, from_element, from_getter, expr in YEARS:
            x = db.insert(expr, None, root, 'Expression')
            db.insert('INJECTABLE_CLASS', 'INJECTABLE_CLASS', x, 'ExpressionType')
            db.insert('BOOLEAN_VALUE', 'BOOLEAN_VALUE', x, 'InjectableBaseClass')
            db.insert(body(getter, from_element, from_getter), None, x, 'ExpressionBody')
            db.insert(description(form, element, from_element), None, x, 'ExpressionDescription')
        rule = {(f, e): expr for f, e, _, _, _, _, expr in YEARS}

        # The Camera Role form (the shape of lensProducerForm)
        role_form = db.insert(ROLE_FORM, None, root, 'DataForm')
        db.insert(f'{ROLE_FORM}_entity', 'CAMERA_PRODUCER', role_form, 'DataFormEntityType')
        c = db.insert('company', None, role_form, 'DataFormElement')
        db.insert('company_type', 'ENTITY_SELECT', c, 'DataFormElementType')
        db.insert('company', None, c, 'DataBinding')
        db.insert(provider, None, c, 'EntityProviderRef')
        db.insert(renderer, None, c, 'EntityRendererRef')
        db.insert('true', None, c, 'Mandatory')
        db.insert('true', None, c, 'Editable')
        for form, element, binding, *_ in YEARS[:2]:
            year_element(db, role_form, element, binding, rule[(form, element)])
        db.insert('Camera Role', None, role_form, 'DataFormLabel')

        # The company's camera roles table opens it
        conn.execute('UPDATE app_config_object SET code = ? WHERE id = ?', (ROLE_FORM, refs[0][0]))

        # The role years on the camera producer form, before the mount table
        for form, element, binding, *_ in YEARS[2:]:
            year_element(db, producer, element, binding, rule[(form, element)])
        db.move(pel['lensMountMappings'])

        # The comment of a mount assignment (W0 finding F2)
        e = db.insert('comment', None, mapping, 'DataFormElement')
        db.insert('comment_type', 'INPUT_STRING', e, 'DataFormElementType')
        db.insert('comment', None, e, 'DataBinding')
        db.insert('true', None, e, 'Editable')

        report = [
            f'inserted {len(db.inserted)} rows: ' + ', '.join(str(i) for i in db.inserted),
            f'moved {len(db.moved)} rows (cameraProducer.lensMountMappings): '
            + ', '.join(f'{o}->{n}' for o, n in db.moved),
            f'companyForm.cameraRoles: GridDataFormRef {refs[0][0]} cameraProducer -> {ROLE_FORM}',
            f'{ROLE_FORM} ({role_form}): ' + ', '.join(r[1] for r in db.children(role_form, 'DataFormElement')),
            'cameraProducer: ' + ', '.join(r[1] for r in db.children(producer, 'DataFormElement')),
            'lensMountMappingForm: ' + ', '.join(r[1] for r in db.children(mapping, 'DataFormElement')),
        ]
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
