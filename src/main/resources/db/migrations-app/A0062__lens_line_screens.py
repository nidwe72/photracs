#!/usr/bin/env python3
"""V0062 Lens lines on the screens (lens model update, phase B10; 2026-12-18;
lenses.md L18.11, L18.19 B10, L18.25, L18.33; decisions LM, ML, UN, UR).

  python3 V0062__lens_line_screens.py <db> [--dry-run]

What V0061 stored becomes visible and editable:

- list `lensLines` "Lens Lines" in the menu group Lenses after Lens Models
  (L18.25 "lists of their own: lens lines"): Name, Producer, Kind, Parent,
  From, To; provider allLensLines (producer, name), form lensLineForm.
- form `lensLineForm` (CAMERA_LENS_LINE): producer (ENTITY_SELECT over the lens
  producers), name, kind (SELECT SERIES / SYSTEM / GROUP), parent
  (ENTITY_SELECT over the lines, optional: a GROUP line, ML), fromYear and
  toYear (YEAR_PICKER, rules lensLineFromYearValid / lensLineToYearValid:
  1700 .. next year, "to" not before "from"), note, then the GRIDs `members`
  (Model; row form lensLineMemberForm) and `lines`, the lines of a GROUP,
  read-only (Name, Kind; no row form).
- row form `lensLineMemberForm` (CAMERA_LENS_LINE_MEMBER): line, model.
- model form `lensModelForm`: the GRID `lines` (line memberships, L18.25:
  after the constructions) with Line, Kind, Parent; row form
  lensLineMemberForm; the tables after it (builders, relations, marketPrices)
  move behind it (Db.move, as V0057).

Labels stay element codes (form layout is CW51B). Rows are found by code and
parent, never by id; the script checks the model form and the group Lenses are
as V0057 left them and none of the new codes exists, else it stops. A real run
is refused when the ledger already holds V0062; the ledger row is written in
the same transaction. The Db helper is a copy of V0019's (ledger checksum,
L18.19).
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0062'
NAME = 'lens_line_screens'
FIRST_YEAR = 1700
SUFFIX = ' (validity rule, lens model update B10)'

MODEL_FORM = 'lensModelForm'
MODEL_FORM_BEFORE = ['producer', 'company', 'soldUnder', 'name', 'kind', 'summary', 'description', 'fromEarliest',
                     'fromLatest', 'fromCirca', 'toEarliest', 'toLatest', 'toOngoing', 'datingCertainty',
                     'datingReason', 'format', 'imageCircleMm', 'converterFactor', 'note', 'milestone',
                     'milestoneReason', 'versions', 'lenses', 'names', 'constructions', 'builders', 'relations',
                     'marketPrices']
MOVED = ['builders', 'relations', 'marketPrices']
MODEL_FORM_AFTER = MODEL_FORM_BEFORE[:25] + ['lines'] + MOVED
LENS_VIEWS_BEFORE = ['lenses', 'lensModels']
LINE_FORM, LINE_LABEL = 'lensLineForm', 'Lens Line'
MEMBER_FORM, MEMBER_LABEL = 'lensLineMemberForm', 'Lens Line Member'

PROVIDERS = [  # (code, entity, sort fields)
    ('allLensLines', 'CAMERA_LENS_LINE', ['producer.company.name', 'name']),
    ('membersOfLine', 'CAMERA_LENS_LINE_MEMBER', ['model.name']),
    ('linesOfModel', 'CAMERA_LENS_LINE_MEMBER', ['line.name']),
    ('linesOfGroup', 'CAMERA_LENS_LINE', ['name']),
]
RENDERERS = [  # (code, entity, template, search fields, sort fields)
    ('lensLineCaption', 'CAMERA_LENS_LINE', '{{name}} ({{producer.company.name}})', ['name'],
     ['producer.company.name', 'name']),
]
EXISTING = [('EntityProvider', 'allLensModels'), ('EntityRenderer', 'lensModelCaption'),
            ('EntityProvider', 'allLensProducers'), ('EntityRenderer', 'lensProducerName')]

MEMBER_COLUMNS = [('col_model', 'model', 'Model', 'lensModelCaption')]
GROUP_COLUMNS = [('col_name', 'name', 'Name', None), ('col_kind', 'kind', 'Kind', None)]
MODEL_LINE_COLUMNS = [('col_line', 'line', 'Line', 'lensLineCaption'), ('col_kind', 'line.kind', 'Kind', None),
                      ('col_parent', 'line.parent.name', 'Parent', None)]
LIST_COLUMNS = [('col_name', 'name', 'Name'), ('col_producer', 'producer.company.name', 'Producer'),
                ('col_kind', 'kind', 'Kind'), ('col_parent', 'parent.name', 'Parent'),
                ('col_from', 'fromYear', 'From'), ('col_to', 'toYear', 'To')]


class Stop(Exception):
    pass


# ── expressions ─────────────────────────────────────────────────────

def year_body(entity, getter, not_before=()):
    """The year rule of V0017 / V0031: empty, or 1700 .. next year, and not
    before the (element, getter) pairs."""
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

    def delete(self, root):
        ids = self.subtree(root)
        self.conn.executemany('DELETE FROM app_config_object WHERE id = ?', [(i,) for i in ids])
        return ids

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


def entity_select(db, form, code, provider_ref, renderer_ref):
    e = db.insert(code, None, form, 'DataFormElement')
    db.insert(f'{code}_type', 'ENTITY_SELECT', e, 'DataFormElementType')
    db.insert(code, None, e, 'DataBinding')
    db.insert(provider_ref, None, e, 'EntityProviderRef')
    db.insert(renderer_ref, None, e, 'EntityRendererRef')
    db.insert('true', None, e, 'Mandatory')
    db.insert('true', None, e, 'Editable')
    return e


def years(db, form, from_rule, to_rule):
    element(db, form, 'fromYear', 'YEAR_PICKER', rule=from_rule)
    element(db, form, 'toYear', 'YEAR_PICKER', rule=to_rule)


def new_form(db, root, code, entity, label):
    f = db.insert(code, None, root, 'DataForm')
    db.insert(f'{code}_entity', entity, f, 'DataFormEntityType')
    db.insert(label, None, f, 'DataFormLabel')
    return f


def expression(db, root, code, expr_type, body, description):
    x = db.insert(code, None, root, 'Expression')
    db.insert(expr_type, expr_type, x, 'ExpressionType')
    db.insert('BOOLEAN_VALUE', 'BOOLEAN_VALUE', x, 'InjectableBaseClass')
    db.insert(body, None, x, 'ExpressionBody')
    db.insert(description, None, x, 'ExpressionDescription')


def provider(db, root, code, entity, sorts):
    p = db.insert(code, None, root, 'EntityProvider')
    db.insert(entity, entity, p, 'EntityProviderEntityType')
    for i, field in enumerate(sorts, 1):
        s = db.insert(f'sortBy{i}', None, p, 'SortField')
        db.insert(field, None, s, 'SortFieldField')
        db.insert('ASC', 'ASC', s, 'SortDirection')


def by_code(db, parent, type_code, expected, what):
    rows = db.children(parent, type_code)
    codes = [r[1] for r in rows]
    if codes != expected:
        raise Stop(f'{what}: expected {expected}, found {codes}')
    return {r[1]: r[0] for r in rows}


def child_value(db, parent, type_code):
    rows = db.children(parent, type_code)
    return rows[0][2] or rows[0][1] if len(rows) == 1 else None


def optional_select(db, form, code, provider_ref, renderer_ref, binding=None):
    e = db.insert(code, None, form, 'DataFormElement')
    db.insert(f'{code}_type', 'ENTITY_SELECT', e, 'DataFormElementType')
    db.insert(binding or code, None, e, 'DataBinding')
    db.insert(provider_ref, None, e, 'EntityProviderRef')
    db.insert(renderer_ref, None, e, 'EntityRendererRef')
    db.insert('true', None, e, 'Editable')
    return e


def select(db, form, code, mandatory=True):
    e = db.insert(code, None, form, 'DataFormElement')
    db.insert(f'{code}_type', 'SELECT', e, 'DataFormElementType')
    db.insert(code, None, e, 'DataBinding')
    if mandatory:
        db.insert('true', None, e, 'Mandatory')
    db.insert('true', None, e, 'Editable')
    return e


def table(db, form, code, columns, parent_reference, row_form, provider_ref):
    g = db.insert(code, None, form, 'DataFormElement')
    db.insert('GRID', 'GRID', g, 'DataFormElementType')
    db.insert(provider_ref, None, g, 'EntityProviderRef')
    for c_code, key, header, *rest in columns:
        c = db.insert(c_code, None, g, 'GridTableColumn')
        db.insert(key, None, c, 'GridTableColumnKey')
        db.insert(header, None, c, 'GridTableColumnHeader')
        if rest and rest[0]:
            db.insert(rest[0], None, c, 'GridTableColumnRendererRef')
    db.insert('true', None, g, 'Editable')
    db.insert(parent_reference, None, g, 'ParentReference')
    if row_form:
        db.insert(row_form, None, g, 'GridDataFormRef')
    return g


def renderer(db, root, code, entity, template, search, sorts):
    r = db.insert(code, None, root, 'EntityRenderer')
    db.insert(entity, entity, r, 'EntityRendererEntityType')
    db.insert(template, None, r, 'EntityRendererTemplate')
    for field in search:
        db.insert(field, None, r, 'EntityRendererSearchField')
    for i, field in enumerate(sorts, 1):
        s = db.insert(f'sortBy{i}', None, r, 'EntityRendererSortField')
        db.insert(field, None, s, 'EntityRendererSortFieldField')
        db.insert('ASC', 'ASC', s, 'EntityRendererSortFieldDirection')


def checkbox(db, form, code):
    return element(db, form, code, 'CHECKBOX')


def move_one(db, row):
    """Gives one row (not its subtree) a new id above all others: a menu
    group moves to the end of its level, its lists keep their ids."""
    new = db.conn.execute('SELECT MAX(id) + 1 FROM app_config_object').fetchone()[0]
    db.conn.execute('UPDATE app_config_object SET id = ? WHERE id = ?', (new, row))
    db.conn.execute('UPDATE app_config_object SET parent_object_id = ? WHERE parent_object_id = ?', (new, row))
    db.moved.append((row, new))
    return new


def child_id(db, parent, type_code, what):
    rows = db.children(parent, type_code)
    if len(rows) != 1:
        raise Stop(f'{what}: expected one {type_code}, found {len(rows)}')
    return rows[0][0]


def set_code(db, row, code):
    db.conn.execute('UPDATE app_config_object SET code = ? WHERE id = ?', (code, row))



# (code, expression type, body, description)
EXPRESSIONS = [
    ('lensLineFromYearValid', 'INJECTABLE_CLASS', year_body('CameraLensLine', 'getFromYear'),
     f'{LINE_FORM}.fromYear: empty, or {FIRST_YEAR} .. next year' + SUFFIX),
    ('lensLineToYearValid', 'INJECTABLE_CLASS',
     year_body('CameraLensLine', 'getToYear', [('fromYear', 'getFromYear')]),
     f'{LINE_FORM}.toYear: empty, or {FIRST_YEAR} .. next year, not before fromYear' + SUFFIX),
]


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
    new = ([('DataForm', c) for c in (LINE_FORM, MEMBER_FORM)] + [('ViewNode', 'lensLines')]
           + [('EntityProvider', p[0]) for p in PROVIDERS]
           + [('EntityRenderer', r[0]) for r in RENDERERS]
           + [('Expression', x[0]) for x in EXPRESSIONS])
    for type_code, code in new:
        if exists(type_code, code):
            raise Stop(f'{type_code} {code} exists already')
    for type_code, code in EXISTING:
        if not exists(type_code, code):
            raise Stop(f'{type_code} {code} is missing')
    model_form = node('DataForm', MODEL_FORM)
    mf = by_code(db, model_form, 'DataFormElement', MODEL_FORM_BEFORE, MODEL_FORM)
    if child_value(db, model_form, 'DataFormEntityType') != 'CAMERA_LENS_MODEL':
        raise Stop(f'{MODEL_FORM}: entity is not CAMERA_LENS_MODEL')
    group = node('ViewNode', 'grpLenses')
    by_code(db, group, 'ViewNode', LENS_VIEWS_BEFORE, 'grpLenses')
    counts = tuple(conn.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in (
        'camera_lens_line', 'camera_lens_line_member'))
    if counts != (382, 3154):
        raise Stop(f'expected 382 lines and 3154 members (V0061), found {counts}')

    # ── expressions, providers and renderers (under the root) ──
    for code, expr_type, body, description in EXPRESSIONS:
        expression(db, root, code, expr_type, body, description)
    for code, entity, sorts in PROVIDERS:
        provider(db, root, code, entity, sorts)
    for code, entity, template, search, sorts in RENDERERS:
        renderer(db, root, code, entity, template, search, sorts)

    # ── forms ──
    mbf = new_form(db, root, MEMBER_FORM, 'CAMERA_LENS_LINE_MEMBER', MEMBER_LABEL)
    entity_select(db, mbf, 'line', 'allLensLines', 'lensLineCaption')
    entity_select(db, mbf, 'model', 'allLensModels', 'lensModelCaption')
    lf = new_form(db, root, LINE_FORM, 'CAMERA_LENS_LINE', LINE_LABEL)
    entity_select(db, lf, 'producer', 'allLensProducers', 'lensProducerName')
    element(db, lf, 'name', 'INPUT_STRING', mandatory=True)
    select(db, lf, 'kind')
    optional_select(db, lf, 'parent', 'allLensLines', 'lensLineCaption')
    years(db, lf, 'lensLineFromYearValid', 'lensLineToYearValid')
    element(db, lf, 'note', 'INPUT_STRING')
    table(db, lf, 'members', MEMBER_COLUMNS, 'line', MEMBER_FORM, 'membersOfLine')
    g = table(db, lf, 'lines', GROUP_COLUMNS, 'parent', None, 'linesOfGroup')

    # ── the model form: the line memberships after the constructions ──
    table(db, model_form, 'lines', MODEL_LINE_COLUMNS, 'model', MEMBER_FORM, 'linesOfModel')
    for code in MOVED:
        db.move(mf[code])

    # ── menu: Lens Lines in the group Lenses ──
    vn = db.insert('lensLines', None, group, 'ViewNode')
    db.insert('lensLines_type', 'ENTITY_LIST', vn, 'ViewNodeType')
    db.insert('Lens Lines', None, vn, 'ViewNodeLabel')
    db.insert('allLensLines', None, vn, 'ViewNodeProviderRef')
    db.insert(LINE_FORM, None, vn, 'ViewNodeDataFormRef')
    for c_code, key, header in LIST_COLUMNS:
        c = db.insert(c_code, None, vn, 'TableColumn')
        db.insert(key, None, c, 'TableColumnKey')
        db.insert(header, None, c, 'TableColumnHeader')

    # ── the result, read back ──
    by_code(db, model_form, 'DataFormElement', MODEL_FORM_AFTER, f'{MODEL_FORM} after')
    by_code(db, group, 'ViewNode', LENS_VIEWS_BEFORE + ['lensLines'], 'grpLenses after')
    by_code(db, lf, 'DataFormElement', ['producer', 'name', 'kind', 'parent', 'fromYear', 'toYear', 'note',
                                        'members', 'lines'], LINE_FORM)
    if db.children(g, 'GridDataFormRef'):
        raise Stop(f'{LINE_FORM}.lines must be read-only (no row form)')
    refs = conn.execute("""SELECT o.code FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                           WHERE t.code LIKE '%ExpressionRef' OR t.code IN ('EntityProviderRef',
                           'EntityRendererRef', 'ViewNodeProviderRef', 'GridTableColumnRendererRef',
                           'GridDataFormRef', 'ViewNodeDataFormRef')""").fetchall()
    used = {r[0] for r in refs}
    unused = [c for c in [x[0] for x in EXPRESSIONS] + [p[0] for p in PROVIDERS] + [r[0] for r in RENDERERS]
              + [LINE_FORM, MEMBER_FORM] if c not in used]
    if unused:
        raise Stop(f'not referenced: {unused}')

    def codes(parent, type_code='DataFormElement'):
        return ', '.join(c[1] for c in db.children(parent, type_code))

    report += [
        f'inserted {db.inserted} rows, moved {len(db.moved)}, ids up to '
        + str(conn.execute('SELECT MAX(id) FROM app_config_object').fetchone()[0]),
        f'{MODEL_FORM}: {codes(model_form)}',
        f'{LINE_FORM}: {codes(lf)}',
        f'grpLenses: {codes(group, "ViewNode")}',
    ]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0061'").fetchone():
        raise Stop('needs V0061')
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
