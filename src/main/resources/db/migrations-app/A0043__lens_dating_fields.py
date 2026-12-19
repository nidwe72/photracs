#!/usr/bin/env python3
"""V0043 Lens dating fields (lens model update, phase B1; 2026-12-18;
lenses.md L18.12, L18.19 B1; decisions MDT, IB, YL, UL; review 9 F8).

  python3 V0043__lens_dating_fields.py <db> [--dry-run]

The lens gets the same eight dating fields as the model (V0027) and the
version (V0030), replacing its always empty `from_year` / `to_year` (IB,
review 9 F8). The lens years themselves come with the lens rows in B3
(review 11 F6); until then the new fields stay empty (UL).

 1. Schema of `camera_lens`: the eight MDT columns are added as Hibernate
    exports them (PRAGMA-guarded: an existing column must have the intended
    NOT NULL and default): `from_earliest`, `from_latest`, `from_circa` (NOT
    NULL DEFAULT 0), `to_earliest`, `to_latest`, `to_ongoing` (NOT NULL
    DEFAULT 0), `dating_certainty` (NOT NULL DEFAULT 'UNKNOWN', CHECK over
    Certainty), `dating_reason` (varchar(255)); then `from_year` and
    `to_year` are dropped after the script checked that no lens has a value
    in them and no index, view or trigger names them.
 2. Lens form `lensForm`: the elements `fromYear`, `toYear` (YEAR_PICKER
    with the rules lensFromYearValid / lensToYearValid of V0017) are deleted
    with their subtrees, and so are the two expressions. In their place,
    after `applicationArea`, the dating block in the order of the model
    form (mock-up MA2C = A): `fromEarliest`, `fromLatest` (YEAR_PICKER),
    `fromCirca` (CHECKBOX), `toEarliest`, `toLatest` (YEAR_PICKER),
    `toOngoing` (CHECKBOX), `datingCertainty` (SELECT, mandatory: the
    column is NOT NULL) and `datingReason` (INPUT_STRING), with the MDT
    save rules as on the model and version forms (five new expressions
    lensFromEarliestValid ... lensToOngoingValid). `mountCertainty` and
    `shutterOptions` move behind them (Db.move, the whole subtree).
 3. The lens tables of the model form (`lensModelForm.lenses`, read-only)
    and of the version form (`lensVersionForm.lenses`): column From reads
    `fromEarliest`, column To reads `toLatest` (in place).

Rows are found by code and parent, never by id (ids differ between dev and
snapshot); the script checks the form and tables are exactly as V0033 /
V0035 / V0037 left them, else it stops, and afterwards that no stored
binding, column key or expression body of the lens names `fromYear` /
`toYear` / `getFromYear` / `getToYear`. A real run is refused when the
ledger already holds V0043; the ledger row is written in the same
transaction. The Db helper is a copy of V0019's (ledger checksum, L18.19).
Undo only by the `_pre_V0042` / `_pre_V0043` backups.
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0043'
NAME = 'lens_dating_fields'

TABLE = 'camera_lens'
CERTAINTIES = ('SURE', 'PROBABLE', 'GUESSED', 'UNKNOWN')
COLUMNS = [  # name, DDL, notnull, default as in PRAGMA table_info
    ('from_earliest', 'integer', 0, None),
    ('from_latest', 'integer', 0, None),
    ('from_circa', 'boolean not null default 0', 1, '0'),
    ('to_earliest', 'integer', 0, None),
    ('to_latest', 'integer', 0, None),
    ('to_ongoing', 'boolean not null default 0', 1, '0'),
    ('dating_certainty', "varchar(255) not null default 'UNKNOWN' check ((dating_certainty in ("
     + ','.join(f"'{c}'" for c in CERTAINTIES) + ')))', 1, "'UNKNOWN'"),
    ('dating_reason', 'varchar(255)', 0, None),
]
OLD_COLUMNS = ['from_year', 'to_year']
LENSES = 11296

FORM = 'lensForm'
FORM_BEFORE = ['model', 'company', 'version', 'mount', 'generation', 'focalKind', 'focalFrom', 'focalTo',
               'apertureFrom', 'apertureTo', 'applicationArea', 'fromYear', 'toYear', 'mountCertainty',
               'shutterOptions']
GONE = ['fromYear', 'toYear']
BEHIND = ['mountCertainty', 'shutterOptions']
DATING = ['fromEarliest', 'fromLatest', 'fromCirca', 'toEarliest', 'toLatest', 'toOngoing', 'datingCertainty',
          'datingReason']
FORM_AFTER = FORM_BEFORE[:FORM_BEFORE.index('fromYear')] + DATING + BEHIND
OLD_RULES = {'fromYear': 'lensFromYearValid', 'toYear': 'lensToYearValid'}

# (form, grid element) whose columns col_from / col_to read the lens's years
# (form, grid element, its row form: none for the read-only overview of the model form, IL)
TABLES = [('lensModelForm', 'lenses', []), ('lensVersionForm', 'lenses', [FORM])]
TABLE_KEYS = {'col_from': ('fromYear', 'fromEarliest'), 'col_to': ('toYear', 'toLatest')}

FIRST_YEAR = 1700
ENTITY = 'CameraLens'


class Stop(Exception):
    pass


# ── expressions (the year rule of V0017, extended by the MDT rules, as V0028 / V0031) ──

def year_body(getter, not_before=()):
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
    for element_code, other_getter in not_before:
        lines += [
            f'    Integer {element_code} = r.{other_getter}();',
            f'    if ({element_code} != null && y < {element_code}.intValue()) {{',
            f'        message = "Must not be before {element_code}.";',
            '        setResult(false);',
            '        return;',
            '    }',
        ]
    lines += ['    setResult(true);', '}', '', '@Override', 'public String getMessage() { return message; }']
    return '\n'.join(lines)


ONGOING_BODY = '\n'.join([
    'private String message;',
    '',
    '@Override',
    'public void execute() {',
    f'    {ENTITY} r = ({ENTITY}) getInjectionContext().getEditorEntity();',
    '    if (r == null || !Boolean.TRUE.equals(r.getToOngoing())) { setResult(true); return; }',
    '    message = "Only with empty toEarliest and toLatest.";',
    '    setResult(r.getToEarliest() == null && r.getToLatest() == null);',
    '}',
    '',
    '@Override',
    'public String getMessage() { return message; }',
])

TAG = '(validity rule, lens model update B1)'
RULES = [  # (expression, element, body, description)
    ('lensFromEarliestValid', 'fromEarliest', year_body('getFromEarliest'),
     f'{FORM}.fromEarliest: empty, or {FIRST_YEAR} .. next year {TAG}'),
    ('lensFromLatestValid', 'fromLatest', year_body('getFromLatest', [('fromEarliest', 'getFromEarliest')]),
     f'{FORM}.fromLatest: empty, or {FIRST_YEAR} .. next year, and not before fromEarliest {TAG}'),
    ('lensToEarliestValid', 'toEarliest', year_body('getToEarliest'),
     f'{FORM}.toEarliest: empty, or {FIRST_YEAR} .. next year {TAG}'),
    ('lensToLatestValid', 'toLatest',
     year_body('getToLatest', [('toEarliest', 'getToEarliest'), ('fromEarliest', 'getFromEarliest')]),
     f'{FORM}.toLatest: empty, or {FIRST_YEAR} .. next year, not before toEarliest and not before fromEarliest '
     f'{TAG}'),
    ('lensToOngoingValid', 'toOngoing', ONGOING_BODY,
     f'{FORM}.toOngoing: only with empty toEarliest and toLatest {TAG}'),
]
RULE_OF = {element: code for code, element, _, _ in RULES}

ELEMENTS = [  # (code, element type, mandatory)
    ('fromEarliest', 'YEAR_PICKER', False),
    ('fromLatest', 'YEAR_PICKER', False),
    ('fromCirca', 'CHECKBOX', False),
    ('toEarliest', 'YEAR_PICKER', False),
    ('toLatest', 'YEAR_PICKER', False),
    ('toOngoing', 'CHECKBOX', False),
    ('datingCertainty', 'SELECT', True),
    ('datingReason', 'INPUT_STRING', False),
]


# ── rows (copy of V0019's Db helper) ────────────────────────────────

class Db:
    def __init__(self, conn):
        self.conn = conn
        self.types = dict(conn.execute('SELECT code, id FROM app_config_type').fetchall())
        self.moved = []
        self.inserted = 0
        self.deleted = 0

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

    def delete(self, root):
        ids = self.subtree(root)
        for i in reversed(ids):
            self.conn.execute('DELETE FROM app_config_object WHERE id = ?', (i,))
        self.deleted += len(ids)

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


def element(db, form, code, type_value, mandatory=False, rule=None):
    e = db.insert(code, None, form, 'DataFormElement')
    db.insert(f'{code}_type', type_value, e, 'DataFormElementType')
    db.insert(code, None, e, 'DataBinding')
    if mandatory:
        db.insert('true', None, e, 'Mandatory')
    db.insert('true', None, e, 'Editable')
    if rule:
        v = db.insert(f'{code}_validity', None, e, 'ValidityRule')
        db.insert(rule, None, v, 'ValidityExpressionRef')
    return e


def expression(db, root, code, body, description):
    x = db.insert(code, None, root, 'Expression')
    db.insert('INJECTABLE_CLASS', 'INJECTABLE_CLASS', x, 'ExpressionType')
    db.insert('BOOLEAN_VALUE', 'BOOLEAN_VALUE', x, 'InjectableBaseClass')
    db.insert(body, None, x, 'ExpressionBody')
    db.insert(description, None, x, 'ExpressionDescription')


def by_code(db, parent, type_code, expected, what):
    rows = db.children(parent, type_code)
    codes = [r[1] for r in rows]
    if codes != expected:
        raise Stop(f'{what}: expected {expected}, found {codes}')
    return {r[1]: r[0] for r in rows}


def one(conn, sql, args=()):
    return conn.execute(sql, args).fetchone()[0]


def expect(what, got, want):
    if got != want:
        raise Stop(f'{what}: expected {want}, found {got}')


# ── schema ──

def schema(conn, report):
    expect('lenses', one(conn, f'SELECT COUNT(*) FROM {TABLE}'), LENSES)
    have = {r[1]: r for r in conn.execute(f'PRAGMA table_info({TABLE})')}
    for c in OLD_COLUMNS:
        if c not in have:
            raise Stop(f'{TABLE}.{c} is not there')
        expect(f'lenses with a value in {c}', one(conn, f'SELECT COUNT(*) FROM {TABLE} WHERE {c} IS NOT NULL'), 0)
        expect(f'index, view or trigger naming {c}', one(conn, """SELECT COUNT(*) FROM sqlite_master
               WHERE type IN ('index', 'view', 'trigger') AND sql LIKE ?""", (f'%{c}%',)), 0)
    for name, ddl, notnull, default in COLUMNS:
        if name in have:
            col = have[name]
            if col[3] != notnull or col[4] != default:
                raise Stop(f'{TABLE}.{name} exists but is not as intended: {tuple(col)}')
            report.append(f'{TABLE}.{name}: already there')
            continue
        conn.execute(f'ALTER TABLE {TABLE} ADD COLUMN {name} {ddl}')
    expect('lenses with dating values', one(conn, f"""SELECT COUNT(*) FROM {TABLE} WHERE from_earliest IS NOT NULL
           OR from_latest IS NOT NULL OR to_earliest IS NOT NULL OR to_latest IS NOT NULL OR from_circa <> 0
           OR to_ongoing <> 0 OR dating_certainty <> 'UNKNOWN' OR dating_reason IS NOT NULL"""), 0)
    for c in OLD_COLUMNS:
        conn.execute(f'ALTER TABLE {TABLE} DROP COLUMN {c}')
    cols = [r[1] for r in conn.execute(f'PRAGMA table_info({TABLE})')]
    for c in OLD_COLUMNS:
        expect(f'{TABLE}.{c} after the drop', c in cols, False)
    for name, _, notnull, default in COLUMNS:
        expect(f'{TABLE}.{name} after', name in cols, True)
    report.append(f'{TABLE}: 8 dating columns added, from_year / to_year dropped ({len(cols)} columns)')


# ── config ──

def config(db, report):
    conn = db.conn
    root = db.one("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                     WHERE t.code = 'AppConfig' AND o.parent_object_id IS NULL""", (), 'AppConfig root')
    form = db.one("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                     WHERE t.code = 'DataForm' AND o.code = ? AND o.parent_object_id = ?""", (FORM, root), FORM)
    elements = by_code(db, form, 'DataFormElement', FORM_BEFORE, f'{FORM} elements')
    for code, rule in OLD_RULES.items():
        e = elements[code]
        expect(f'{FORM}.{code} type', [r[2] for r in db.children(e, 'DataFormElementType')], ['YEAR_PICKER'])
        v = db.children(e, 'ValidityRule')
        expect(f'{FORM}.{code} rule', [r[1] for c in v for r in db.children(c[0], 'ValidityExpressionRef')],
               [rule])
        uses = one(conn, """SELECT COUNT(*) FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                            WHERE t.code = 'ValidityExpressionRef' AND o.code = ?""", (rule,))
        expect(f'uses of {rule}', uses, 1)
    for code, _, _, _ in RULES:
        expect(f'expression {code} before', one(conn, """SELECT COUNT(*) FROM app_config_object o
               JOIN app_config_type t ON t.id = o.type_id WHERE t.code = 'Expression' AND o.code = ?""",
                                                (code,)), 0)
    grids = []
    for f_code, g_code, row_form in TABLES:
        f = db.one("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                      WHERE t.code = 'DataForm' AND o.code = ? AND o.parent_object_id = ?""", (f_code, root), f_code)
        g = db.one("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                      WHERE t.code = 'DataFormElement' AND o.code = ? AND o.parent_object_id = ?""", (g_code, f),
                   f'{f_code}.{g_code}')
        expect(f'{f_code}.{g_code} row form', [r[1] for r in db.children(g, 'GridDataFormRef')], row_form)
        cols = {r[1]: r[0] for r in db.children(g, 'GridTableColumn')}
        for c_code, (old, new) in TABLE_KEYS.items():
            if c_code not in cols:
                raise Stop(f'{f_code}.{g_code}: no column {c_code}')
            keys = db.children(cols[c_code], 'GridTableColumnKey')
            expect(f'{f_code}.{g_code}.{c_code} key', [r[1] for r in keys], [old])
            grids.append((keys[0][0], new))

    # form: delete the two year elements and their expressions
    for code, rule in OLD_RULES.items():
        db.delete(elements[code])
        x = db.one("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                      WHERE t.code = 'Expression' AND o.code = ? AND o.parent_object_id = ?""", (rule, root), rule)
        db.delete(x)
    for code, _, body, description in RULES:
        expression(db, root, code, body, description)
    for code, type_value, mandatory in ELEMENTS:
        element(db, form, code, type_value, mandatory, RULE_OF.get(code))
    for code in BEHIND:
        db.move(elements[code])
    by_code(db, form, 'DataFormElement', FORM_AFTER, f'{FORM} elements after')

    # tables: keys in place
    for key_id, new in grids:
        conn.execute('UPDATE app_config_object SET code = ? WHERE id = ?', (new, key_id))

    # nothing of the lens names the old years any more
    expect('bindings of lens forms naming fromYear / toYear', one(conn, """
        SELECT COUNT(*) FROM app_config_object b JOIN app_config_type bt ON bt.id = b.type_id
        JOIN app_config_object e ON e.id = b.parent_object_id
        JOIN app_config_object f ON f.id = e.parent_object_id
        JOIN app_config_object et ON et.parent_object_id = f.id
        JOIN app_config_type ett ON ett.id = et.type_id AND ett.code = 'DataFormEntityType'
        WHERE bt.code = 'DataBinding' AND et.enum_value = 'CAMERA_LENS' AND b.code IN ('fromYear', 'toYear')"""), 0)
    expect('lens table keys after', [one(conn, 'SELECT code FROM app_config_object WHERE id = ?', (k,))
                                     for k, _ in grids], [n for _, n in grids])
    expect('expression bodies on CameraLens calling getFromYear / getToYear', one(conn, """
        SELECT COUNT(*) FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
        WHERE t.code = 'ExpressionBody' AND o.code LIKE '%(CameraLens)%'
          AND (o.code LIKE '%getFromYear%' OR o.code LIKE '%getToYear%')"""), 0)
    report.append(f'{FORM}: fromYear / toYear and their two rules replaced by the 8 dating fields with 5 rules; '
                  f'{", ".join(BEHIND)} moved behind them')
    report.append(f'lens tables: col_from reads fromEarliest, col_to reads toLatest ({len(TABLES)} tables)')


def migrate(conn, report):
    db = Db(conn)
    schema(conn, report)
    config(db, report)
    expect('foreign key check', [tuple(r) for r in conn.execute('PRAGMA foreign_key_check')], [])
    expect('integrity check', [r[0] for r in conn.execute('PRAGMA integrity_check')], ['ok'])
    report.append(f'config rows: {db.inserted} inserted, {db.deleted} deleted, {len(db.moved)} moved '
                  f'(ids up to {one(conn, "SELECT MAX(id) FROM app_config_object")})')


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0042'").fetchone():
        raise Stop('needs V0042')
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
