#!/usr/bin/env python3
"""V0025 Mount and lens screens for A1 (lens model update, phase A1b;
2026-12-17; lenses.md L18.19, decision ND2, review gaps 3 and 10).

  python3 V0025__mount_and_lens_screens.py <db> [--dry-run]

What V0024 changed becomes visible and editable:

- mount form `cameraLensMount` (today only name and producer): new SELECT
  `kind` (over CameraLensMountKind, empty allowed: IK), INPUT_NUMBER
  `flangeMm`, YEAR_PICKER `fromYear` / `toYear` with the year rules of
  V0017 (1700 .. next year; "to" not before "from"); appended after
  producer, so no row moves.
- mount list `cameraLensMounts`: columns Kind, Flange (mm), From year,
  To year after Name and Creator.
- lens form `lensForm`: a `Mandatory` row on `mount` (else a lens made
  in the UI without a mount slips past uk_camera_lens_model_mount_area,
  NULLs are distinct in SQLite: gap 10) and a new mandatory SELECT
  `applicationArea` (over ApplicationArea, ND2) right after `mount`, so
  fromYear, toYear and mountCertainty move behind it (Db.move, the whole
  subtree with its rules).
- lenses list `lenses`: column `col_applicationArea` "Application area"
  right after Mount; the columns behind it move.

Labels stay element codes (form layout is CW51B). Rows are found by
code and parent, never by id (ids differ between dev and snapshot); the
script checks the forms and lists are exactly as V0019 / V0024 left them,
else it stops. A real run is refused when the ledger already holds
V0025; the ledger row is written in the same transaction. The Db helper
is a copy of V0019's (ledger checksum, L18.19).
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0025'
NAME = 'mount_and_lens_screens'

MOUNT_FORM, MOUNT_FORM_BEFORE = 'cameraLensMount', ['name', 'producer']
MOUNTS_VIEW, MOUNTS_BEFORE = 'cameraLensMounts', ['col_name', 'col_producer']
LENS_FORM, LENS_FORM_BEFORE = 'lensForm', ['model', 'mount', 'fromYear', 'toYear', 'mountCertainty']
LENSES_VIEW, LENSES_BEFORE = 'lenses', ['col_producer', 'col_lens', 'col_mount', 'col_focalFrom', 'col_focalTo',
                                        'col_apertureFrom', 'col_apertureTo', 'col_kind', 'col_year', 'col_note']
FIRST_YEAR = 1700


class Stop(Exception):
    pass


# ── expressions (the year rule of V0017) ────────────────────────────

def year_body(getter, from_element=None, from_getter=None):
    lines = [
        'private String message;',
        '',
        '@Override',
        'public void execute() {',
        '    CameraLensMount r = (CameraLensMount) getInjectionContext().getEditorEntity();',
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


# (expression, element, body, description)
RULES = [
    ('mountFromYearValid', 'fromYear', year_body('getFromYear'),
     f'{MOUNT_FORM}.fromYear: empty, or {FIRST_YEAR} .. next year'),
    ('mountToYearValid', 'toYear', year_body('getToYear', 'fromYear', 'getFromYear'),
     f'{MOUNT_FORM}.toYear: empty, or {FIRST_YEAR} .. next year, and not before fromYear'),
]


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


def element(db, form, code, type_value, binding, mandatory=False, rule=None):
    e = db.insert(code, None, form, 'DataFormElement')
    db.insert(f'{code}_type', type_value, e, 'DataFormElementType')
    db.insert(binding, None, e, 'DataBinding')
    if mandatory:
        db.insert('true', None, e, 'Mandatory')
    db.insert('true', None, e, 'Editable')
    if rule:
        v = db.insert(f'{code}_validity', None, e, 'ValidityRule')
        db.insert(rule, None, v, 'ValidityExpressionRef')
    return e


def column(db, view, code, key, header):
    c = db.insert(code, None, view, 'TableColumn')
    db.insert(key, None, c, 'TableColumnKey')
    db.insert(header, None, c, 'TableColumnHeader')
    return c


def expression(db, root, code, body, description):
    if db.conn.execute("""SELECT 1 FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                          WHERE t.code = 'Expression' AND o.code = ?""", (code,)).fetchone():
        raise Stop(f'expression {code} exists already')
    x = db.insert(code, None, root, 'Expression')
    db.insert('INJECTABLE_CLASS', 'INJECTABLE_CLASS', x, 'ExpressionType')
    db.insert('BOOLEAN_VALUE', 'BOOLEAN_VALUE', x, 'InjectableBaseClass')
    db.insert(body, None, x, 'ExpressionBody')
    db.insert(description + ' (validity rule, lens model update A1b)', None, x, 'ExpressionDescription')


def by_code(db, parent, type_code, expected, what):
    rows = db.children(parent, type_code)
    codes = [r[1] for r in rows]
    if codes != expected:
        raise Stop(f'{what}: expected {expected}, found {codes}')
    return {r[1]: r[0] for r in rows}


def child_value(db, parent, type_code):
    rows = db.children(parent, type_code)
    return rows[0][2] or rows[0][1] if len(rows) == 1 else None


def migrate(db, report):
    conn = db.conn
    root = db.one("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                     WHERE t.code = 'AppConfig'""", (), 'AppConfig root')

    def form(code):
        return db.one("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                         WHERE t.code = 'DataForm' AND o.code = ?""", (code,), code)

    def view(code, before):
        v = db.one("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                      WHERE t.code = 'ViewNode' AND o.code = ?""", (code,), f'view {code}')
        return v, by_code(db, v, 'TableColumn', before, f'view {code} columns')

    mount_form = form(MOUNT_FORM)
    by_code(db, mount_form, 'DataFormElement', MOUNT_FORM_BEFORE, MOUNT_FORM)
    mounts_view, _ = view(MOUNTS_VIEW, MOUNTS_BEFORE)
    lens_form = form(LENS_FORM)
    lel = by_code(db, lens_form, 'DataFormElement', LENS_FORM_BEFORE, LENS_FORM)
    if child_value(db, lel['mount'], 'DataBinding') != 'mount':
        raise Stop(f'{LENS_FORM}.mount: binding is not mount')
    if db.children(lel['mount'], 'Mandatory'):
        raise Stop(f'{LENS_FORM}.mount: is mandatory already')
    for code in ('fromYear', 'toYear'):
        if len(db.children(lel[code], 'ValidityRule')) != 1:
            raise Stop(f'{LENS_FORM}.{code}: expected its validity rule (V0017)')
    if child_value(db, lel['mountCertainty'], 'DataFormElementType') != 'SELECT':
        raise Stop(f'{LENS_FORM}.mountCertainty: type is not SELECT (V0015)')
    lenses_view, lcol = view(LENSES_VIEW, LENSES_BEFORE)

    # Expressions first (under the root; their order does not matter)
    for code, _, body, description in RULES:
        expression(db, root, code, body, description)
    rule = {element_code: code for code, element_code, _, _ in RULES}

    # The mount form: appended after producer
    element(db, mount_form, 'kind', 'SELECT', 'kind')
    element(db, mount_form, 'flangeMm', 'INPUT_NUMBER', 'flangeMm')
    element(db, mount_form, 'fromYear', 'YEAR_PICKER', 'fromYear', rule=rule['fromYear'])
    element(db, mount_form, 'toYear', 'YEAR_PICKER', 'toYear', rule=rule['toYear'])

    # The mount list
    column(db, mounts_view, 'col_kind', 'kind', 'Kind')
    column(db, mounts_view, 'col_flangeMm', 'flangeMm', 'Flange (mm)')
    column(db, mounts_view, 'col_fromYear', 'fromYear', 'From year')
    column(db, mounts_view, 'col_toYear', 'toYear', 'To year')

    # The lens form: mount mandatory, the area right after it (ND2)
    db.insert('true', None, lel['mount'], 'Mandatory')
    element(db, lens_form, 'applicationArea', 'SELECT', 'applicationArea', mandatory=True)
    for code in ('fromYear', 'toYear', 'mountCertainty'):
        db.move(lel[code])

    # The lenses list: the area right after Mount
    column(db, lenses_view, 'col_applicationArea', 'applicationArea', 'Application area')
    for code in LENSES_BEFORE[LENSES_BEFORE.index('col_mount') + 1:]:
        db.move(lcol[code])

    # The result, read back
    by_code(db, mount_form, 'DataFormElement', MOUNT_FORM_BEFORE + ['kind', 'flangeMm', 'fromYear', 'toYear'],
            f'{MOUNT_FORM} after')
    by_code(db, mounts_view, 'TableColumn', MOUNTS_BEFORE + ['col_kind', 'col_flangeMm', 'col_fromYear',
                                                             'col_toYear'], f'{MOUNTS_VIEW} after')
    by_code(db, lens_form, 'DataFormElement',
            ['model', 'mount', 'applicationArea', 'fromYear', 'toYear', 'mountCertainty'], f'{LENS_FORM} after')
    after = LENSES_BEFORE[:3] + ['col_applicationArea'] + LENSES_BEFORE[3:]
    by_code(db, lenses_view, 'TableColumn', after, f'{LENSES_VIEW} after')

    report += [
        f'moved {len(db.moved)} rows: ' + ', '.join(f'{o}->{n}' for o, n in db.moved),
        f'inserted {db.inserted} rows, ids up to '
        + str(conn.execute('SELECT MAX(id) FROM app_config_object').fetchone()[0]),
        f'{MOUNT_FORM}: ' + ', '.join(c[1] for c in db.children(mount_form, 'DataFormElement')),
        f'{MOUNTS_VIEW}: ' + ', '.join(c[1] for c in db.children(mounts_view, 'TableColumn')),
        f'{LENS_FORM}: ' + ', '.join(c[1] for c in db.children(lens_form, 'DataFormElement')),
        f'{LENSES_VIEW}: ' + ', '.join(c[1] for c in db.children(lenses_view, 'TableColumn')),
    ]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0024'").fetchone():
        raise Stop('needs V0024')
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
