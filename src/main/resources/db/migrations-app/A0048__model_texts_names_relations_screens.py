#!/usr/bin/env python3
"""V0048 Model texts, name list and model relations on the screens (lens
model update, phase B7; 2026-12-18; lenses.md L18.4, L18.11, L18.19 B7,
L18.25; decisions ND, SF, DS, DS2, MV, LN, UR).

  python3 V0048__model_texts_names_relations_screens.py <db> [--dry-run]

What V0047 stored becomes visible and editable on the model form
`lensModelForm`:

- after `kind`: `summary` (INPUT_STRING, one English line) and
  `description` (TEXTAREA), DS; the dating block and the rest move behind
  them (Db.move);
- after `milestone`: `milestoneReason` (INPUT_STRING), MD;
- after the lens table: the GRID `names` (Name, Kind, From, To, Note;
  parent reference `model`, provider namesOfModel, row form
  lensModelNameForm) and the GRID `relations` (Kind, To model, To company,
  Certainty, Note; parent reference `fromModel`, provider relationsOfModel,
  row form lensModelRelationForm), then `marketPrices` as before
  (L18.25: versions, lenses, names, ..., model relations, market prices).
- name form `lensModelNameForm` (CAMERA_LENS_MODEL_NAME, new): `model`
  (ENTITY_SELECT, mandatory; locked when opened from the model's table),
  `name` (mandatory), `kind` (SELECT ENGRAVED / CATALOGUE / REGIONAL / CODE
  / FORMER, mandatory), `fromYear` / `toYear` (YEAR_PICKER with the year
  rules of V0017), `note`.
- relation form `lensModelRelationForm` (CAMERA_LENS_MODEL_RELATION, new):
  `fromModel` (ENTITY_SELECT, mandatory; locked from the table), `kind`
  (SELECT, mandatory), `toModel` (ENTITY_SELECT over all models, optional,
  rule modelRelationTargetValid: a model or at least a company, never the
  model itself), `toCompany` (ENTITY_SELECT over all companies, optional),
  `certainty` (SELECT, mandatory), `note`.

No list in the menu: names and relations are seen on their model (L18.25
lists no list of their own for them). The relations that point to a model
(its successors, copies, licensees) are not shown on that model: a second
table with the parent reference `toModel` is left for later. Labels stay
element codes (form layout is CW51B). Rows are found by code and parent,
never by id; the script checks the model form is as V0046 left it and none
of the new codes exists, else it stops. A real run is refused when the
ledger already holds V0048; the ledger row is written in the same
transaction. The Db helper is a copy of V0019's (ledger checksum, L18.19).
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0048'
NAME = 'model_texts_names_relations_screens'

MODEL_FORM = 'lensModelForm'
MODEL_FORM_BEFORE = ['producer', 'company', 'name', 'kind', 'fromEarliest', 'fromLatest', 'fromCirca',
                     'toEarliest', 'toLatest', 'toOngoing', 'datingCertainty', 'datingReason', 'elements',
                     'groups', 'design', 'format', 'imageCircleMm', 'note', 'milestone', 'versions', 'lenses',
                     'marketPrices']
MODEL_FORM_AFTER = (MODEL_FORM_BEFORE[:4] + ['summary', 'description'] + MODEL_FORM_BEFORE[4:19]
                    + ['milestoneReason', 'versions', 'lenses', 'names', 'relations', 'marketPrices'])

NAME_FORM, NAME_LABEL = 'lensModelNameForm', 'Lens Model Name'
RELATION_FORM, RELATION_LABEL = 'lensModelRelationForm', 'Lens Model Relation'
TARGET_RULE = 'modelRelationTargetValid'

PROVIDERS = [  # (code, entity, sort fields)
    ('namesOfModel', 'CAMERA_LENS_MODEL_NAME', ['kind', 'name']),
    ('relationsOfModel', 'CAMERA_LENS_MODEL_RELATION', ['kind']),
]
EXISTING = [('EntityProvider', 'allLensModels'), ('EntityRenderer', 'lensModelCaption'),
            ('EntityProvider', 'allCompanies'), ('EntityRenderer', 'companyName')]

FIRST_YEAR = 1700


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





TARGET_BODY = '\n'.join([
    'private String message;',
    '',
    '@Override',
    'public void execute() {',
    '    CameraLensModelRelation r = (CameraLensModelRelation) getInjectionContext().getEditorEntity();',
    '    if (r == null) { setResult(true); return; }',
    '    if (r.getToModel() == null && r.getToCompany() == null) {',
    '        message = "Choose the model, or at least its company.";',
    '        setResult(false);',
    '        return;',
    '    }',
    '    if (r.getToModel() != null && r.getFromModel() != null && r.getToModel().getId() != null',
    '            && r.getToModel().getId().equals(r.getFromModel().getId())) {',
    '        message = "A model cannot be related to itself.";',
    '        setResult(false);',
    '        return;',
    '    }',
    '    setResult(true);',
    '}',
    '',
    '@Override',
    'public String getMessage() { return message; }'])

SUFFIX = ' (validity rule, lens model update B7)'
# (code, expression type, body, description)
EXPRESSIONS = [
    ('modelNameFromYearValid', 'INJECTABLE_CLASS', year_body('CameraLensModelName', 'getFromYear'),
     f'{NAME_FORM}.fromYear: empty, or {FIRST_YEAR} .. next year' + SUFFIX),
    ('modelNameToYearValid', 'INJECTABLE_CLASS',
     year_body('CameraLensModelName', 'getToYear', [('fromYear', 'getFromYear')]),
     f'{NAME_FORM}.toYear: empty, or {FIRST_YEAR} .. next year, and not before fromYear' + SUFFIX),
    (TARGET_RULE, 'INJECTABLE_CLASS', TARGET_BODY,
     f'{RELATION_FORM}.toModel: a model or at least a company, not the model itself' + SUFFIX),
]

NAME_COLUMNS = [
    ('col_name', 'name', 'Name'),
    ('col_kind', 'kind', 'Kind'),
    ('col_from', 'fromYear', 'From'),
    ('col_to', 'toYear', 'To'),
    ('col_note', 'note', 'Note'),
]
RELATION_COLUMNS = [  # (code, key, header, renderer)
    ('col_kind', 'kind', 'Kind', None),
    ('col_toModel', 'toModel', 'To model', 'lensModelCaption'),
    ('col_toCompany', 'toCompany.name', 'To company', None),
    ('col_certainty', 'certainty', 'Certainty', None),
    ('col_note', 'note', 'Note', None),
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
    db.insert(row_form, None, g, 'GridDataFormRef')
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
    new = ([('DataForm', c) for c in (NAME_FORM, RELATION_FORM)]
           + [('EntityProvider', p[0]) for p in PROVIDERS]
           + [('Expression', x[0]) for x in EXPRESSIONS])
    for type_code, code in new:
        if exists(type_code, code):
            raise Stop(f'{type_code} {code} exists already')
    for type_code, code in EXISTING:
        if not exists(type_code, code):
            raise Stop(f'{type_code} {code} is missing')
    model_form = node('DataForm', MODEL_FORM)
    mo = by_code(db, model_form, 'DataFormElement', MODEL_FORM_BEFORE, MODEL_FORM)
    if child_value(db, model_form, 'DataFormEntityType') != 'CAMERA_LENS_MODEL':
        raise Stop(f'{MODEL_FORM}: entity is not CAMERA_LENS_MODEL')
    counts = (conn.execute('SELECT COUNT(*) FROM camera_lens_model_name').fetchone()[0],
              conn.execute('SELECT COUNT(*) FROM camera_lens_model_relation').fetchone()[0])
    if counts != (579, 419):
        raise Stop(f'expected 579 names and 419 relations (V0047), found {counts}')

    # ── expressions and providers (under the root) ──
    for code, expr_type, body, description in EXPRESSIONS:
        expression(db, root, code, expr_type, body, description)
    for code, entity, sorts in PROVIDERS:
        provider(db, root, code, entity, sorts)

    # ── the name form ──
    nf = new_form(db, root, NAME_FORM, 'CAMERA_LENS_MODEL_NAME', NAME_LABEL)
    entity_select(db, nf, 'model', 'allLensModels', 'lensModelCaption')
    element(db, nf, 'name', 'INPUT_STRING', mandatory=True)
    select(db, nf, 'kind')
    years(db, nf, 'modelNameFromYearValid', 'modelNameToYearValid')
    element(db, nf, 'note', 'INPUT_STRING')

    # ── the relation form ──
    rf = new_form(db, root, RELATION_FORM, 'CAMERA_LENS_MODEL_RELATION', RELATION_LABEL)
    entity_select(db, rf, 'fromModel', 'allLensModels', 'lensModelCaption')
    select(db, rf, 'kind')
    tm = optional_select(db, rf, 'toModel', 'allLensModels', 'lensModelCaption')
    v = db.insert('toModel_validity', None, tm, 'ValidityRule')
    db.insert(TARGET_RULE, None, v, 'ValidityExpressionRef')
    optional_select(db, rf, 'toCompany', 'allCompanies', 'companyName')
    select(db, rf, 'certainty')
    element(db, rf, 'note', 'INPUT_STRING')

    # ── the model form ──
    element(db, model_form, 'summary', 'INPUT_STRING')
    element(db, model_form, 'description', 'TEXTAREA')
    for code in MODEL_FORM_BEFORE[4:19]:
        db.move(mo[code])
    element(db, model_form, 'milestoneReason', 'INPUT_STRING')
    for code in ('versions', 'lenses'):
        db.move(mo[code])
    table(db, model_form, 'names', NAME_COLUMNS, 'model', NAME_FORM, 'namesOfModel')
    table(db, model_form, 'relations', RELATION_COLUMNS, 'fromModel', RELATION_FORM, 'relationsOfModel')
    db.move(mo['marketPrices'])

    # ── the result, read back ──
    by_code(db, model_form, 'DataFormElement', MODEL_FORM_AFTER, f'{MODEL_FORM} after')
    by_code(db, nf, 'DataFormElement', ['model', 'name', 'kind', 'fromYear', 'toYear', 'note'], NAME_FORM)
    by_code(db, rf, 'DataFormElement', ['fromModel', 'kind', 'toModel', 'toCompany', 'certainty', 'note'],
            RELATION_FORM)
    refs = conn.execute("""SELECT o.code FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                           WHERE t.code LIKE '%ExpressionRef' OR t.code IN ('EntityProviderRef',
                           'EntityRendererRef', 'ViewNodeProviderRef')""").fetchall()
    used = {r[0] for r in refs}
    unused = [c for c in [x[0] for x in EXPRESSIONS] + [p[0] for p in PROVIDERS] if c not in used]
    if unused:
        raise Stop(f'not referenced: {unused}')

    def codes(parent, type_code='DataFormElement'):
        return ', '.join(c[1] for c in db.children(parent, type_code))

    report += [
        f'inserted {db.inserted} rows, moved {len(db.moved)}, ids up to '
        + str(conn.execute('SELECT MAX(id) FROM app_config_object').fetchone()[0]),
        f'{MODEL_FORM}: {codes(model_form)}',
        f'{NAME_FORM}: {codes(nf)}',
        f'{RELATION_FORM}: {codes(rf)}',
    ]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0047'").fetchone():
        raise Stop('needs V0047')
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
