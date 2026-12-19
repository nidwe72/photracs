#!/usr/bin/env python3
"""V0057 Constructions, construction types, patents and features on the
screens (lens model update, phase B8; 2026-12-18; lenses.md L18.10, L18.19
B8, L18.25, L18.32 NH, L18.33; decisions LS, SG, CT, MP, NM, NH, UN, UR).

  python3 V0057__construction_screens.py <db> [--dry-run]

What V0056 stored becomes visible and editable, and the model form shows
its counts only through its constructions (NH):

- model form `lensModelForm`: the elements `elements`, `groups` and `design`
  are deleted (V0058 drops their columns); after the table `names` comes the
  GRID `constructions` (Construction, Kind, Elements, Groups, Type,
  Certainty, Note; parent reference `model`, provider constructionsOfModel,
  row form lensModelConstructionForm): the counts are read-only columns of
  the construction (L18.25: versions, lenses, names, constructions, ...,
  builders, model relations, market prices).
- the validity rules lensModelElementsValid / lensModelGroupsValid ("empty,
  or at least 1", CW51A W8) move to the construction: same rows, renamed
  constructionElementsValid / constructionGroupsValid, reading
  CameraLensConstruction.
- row form `lensModelConstructionForm` (CAMERA_LENS_MODEL_CONSTRUCTION):
  model (locked from the table), construction (ENTITY_SELECT over all
  constructions), kind (SELECT OWN_DESIGN / TYPE_EXAMPLE), certainty, note.
- construction form `constructionForm` (CAMERA_LENS_CONSTRUCTION): name,
  elementCount, groupCount (with the rules above), type (ENTITY_SELECT over
  the construction types, optional), typeCertainty, designer, note, then the
  tables `features` (row form constructionFeatureForm), `patents` (Patent,
  Example; row form constructionPatentForm) and `models`, the models using
  it, read-only (no row form; L18.25).
- construction type form `constructionTypeForm` (CAMERA_LENS_CONSTRUCTION_TYPE):
  name, parent (ENTITY_SELECT over the types, optional: the tree of CT),
  fromYear (YEAR_PICKER, rule constructionTypeFromYearValid), note.
- patent form `patentForm` (PATENT): country, number (mandatory), kindCode,
  rawNumber, assignee, inventor, filedDate, grantedDate (ISO text), link,
  note.
- feature form `lensFeatureForm` (CAMERA_LENS_FEATURE): code, name, note.
- menu group `grpConstruction` "Construction" after Companies (UN) with the
  lists constructions "Constructions" (Name, Elements, Groups, Type,
  Designer), constructionTypes "Construction Types" (Name, Parent, From) and
  patents "Patents" (Country, Number, Kind code, Assignee, Inventor); the
  list lensFeatures "Lens Features" (Code, Name) at the end of Master data.
  Only the group rows grpSources, grpMasterData and grpCameras get new ids
  (to stay after the new group), their lists keep theirs (as V0052).

Labels stay element codes (form layout is CW51B). Rows are found by code
and parent, never by id; the script checks the model form is as V0052 left
it and none of the new codes exists, else it stops. A real run is refused
when the ledger already holds V0057; the ledger row is written in the same
transaction. The Db helper is a copy of V0019's (ledger checksum, L18.19).
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0057'
NAME = 'construction_screens'
FIRST_YEAR = 1700
SUFFIX = ' (validity rule, lens model update B8)'

MODEL_FORM = 'lensModelForm'
MODEL_FORM_BEFORE = ['producer', 'company', 'soldUnder', 'name', 'kind', 'summary', 'description', 'fromEarliest',
                     'fromLatest', 'fromCirca', 'toEarliest', 'toLatest', 'toOngoing', 'datingCertainty',
                     'datingReason', 'elements', 'groups', 'design', 'format', 'imageCircleMm', 'converterFactor',
                     'note', 'milestone', 'milestoneReason', 'versions', 'lenses', 'names', 'builders', 'relations',
                     'marketPrices']
MODEL_FORM_AFTER = (MODEL_FORM_BEFORE[:15] + MODEL_FORM_BEFORE[18:27] + ['constructions']
                    + MODEL_FORM_BEFORE[27:])
DROPPED_ELEMENTS = ['elements', 'groups', 'design']
COUNT_RULES = [('lensModelElementsValid', 'constructionElementsValid', 'getElements', 'getElementCount',
                'elementCount'),
               ('lensModelGroupsValid', 'constructionGroupsValid', 'getGroups', 'getGroupCount', 'groupCount')]

LINK_FORM, LINK_LABEL = 'lensModelConstructionForm', 'Model Construction'
CONSTRUCTION_FORM, CONSTRUCTION_LABEL = 'constructionForm', 'Construction'
TYPE_FORM, TYPE_LABEL = 'constructionTypeForm', 'Construction Type'
PATENT_FORM, PATENT_LABEL = 'patentForm', 'Patent'
FEATURE_FORM, FEATURE_LABEL = 'lensFeatureForm', 'Lens Feature'
CFEATURE_FORM, CFEATURE_LABEL = 'constructionFeatureForm', 'Construction Feature'
CPATENT_FORM, CPATENT_LABEL = 'constructionPatentForm', 'Construction Patent'
GROUP, GROUP_LABEL = 'grpConstruction', 'Construction'
ROOT_VIEWS_BEFORE = ['grpLenses', 'grpMounts', 'grpCompanies', 'grpSources', 'grpMasterData', 'grpCameras']
ROOT_VIEWS_AFTER = ['grpLenses', 'grpMounts', 'grpCompanies', GROUP, 'grpSources', 'grpMasterData', 'grpCameras']
MASTER_BEFORE = ['filterSystems', 'lensHoods', 'focusDrives']

PROVIDERS = [  # (code, entity, sort fields)
    ('allConstructions', 'CAMERA_LENS_CONSTRUCTION', ['name']),
    ('allConstructionTypes', 'CAMERA_LENS_CONSTRUCTION_TYPE', ['name']),
    ('allPatents', 'PATENT', ['country', 'number']),
    ('allLensFeatures', 'CAMERA_LENS_FEATURE', ['code']),
    ('constructionsOfModel', 'CAMERA_LENS_MODEL_CONSTRUCTION', ['kind', 'construction.name']),
    ('modelsOfConstruction', 'CAMERA_LENS_MODEL_CONSTRUCTION', ['kind', 'model.name']),
    ('featuresOfConstruction', 'CAMERA_LENS_CONSTRUCTION_FEATURE', ['feature.code']),
    ('patentsOfConstruction', 'CAMERA_LENS_CONSTRUCTION_PATENT', ['patent.country', 'patent.number']),
]
RENDERERS = [  # (code, entity, template, search fields, sort fields)
    ('constructionName', 'CAMERA_LENS_CONSTRUCTION', '{{name}}', ['name'], ['name']),
    ('constructionTypeName', 'CAMERA_LENS_CONSTRUCTION_TYPE', '{{name}}', ['name'], ['name']),
    ('patentCaption', 'PATENT', '{{country}} {{number}}', ['number'], ['country', 'number']),
    ('lensFeatureName', 'CAMERA_LENS_FEATURE', '{{name}}', ['name'], ['code']),
]
EXISTING = [('EntityProvider', 'allLensModels'), ('EntityRenderer', 'lensModelCaption')]

MODEL_CONSTRUCTION_COLUMNS = [  # (code, key, header, renderer)
    ('col_construction', 'construction.name', 'Construction', None),
    ('col_kind', 'kind', 'Kind', None),
    ('col_elements', 'construction.elementCount', 'Elements', None),
    ('col_groups', 'construction.groupCount', 'Groups', None),
    ('col_type', 'construction.type.name', 'Type', None),
    ('col_certainty', 'certainty', 'Certainty', None),
    ('col_note', 'note', 'Note', None),
]
FEATURE_COLUMNS = [('col_feature', 'feature.name', 'Feature', None)]
PATENT_COLUMNS = [('col_patent', 'patent', 'Patent', 'patentCaption'),
                  ('col_example', 'exampleNumber', 'Example', None)]
MODELS_COLUMNS = [('col_model', 'model', 'Model', 'lensModelCaption'), ('col_kind', 'kind', 'Kind', None),
                  ('col_certainty', 'certainty', 'Certainty', None), ('col_note', 'note', 'Note', None)]
LISTS = [  # (group, view code, label, provider, form, columns)
    (GROUP, 'constructions', 'Constructions', 'allConstructions', CONSTRUCTION_FORM,
     [('col_name', 'name', 'Name'), ('col_elements', 'elementCount', 'Elements'),
      ('col_groups', 'groupCount', 'Groups'), ('col_type', 'type.name', 'Type'),
      ('col_designer', 'designer', 'Designer')]),
    (GROUP, 'constructionTypes', 'Construction Types', 'allConstructionTypes', TYPE_FORM,
     [('col_name', 'name', 'Name'), ('col_parent', 'parent.name', 'Parent'), ('col_from', 'fromYear', 'From')]),
    (GROUP, 'patents', 'Patents', 'allPatents', PATENT_FORM,
     [('col_country', 'country', 'Country'), ('col_number', 'number', 'Number'),
      ('col_kindCode', 'kindCode', 'Kind code'), ('col_assignee', 'assignee', 'Assignee'),
      ('col_inventor', 'inventor', 'Inventor')]),
    ('grpMasterData', 'lensFeatures', 'Lens Features', 'allLensFeatures', FEATURE_FORM,
     [('col_code', 'code', 'Code'), ('col_name', 'name', 'Name')]),
]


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











# (code, expression type, body, description)
EXPRESSIONS = [('constructionTypeFromYearValid', 'INJECTABLE_CLASS',
                year_body('CameraLensConstructionType', 'getFromYear'),
                f'{TYPE_FORM}.fromYear: empty, or {FIRST_YEAR} .. next year' + SUFFIX)]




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


def count_body(getter):
    """The rule of CW51A W8 ("empty, or at least 1"), now on the construction."""
    return '\n'.join([
        'private String message;',
        '',
        '@Override',
        'public void execute() {',
        '    CameraLensConstruction r = (CameraLensConstruction) getInjectionContext().getEditorEntity();',
        f'    Integer v = r == null ? null : r.{getter}();',
        '    if (v == null) { setResult(true); return; }',
        '    if (v.intValue() < 1) {',
        '        message = "At least 1.";',
        '        setResult(false);',
        '        return;',
        '    }',
        '    setResult(true);',
        '}',
        '',
        '@Override',
        'public String getMessage() { return message; }'])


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
    new = ([('DataForm', c) for c in (LINK_FORM, CONSTRUCTION_FORM, TYPE_FORM, PATENT_FORM, FEATURE_FORM,
                                      CFEATURE_FORM, CPATENT_FORM)]
           + [('ViewNode', GROUP)] + [('ViewNode', v[1]) for v in LISTS]
           + [('EntityProvider', p[0]) for p in PROVIDERS]
           + [('EntityRenderer', r[0]) for r in RENDERERS]
           + [('Expression', x[0]) for x in EXPRESSIONS]
           + [('Expression', r[1]) for r in COUNT_RULES])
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
    views = by_code(db, root, 'ViewNode', ROOT_VIEWS_BEFORE, 'root views')
    by_code(db, views['grpMasterData'], 'ViewNode', MASTER_BEFORE, 'grpMasterData')
    rules = {}
    for old, new_code, old_getter, _, element_code in COUNT_RULES:
        x = node('Expression', old)
        body = child_id(db, x, 'ExpressionBody', old)
        text = conn.execute('SELECT code FROM app_config_object WHERE id = ?', (body,)).fetchone()[0]
        if f'r.{old_getter}()' not in text:
            raise Stop(f'{old}: body does not read {old_getter}')
        refs = conn.execute("""SELECT o.parent_object_id FROM app_config_object o JOIN app_config_type t
                               ON t.id = o.type_id WHERE t.code LIKE '%ExpressionRef' AND o.code = ?""",
                            (old,)).fetchall()
        under = {db.subtree(mf[c]).__contains__(r[0]) for r in refs for c in DROPPED_ELEMENTS}
        if len(refs) != 1 or True not in under:
            raise Stop(f'{old}: expected one reference, from the model form element {element_code}')
        rules[old] = (x, body)
    counts = tuple(conn.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in (
        'camera_lens_construction', 'camera_lens_construction_type', 'patent', 'camera_lens_feature',
        'camera_lens_model_construction'))
    if counts != (5421, 53, 1244, 8, 5633):
        raise Stop(f'expected 5421 constructions, 53 types, 1244 patents, 8 features, 5633 model links (V0056), '
                   f'found {counts}')

    # ── the model form: counts only through the construction (NH) ──
    removed = []
    for code in DROPPED_ELEMENTS:
        removed += db.delete(mf[code])

    # ── the count rules move to the construction ──
    for old, new_code, _, new_getter, element_code in COUNT_RULES:
        x, body = rules[old]
        set_code(db, x, new_code)
        set_code(db, body, count_body(new_getter))
        set_code(db, child_id(db, x, 'ExpressionDescription', old),
                 f'{CONSTRUCTION_FORM}.{element_code}: empty, or at least 1 (CW51A W8; moved from the model, B8)')

    # ── expressions, providers and renderers (under the root) ──
    for code, expr_type, body, description in EXPRESSIONS:
        expression(db, root, code, expr_type, body, description)
    for code, entity, sorts in PROVIDERS:
        provider(db, root, code, entity, sorts)
    for code, entity, template, search, sorts in RENDERERS:
        renderer(db, root, code, entity, template, search, sorts)

    # ── row forms ──
    lf = new_form(db, root, LINK_FORM, 'CAMERA_LENS_MODEL_CONSTRUCTION', LINK_LABEL)
    entity_select(db, lf, 'model', 'allLensModels', 'lensModelCaption')
    entity_select(db, lf, 'construction', 'allConstructions', 'constructionName')
    select(db, lf, 'kind')
    select(db, lf, 'certainty')
    element(db, lf, 'note', 'INPUT_STRING')
    ff = new_form(db, root, CFEATURE_FORM, 'CAMERA_LENS_CONSTRUCTION_FEATURE', CFEATURE_LABEL)
    entity_select(db, ff, 'construction', 'allConstructions', 'constructionName')
    entity_select(db, ff, 'feature', 'allLensFeatures', 'lensFeatureName')
    pf = new_form(db, root, CPATENT_FORM, 'CAMERA_LENS_CONSTRUCTION_PATENT', CPATENT_LABEL)
    entity_select(db, pf, 'construction', 'allConstructions', 'constructionName')
    entity_select(db, pf, 'patent', 'allPatents', 'patentCaption')
    element(db, pf, 'exampleNumber', 'INPUT_STRING')

    # ── the construction form ──
    cf = new_form(db, root, CONSTRUCTION_FORM, 'CAMERA_LENS_CONSTRUCTION', CONSTRUCTION_LABEL)
    element(db, cf, 'name', 'INPUT_STRING', mandatory=True)
    element(db, cf, 'elementCount', 'INPUT_NUMBER', rule='constructionElementsValid')
    element(db, cf, 'groupCount', 'INPUT_NUMBER', rule='constructionGroupsValid')
    optional_select(db, cf, 'type', 'allConstructionTypes', 'constructionTypeName')
    select(db, cf, 'typeCertainty')
    element(db, cf, 'designer', 'INPUT_STRING')
    element(db, cf, 'note', 'INPUT_STRING')
    table(db, cf, 'features', FEATURE_COLUMNS, 'construction', CFEATURE_FORM, 'featuresOfConstruction')
    table(db, cf, 'patents', PATENT_COLUMNS, 'construction', CPATENT_FORM, 'patentsOfConstruction')
    g = table(db, cf, 'models', MODELS_COLUMNS, 'construction', None, 'modelsOfConstruction')

    # ── master data forms ──
    tf = new_form(db, root, TYPE_FORM, 'CAMERA_LENS_CONSTRUCTION_TYPE', TYPE_LABEL)
    element(db, tf, 'name', 'INPUT_STRING', mandatory=True)
    optional_select(db, tf, 'parent', 'allConstructionTypes', 'constructionTypeName')
    element(db, tf, 'fromYear', 'YEAR_PICKER', rule='constructionTypeFromYearValid')
    element(db, tf, 'note', 'INPUT_STRING')
    paf = new_form(db, root, PATENT_FORM, 'PATENT', PATENT_LABEL)
    element(db, paf, 'country', 'INPUT_STRING', mandatory=True)
    element(db, paf, 'number', 'INPUT_STRING', mandatory=True)
    for code in ('kindCode', 'rawNumber', 'assignee', 'inventor', 'filedDate', 'grantedDate', 'link', 'note'):
        element(db, paf, code, 'INPUT_STRING')
    fef = new_form(db, root, FEATURE_FORM, 'CAMERA_LENS_FEATURE', FEATURE_LABEL)
    element(db, fef, 'code', 'INPUT_STRING', mandatory=True)
    element(db, fef, 'name', 'INPUT_STRING', mandatory=True)
    element(db, fef, 'note', 'INPUT_STRING')

    # ── the model form: the constructions table after the names ──
    table(db, model_form, 'constructions', MODEL_CONSTRUCTION_COLUMNS, 'model', LINK_FORM, 'constructionsOfModel')
    for code in MODEL_FORM_BEFORE[27:]:
        db.move(mf[code])

    # ── menu: the group Construction after Companies, Lens Features in Master data ──
    gr = db.insert(GROUP, None, root, 'ViewNode')
    db.insert(f'{GROUP}_type', 'GROUP', gr, 'ViewNodeType')
    db.insert(GROUP_LABEL, None, gr, 'ViewNodeLabel')
    groups = {GROUP: gr, 'grpMasterData': views['grpMasterData']}
    for group, code, label, prov, form, cols in LISTS:
        vn = db.insert(code, None, groups[group], 'ViewNode')
        db.insert(f'{code}_type', 'ENTITY_LIST', vn, 'ViewNodeType')
        db.insert(label, None, vn, 'ViewNodeLabel')
        db.insert(prov, None, vn, 'ViewNodeProviderRef')
        db.insert(form, None, vn, 'ViewNodeDataFormRef')
        for c_code, key, header in cols:
            c = db.insert(c_code, None, vn, 'TableColumn')
            db.insert(key, None, c, 'TableColumnKey')
            db.insert(header, None, c, 'TableColumnHeader')
    for code in ('grpSources', 'grpMasterData', 'grpCameras'):
        move_one(db, views[code] if code != 'grpMasterData' else groups['grpMasterData'])

    # ── the result, read back ──
    by_code(db, model_form, 'DataFormElement', MODEL_FORM_AFTER, f'{MODEL_FORM} after')
    by_code(db, root, 'ViewNode', ROOT_VIEWS_AFTER, 'root views after')
    by_code(db, node('ViewNode', GROUP), 'ViewNode', ['constructions', 'constructionTypes', 'patents'], GROUP)
    by_code(db, node('ViewNode', 'grpMasterData'), 'ViewNode', MASTER_BEFORE + ['lensFeatures'], 'grpMasterData')
    by_code(db, cf, 'DataFormElement', ['name', 'elementCount', 'groupCount', 'type', 'typeCertainty', 'designer',
                                        'note', 'features', 'patents', 'models'], CONSTRUCTION_FORM)
    if db.children(g, 'GridDataFormRef'):
        raise Stop(f'{CONSTRUCTION_FORM}.models must be read-only (no row form)')
    left = conn.execute("""SELECT o.code FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                           WHERE o.code IN ('lensModelElementsValid', 'lensModelGroupsValid')""").fetchall()
    if left:
        raise Stop(f'old rule codes still there: {left}')
    named = conn.execute("""SELECT o.id, o.code FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                            WHERE (t.code = 'ExpressionBody' AND (o.code LIKE '%getElements()%'
                                   OR o.code LIKE '%getGroups()%' OR o.code LIKE '%getDesign()%')
                                   AND o.code LIKE '%CameraLensModel%')""").fetchall()
    if named:
        raise Stop(f'expression bodies still read the model counts: {[r[0] for r in named]}')
    refs = conn.execute("""SELECT o.code FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                           WHERE t.code LIKE '%ExpressionRef' OR t.code IN ('EntityProviderRef',
                           'EntityRendererRef', 'ViewNodeProviderRef', 'GridTableColumnRendererRef')""").fetchall()
    used = {r[0] for r in refs}
    unused = [c for c in [x[0] for x in EXPRESSIONS] + [p[0] for p in PROVIDERS] + [r[0] for r in RENDERERS]
              + [r[1] for r in COUNT_RULES] if c not in used]
    if unused:
        raise Stop(f'not referenced: {unused}')

    def codes(parent, type_code='DataFormElement'):
        return ', '.join(c[1] for c in db.children(parent, type_code))

    report += [
        f'inserted {db.inserted} rows, deleted {len(removed)}, moved {len(db.moved)}, ids up to '
        + str(conn.execute('SELECT MAX(id) FROM app_config_object').fetchone()[0]),
        f'{MODEL_FORM}: {codes(model_form)}',
        f'{CONSTRUCTION_FORM}: {codes(cf)}',
        f'root: {codes(root, "ViewNode")}',
        f'{GROUP}: {codes(node("ViewNode", GROUP), "ViewNode")}',
    ]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0056'").fetchone():
        raise Stop('needs V0056')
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
