#!/usr/bin/env python3
"""V0028 Model dating on the form, list and rules (lens model update,
phase A2c; 2026-12-17; lenses.md L18.12, L18.19; decisions MDT, DC, DF,
IB; mock-up MA2C = A; review gap 7).

  python3 V0028__model_dating_on_the_form.py <db> [--dry-run]

The model form edits the dating ranges of V0027 instead of `year`,
`yearTo` and `doubtful` (their columns stay until A2d, V0029):

- lens model form `lensModelForm`: the elements `year`, `yearTo` (YEAR_PICKER
  with the rules lensModelYearValid / lensModelYearToValid of V0017) and
  `doubtful` (CHECKBOX) are deleted with their subtrees, and so are the two
  expressions. In their place, right after `kind`, the dating block in the
  order of mock-up MA2C = A: `fromEarliest`, `fromLatest` (YEAR_PICKER),
  `fromCirca` (CHECKBOX), `toEarliest`, `toLatest` (YEAR_PICKER), `toOngoing`
  (CHECKBOX), `datingCertainty` (SELECT over Certainty, mandatory: the
  column is NOT NULL) and `datingReason` (INPUT_STRING). `elements`,
  `groups`, `design`, `note`, `milestone` and `lenses` move behind them
  (Db.move, the whole subtree with its rules).
- the save rules of MDT, one validity rule per element (the year rule of
  V0017: empty, or 1700 .. next year, plus):
    fromEarliest  -
    fromLatest    not before fromEarliest
    toEarliest    -
    toLatest      not before toEarliest, not before fromEarliest
    toOngoing     only with empty toEarliest and toLatest
  (no rule fromLatest <= toLatest: L18.19 A2b, review 11 F9).
- list `lensModels`: column Year (`year`) becomes From (`fromEarliest`),
  Doubtful (`doubtful`) becomes Dating certainty (`datingCertainty`), in
  place (same rows, no moves).
- list `lenses`: column Year (`model.year`) becomes From
  (`model.fromEarliest`), in place.
- the model caption `lensModelCaption` (gap 7): template and second sort
  field use `fromEarliest` instead of `year`.

Labels stay element codes (form layout is CW51B). Rows are found by code
and parent, never by id (ids differ between dev and snapshot); the script
checks the form, lists, caption and expressions are exactly as V0019 /
V0025 left them, else it stops, and afterwards that no stored binding,
column key, template, sort field or expression body names the model's
`year`, `yearTo` or `doubtful`. A real run is refused when the ledger
already holds V0028; the ledger row is written in the same transaction.
The Db helper is a copy of V0019's (ledger checksum, L18.19).
"""
import hashlib
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0028'
NAME = 'model_dating_on_the_form'

FORM = 'lensModelForm'
FORM_BEFORE = ['producer', 'company', 'name', 'focalKind', 'focalFrom', 'focalTo', 'apertureFrom', 'apertureTo',
               'kind', 'year', 'yearTo', 'elements', 'groups', 'design', 'note', 'milestone', 'doubtful', 'lenses']
GONE = ['year', 'yearTo', 'doubtful']
BEHIND = ['elements', 'groups', 'design', 'note', 'milestone', 'lenses']
DATING = ['fromEarliest', 'fromLatest', 'fromCirca', 'toEarliest', 'toLatest', 'toOngoing', 'datingCertainty',
          'datingReason']
FORM_AFTER = FORM_BEFORE[:FORM_BEFORE.index('year')] + DATING + BEHIND
OLD_RULES = {'year': 'lensModelYearValid', 'yearTo': 'lensModelYearToValid'}

MODELS_VIEW = 'lensModels'
MODELS_BEFORE = ['col_producer', 'col_name', 'col_focalFrom', 'col_focalTo', 'col_apertureFrom', 'col_apertureTo',
                 'col_kind', 'col_year', 'col_doubtful', 'col_note']
LENSES_VIEW = 'lenses'
LENSES_BEFORE = ['col_producer', 'col_lens', 'col_mount', 'col_applicationArea', 'col_focalFrom', 'col_focalTo',
                 'col_apertureFrom', 'col_apertureTo', 'col_kind', 'col_year', 'col_note']
# (view, column code, old key, old header) -> (new code, new key, new header)
COLUMNS = [
    (MODELS_VIEW, 'col_year', 'year', 'Year', 'col_fromEarliest', 'fromEarliest', 'From'),
    (MODELS_VIEW, 'col_doubtful', 'doubtful', 'Doubtful', 'col_datingCertainty', 'datingCertainty',
     'Dating certainty'),
    (LENSES_VIEW, 'col_year', 'model.year', 'Year', 'col_fromEarliest', 'model.fromEarliest', 'From'),
]

CAPTION = 'lensModelCaption'
CAPTION_TEMPLATE_BEFORE = '{{name}}{{#year}} ({{year}}){{/year}}'
CAPTION_TEMPLATE_AFTER = '{{name}}{{#fromEarliest}} ({{fromEarliest}}){{/fromEarliest}}'

FIRST_YEAR = 1700


class Stop(Exception):
    pass


# ── expressions (the year rule of V0017, extended by the MDT rules) ──

def year_body(getter, not_before=()):
    """not_before: (element, getter) pairs this year must not be before, checked in order."""
    lines = [
        'private String message;',
        '',
        '@Override',
        'public void execute() {',
        '    CameraLensModel r = (CameraLensModel) getInjectionContext().getEditorEntity();',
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
        var = element_code
        lines += [
            f'    Integer {var} = r.{other_getter}();',
            f'    if ({var} != null && y < {var}.intValue()) {{',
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
    '    CameraLensModel r = (CameraLensModel) getInjectionContext().getEditorEntity();',
    '    if (r == null || !Boolean.TRUE.equals(r.getToOngoing())) { setResult(true); return; }',
    '    message = "Only with empty toEarliest and toLatest.";',
    '    setResult(r.getToEarliest() == null && r.getToLatest() == null);',
    '}',
    '',
    '@Override',
    'public String getMessage() { return message; }',
])

# (expression, element, body, description)
RULES = [
    ('lensModelFromEarliestValid', 'fromEarliest', year_body('getFromEarliest'),
     f'{FORM}.fromEarliest: empty, or {FIRST_YEAR} .. next year'),
    ('lensModelFromLatestValid', 'fromLatest', year_body('getFromLatest', [('fromEarliest', 'getFromEarliest')]),
     f'{FORM}.fromLatest: empty, or {FIRST_YEAR} .. next year, and not before fromEarliest'),
    ('lensModelToEarliestValid', 'toEarliest', year_body('getToEarliest'),
     f'{FORM}.toEarliest: empty, or {FIRST_YEAR} .. next year'),
    ('lensModelToLatestValid', 'toLatest',
     year_body('getToLatest', [('toEarliest', 'getToEarliest'), ('fromEarliest', 'getFromEarliest')]),
     f'{FORM}.toLatest: empty, or {FIRST_YEAR} .. next year, not before toEarliest and not before fromEarliest'),
    ('lensModelToOngoingValid', 'toOngoing', ONGOING_BODY,
     f'{FORM}.toOngoing: only with empty toEarliest and toLatest'),
]

# (code, element type, mandatory)
ELEMENTS = [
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

    def delete(self, root):
        """Deletes a whole subtree, children first."""
        for i in reversed(self.subtree(root)):
            self.conn.execute('DELETE FROM app_config_object WHERE id = ?', (i,))
            self.deleted += 1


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


def expression(db, root, code, body, description):
    if db.conn.execute("""SELECT 1 FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                          WHERE t.code = 'Expression' AND o.code = ?""", (code,)).fetchone():
        raise Stop(f'expression {code} exists already')
    x = db.insert(code, None, root, 'Expression')
    db.insert('INJECTABLE_CLASS', 'INJECTABLE_CLASS', x, 'ExpressionType')
    db.insert('BOOLEAN_VALUE', 'BOOLEAN_VALUE', x, 'InjectableBaseClass')
    db.insert(body, None, x, 'ExpressionBody')
    db.insert(description + ' (validity rule, lens model update A2c)', None, x, 'ExpressionDescription')


def by_code(db, parent, type_code, expected, what):
    rows = db.children(parent, type_code)
    codes = [r[1] for r in rows]
    if codes != expected:
        raise Stop(f'{what}: expected {expected}, found {codes}')
    return {r[1]: r[0] for r in rows}


def child(db, parent, type_code, what):
    rows = db.children(parent, type_code)
    if len(rows) != 1:
        raise Stop(f'{what}: expected one {type_code}, found {len(rows)}')
    return rows[0]


def set_code(db, row_id, code):
    db.conn.execute('UPDATE app_config_object SET code = ? WHERE id = ?', (code, row_id))


def leftovers(conn):
    """Stored config rows that still name the model's year, yearTo or doubtful."""
    out = []
    model_types = ('DataBinding', 'TableColumnKey', 'GridTableColumnKey', 'EntityRendererSortFieldField',
                   'EntityRendererSearchField')
    form_ids = {r[0] for r in conn.execute(
        """SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
           JOIN app_config_object e ON e.id = o.parent_object_id JOIN app_config_object f ON f.id = e.parent_object_id
           JOIN app_config_object fe ON fe.parent_object_id = f.id JOIN app_config_type fet ON fet.id = fe.type_id
           WHERE t.code = 'DataBinding' AND fet.code = 'DataFormEntityType' AND fe.enum_value = 'CAMERA_LENS_MODEL'
             AND o.code IN ('year', 'yearTo', 'doubtful')""")}
    for i in sorted(form_ids):
        out.append(f'binding {i}')
    for i, t, code in conn.execute(
            f"""SELECT o.id, t.code, o.code FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                WHERE t.code IN ({','.join('?' * len(model_types))})
                  AND o.code IN ('model.year', 'model.yearTo', 'model.doubtful')""", model_types):
        out.append(f'{t} {i} {code}')
    for i, t in conn.execute(
            """SELECT o.id, t.code FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
               WHERE t.code = 'ExpressionBody'
                 AND (o.code LIKE '%getYear()%' OR o.code LIKE '%getYearTo()%' OR o.code LIKE '%getDoubtful()%')"""):
        out.append(f'{t} {i}')
    renderer = conn.execute(
        """SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
           WHERE t.code = 'EntityRenderer' AND o.code = ?""", (CAPTION,)).fetchone()
    if renderer:
        for i, t, code in conn.execute(
                """WITH RECURSIVE sub(id) AS (SELECT ? UNION ALL
                       SELECT o.id FROM app_config_object o JOIN sub ON o.parent_object_id = sub.id)
                   SELECT o.id, t.code, o.code FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                   WHERE o.id IN (SELECT id FROM sub)""", (renderer[0],)):
            if re.search(r'\b(year|yearTo|doubtful)\b', code or '') and t != 'EntityRendererEntityType':
                out.append(f'{t} {i} {code}')
    for view in (MODELS_VIEW,):
        for i, code in conn.execute(
                """SELECT k.id, k.code FROM app_config_object k JOIN app_config_type t ON t.id = k.type_id
                   JOIN app_config_object c ON c.id = k.parent_object_id
                   JOIN app_config_object v ON v.id = c.parent_object_id
                   JOIN app_config_type vt ON vt.id = v.type_id
                   WHERE t.code = 'TableColumnKey' AND vt.code = 'ViewNode' AND v.code = ?
                     AND k.code IN ('year', 'yearTo', 'doubtful')""", (view,)):
            out.append(f'TableColumnKey {i} {code}')
    return out


def migrate(db, report):
    conn = db.conn
    root = db.one("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                     WHERE t.code = 'AppConfig'""", (), 'AppConfig root')
    form = db.one("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                     WHERE t.code = 'DataForm' AND o.code = ?""", (FORM,), FORM)

    def view(code, before):
        v = db.one("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                      WHERE t.code = 'ViewNode' AND o.code = ?""", (code,), f'view {code}')
        return v, by_code(db, v, 'TableColumn', before, f'view {code} columns')

    def expression_id(code):
        return db.one("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                         WHERE t.code = 'Expression' AND o.code = ?""", (code,), f'expression {code}')

    # ── the state before: as V0019 / V0025 left it ──
    el = by_code(db, form, 'DataFormElement', FORM_BEFORE, FORM)
    for code, want_type, binding in (('year', 'YEAR_PICKER', 'year'), ('yearTo', 'YEAR_PICKER', 'yearTo'),
                                      ('doubtful', 'CHECKBOX', 'doubtful')):
        if child(db, el[code], 'DataFormElementType', f'{FORM}.{code}')[2] != want_type:
            raise Stop(f'{FORM}.{code}: type is not {want_type}')
        if child(db, el[code], 'DataBinding', f'{FORM}.{code}')[1] != binding:
            raise Stop(f'{FORM}.{code}: binding is not {binding}')
    old_expressions = {}
    for code, rule in OLD_RULES.items():
        rule_row = child(db, el[code], 'ValidityRule', f'{FORM}.{code}')
        ref = child(db, rule_row[0], 'ValidityExpressionRef', f'{FORM}.{code} rule')
        if ref[1] != rule:
            raise Stop(f'{FORM}.{code}: rule is {ref[1]}, not {rule}')
        refs = conn.execute("""SELECT count(*) FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                               WHERE t.code LIKE '%ExpressionRef' AND o.code = ?""", (rule,)).fetchone()[0]
        if refs != 1:
            raise Stop(f'expression {rule}: referenced {refs} times, expected only by {FORM}.{code}')
        old_expressions[rule] = expression_id(rule)
    if db.children(form, 'DataFormEntityType')[0][2] != 'CAMERA_LENS_MODEL':
        raise Stop(f'{FORM}: entity is not CAMERA_LENS_MODEL')

    views = {MODELS_VIEW: view(MODELS_VIEW, MODELS_BEFORE), LENSES_VIEW: view(LENSES_VIEW, LENSES_BEFORE)}
    columns = []
    for v, code, key, header, new_code, new_key, new_header in COLUMNS:
        col = views[v][1][code]
        key_row = child(db, col, 'TableColumnKey', f'{v}.{code}')
        header_row = child(db, col, 'TableColumnHeader', f'{v}.{code}')
        if (key_row[1], header_row[1]) != (key, header):
            raise Stop(f'{v}.{code}: expected key {key} and header {header}, found {key_row[1]} / {header_row[1]}')
        if len(db.children(col)) != 2:
            raise Stop(f'{v}.{code}: expected only key and header')
        columns.append((col, key_row[0], header_row[0], new_code, new_key, new_header))

    caption = db.one("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                        WHERE t.code = 'EntityRenderer' AND o.code = ?""", (CAPTION,), CAPTION)
    template = child(db, caption, 'EntityRendererTemplate', CAPTION)
    if template[1] != CAPTION_TEMPLATE_BEFORE:
        raise Stop(f'{CAPTION}: template is {template[1]!r}')
    sorts = db.children(caption, 'EntityRendererSortField')
    year_sort = [s for s in sorts if child(db, s[0], 'EntityRendererSortFieldField', CAPTION)[1] == 'year']
    if [s[1] for s in sorts] != ['sortBy1', 'sortBy2'] or [s[1] for s in year_sort] != ['sortBy2']:
        raise Stop(f'{CAPTION}: expected sortBy1 name, sortBy2 year')
    year_sort_field = child(db, year_sort[0][0], 'EntityRendererSortFieldField', CAPTION)[0]

    # ── the old fields and their rules go ──
    for code in GONE:
        db.delete(el[code])
    for rule, x in old_expressions.items():
        db.delete(x)

    # ── the new rules (under the root; their order does not matter) ──
    for code, _, body, description in RULES:
        expression(db, root, code, body, description)
    rule = {element_code: code for code, element_code, _, _ in RULES}

    # ── the dating block right after kind (MA2C = A), the rest behind it ──
    for code, type_value, mandatory in ELEMENTS:
        element(db, form, code, type_value, code, mandatory=mandatory, rule=rule.get(code))
    for code in BEHIND:
        db.move(el[code])

    # ── the lists, in place ──
    for col, key_row, header_row, new_code, new_key, new_header in columns:
        set_code(db, col, new_code)
        set_code(db, key_row, new_key)
        set_code(db, header_row, new_header)

    # ── the caption (gap 7) ──
    set_code(db, template[0], CAPTION_TEMPLATE_AFTER)
    set_code(db, year_sort_field, 'fromEarliest')

    # ── the result, read back ──
    after = by_code(db, form, 'DataFormElement', FORM_AFTER, f'{FORM} after')
    for code, type_value, mandatory in ELEMENTS:
        if child(db, after[code], 'DataFormElementType', code)[2] != type_value:
            raise Stop(f'{FORM}.{code}: type is not {type_value}')
    by_code(db, views[MODELS_VIEW][0], 'TableColumn',
            [c.replace('col_year', 'col_fromEarliest').replace('col_doubtful', 'col_datingCertainty')
             for c in MODELS_BEFORE], f'{MODELS_VIEW} after')
    by_code(db, views[LENSES_VIEW][0], 'TableColumn',
            [c.replace('col_year', 'col_fromEarliest') for c in LENSES_BEFORE], f'{LENSES_VIEW} after')
    rest = leftovers(conn)
    if rest:
        raise Stop('still naming the model year, yearTo or doubtful: ' + '; '.join(rest))

    def keys(v):
        return ', '.join(child(db, c[0], 'TableColumnKey', v)[1] for c in db.children(views[v][0], 'TableColumn'))

    report += [
        f'deleted {db.deleted} rows (year, yearTo, doubtful and the two rules), '
        f'inserted {db.inserted} rows, ids up to ' + str(conn.execute('SELECT MAX(id) FROM app_config_object')
                                                         .fetchone()[0]),
        f'moved {len(db.moved)} rows: ' + ', '.join(f'{o}->{n}' for o, n in db.moved),
        f'{FORM}: ' + ', '.join(c[1] for c in db.children(form, 'DataFormElement')),
        f'{MODELS_VIEW}: {keys(MODELS_VIEW)}',
        f'{LENSES_VIEW}: {keys(LENSES_VIEW)}',
        f'{CAPTION}: {CAPTION_TEMPLATE_AFTER}, sorted by name, fromEarliest',
    ]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0027'").fetchone():
        raise Stop('needs V0027')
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
