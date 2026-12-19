#!/usr/bin/env python3
"""V0050 Company relations, brands and builders on the screens (lens model
update, phase B6; 2026-12-18; lenses.md L18.9, L18.19 B6, L18.25; decisions
WM, MB, RK, PB, BR, NH, UN).

  python3 V0050__companies_brands_builders_screens.py <db> [--dry-run]

What V0049 stored becomes visible and editable:

- company form `companyForm`: `note` (TEXTAREA, the rare relation kinds of
  RK / NH) after `closedYear`; the tables names and the camera, lens and
  shutter roles move behind it (Db.move); then the GRID `relations` (the
  relations the company's own record carries: Kind, Other company, From,
  To, Certainty, Note; parent reference `company`), the GRID `relationsTo`
  (the relations other companies name it in: Kind, Company, From, To,
  Certainty, Note; parent reference `otherCompany`), both with the row form
  companyRelationForm, and the GRID `brandOwnerships` (Brand, Kind, From,
  To, Certainty, Note; parent reference `company`, row form
  brandOwnershipForm);
- relation form `companyRelationForm` (COMPANY_RELATION, new): `company`
  and `otherCompany` (ENTITY_SELECT over all companies, mandatory; the
  parent of the table it is opened from is locked; rule
  companyRelationOtherValid: not the company itself), `kind` (SELECT,
  mandatory), `fromYear` / `toYear` (YEAR_PICKER with the year rules of
  V0017), `certainty` (SELECT, mandatory), `note`;
- brand list `brands` "Brands" in the menu group Companies (Name, Note;
  decision UN: B6 fills the brand table) and brand form `brandForm` (BRAND,
  new): `name` (mandatory), `note`, the GRID `ownerships` (Company, Kind,
  From, To, Certainty, Note; parent reference `brand`, row form
  brandOwnershipForm);
- ownership form `brandOwnershipForm` (BRAND_OWNERSHIP, new): `brand`,
  `company` (ENTITY_SELECT, mandatory), `kind` (SELECT OWNER / LICENCE,
  mandatory), years with their rules, `certainty`, `note`;
- model form `lensModelForm`: `soldUnder` (optional ENTITY_SELECT over the
  brands, L18.25) after `company`, the other elements move behind it; the
  GRID `builders` (Company, Text, From, To, Certainty, Note; parent
  reference `model`, row form lensModelBuilderForm) after `names`, before
  `relations` (L18.25 order: ..., names, builders, model relations, market
  prices);
- builder form `lensModelBuilderForm` (CAMERA_LENS_MODEL_BUILDER, new):
  `model` (ENTITY_SELECT, mandatory, locked from the table), `company`
  (optional ENTITY_SELECT, rule modelBuilderCompanyOrTextValid: a company
  or a text), `text`, years with their rules, `certainty`, `note`.

Labels stay element codes (form layout is CW51B). Rows are found by code and
parent, never by id; the script checks the forms and the menu group are as
V0048 left them and none of the new codes exists, else it stops. A real run
is refused when the ledger already holds V0050; the ledger row is written in
the same transaction. The Db helper is a copy of V0019's (ledger checksum,
L18.19).
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0050'
NAME = 'companies_brands_builders_screens'

COMPANY_FORM = 'companyForm'
COMPANY_FORM_BEFORE = ['name', 'fullName', 'foundedYear', 'closedYear', 'names', 'cameraRoles', 'lensRoles',
                       'shutterRoles']
COMPANY_FORM_AFTER = (COMPANY_FORM_BEFORE[:4] + ['note'] + COMPANY_FORM_BEFORE[4:]
                      + ['relations', 'relationsTo', 'brandOwnerships'])
MODEL_FORM = 'lensModelForm'
MODEL_FORM_BEFORE = ['producer', 'company', 'name', 'kind', 'summary', 'description', 'fromEarliest', 'fromLatest',
                     'fromCirca', 'toEarliest', 'toLatest', 'toOngoing', 'datingCertainty', 'datingReason',
                     'elements', 'groups', 'design', 'format', 'imageCircleMm', 'note', 'milestone',
                     'milestoneReason', 'versions', 'lenses', 'names', 'relations', 'marketPrices']
MODEL_FORM_AFTER = (MODEL_FORM_BEFORE[:2] + ['soldUnder'] + MODEL_FORM_BEFORE[2:25] + ['builders']
                    + MODEL_FORM_BEFORE[25:])
GROUP = 'grpCompanies'
GROUP_BEFORE = ['companies', 'cameraProducers']

RELATION_FORM, RELATION_LABEL = 'companyRelationForm', 'Company Relation'
BRAND_FORM, BRAND_LABEL = 'brandForm', 'Brand'
OWNERSHIP_FORM, OWNERSHIP_LABEL = 'brandOwnershipForm', 'Brand Ownership'
BUILDER_FORM, BUILDER_LABEL = 'lensModelBuilderForm', 'Lens Model Builder'
VIEW, VIEW_LABEL = 'brands', 'Brands'
OTHER_RULE, BUILDER_RULE = 'companyRelationOtherValid', 'modelBuilderCompanyOrTextValid'

PROVIDERS = [  # (code, entity, sort fields)
    ('relationsOfCompany', 'COMPANY_RELATION', ['fromYear', 'kind']),
    ('relationsToCompany', 'COMPANY_RELATION', ['fromYear', 'kind']),
    ('brandsByName', 'BRAND', ['name']),
    ('ownershipsOfBrand', 'BRAND_OWNERSHIP', ['fromYear']),
    ('ownershipsOfCompany', 'BRAND_OWNERSHIP', ['fromYear']),
    ('buildersOfModel', 'CAMERA_LENS_MODEL_BUILDER', ['fromYear']),
]
RENDERERS = [  # (code, entity, template, search fields, sort fields)
    ('brandName', 'BRAND', '{{name}}', ['name'], ['name']),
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







def other_body():
    return '\n'.join([
        'private String message;',
        '',
        '@Override',
        'public void execute() {',
        '    CompanyRelation r = (CompanyRelation) getInjectionContext().getEditorEntity();',
        '    if (r == null || r.getCompany() == null || r.getOtherCompany() == null) { setResult(true); return; }',
        '    if (r.getCompany().getId() != null && r.getCompany().getId().equals(r.getOtherCompany().getId())) {',
        '        message = "A company cannot be related to itself.";',
        '        setResult(false);',
        '        return;',
        '    }',
        '    setResult(true);',
        '}',
        '',
        '@Override',
        'public String getMessage() { return message; }'])


def builder_body():
    return '\n'.join([
        'private String message;',
        '',
        '@Override',
        'public void execute() {',
        '    CameraLensModelBuilder r = (CameraLensModelBuilder) getInjectionContext().getEditorEntity();',
        '    if (r == null) { setResult(true); return; }',
        '    if (r.getCompany() == null && (r.getText() == null || r.getText().trim().isEmpty())) {',
        '        message = "Choose the company, or write who built it as text.";',
        '        setResult(false);',
        '        return;',
        '    }',
        '    setResult(true);',
        '}',
        '',
        '@Override',
        'public String getMessage() { return message; }'])


SUFFIX = ' (validity rule, lens model update B6)'


def year_rules(prefix, entity, form):
    return [
        (f'{prefix}FromYearValid', 'INJECTABLE_CLASS', year_body(entity, 'getFromYear'),
         f'{form}.fromYear: empty, or {FIRST_YEAR} .. next year' + SUFFIX),
        (f'{prefix}ToYearValid', 'INJECTABLE_CLASS', year_body(entity, 'getToYear', [('fromYear', 'getFromYear')]),
         f'{form}.toYear: empty, or {FIRST_YEAR} .. next year, and not before fromYear' + SUFFIX),
    ]


# (code, expression type, body, description)
EXPRESSIONS = (year_rules('companyRelation', 'CompanyRelation', RELATION_FORM)
               + [(OTHER_RULE, 'INJECTABLE_CLASS', other_body(),
                   f'{RELATION_FORM}.otherCompany: not the company itself' + SUFFIX)]
               + year_rules('brandOwnership', 'BrandOwnership', OWNERSHIP_FORM)
               + year_rules('modelBuilder', 'CameraLensModelBuilder', BUILDER_FORM)
               + [(BUILDER_RULE, 'INJECTABLE_CLASS', builder_body(),
                   f'{BUILDER_FORM}.company: a company or a text' + SUFFIX)])

RELATION_COLUMNS = [  # (code, key, header, renderer)
    ('col_kind', 'kind', 'Kind', None),
    ('col_other', 'otherCompany.name', 'Other company', None),
    ('col_from', 'fromYear', 'From', None),
    ('col_to', 'toYear', 'To', None),
    ('col_certainty', 'certainty', 'Certainty', None),
    ('col_note', 'note', 'Note', None),
]
RELATION_TO_COLUMNS = [('col_kind', 'kind', 'Kind', None), ('col_company', 'company.name', 'Company', None)] \
    + RELATION_COLUMNS[2:]
OWNERSHIP_COLUMNS = [
    ('col_company', 'company.name', 'Company', None),
    ('col_kind', 'kind', 'Kind', None),
    ('col_from', 'fromYear', 'From', None),
    ('col_to', 'toYear', 'To', None),
    ('col_certainty', 'certainty', 'Certainty', None),
    ('col_note', 'note', 'Note', None),
]
COMPANY_OWNERSHIP_COLUMNS = [('col_brand', 'brand.name', 'Brand', None)] + OWNERSHIP_COLUMNS[1:]
BUILDER_COLUMNS = [
    ('col_company', 'company.name', 'Company', None),
    ('col_text', 'text', 'Text', None),
    ('col_from', 'fromYear', 'From', None),
    ('col_to', 'toYear', 'To', None),
    ('col_certainty', 'certainty', 'Certainty', None),
    ('col_note', 'note', 'Note', None),
]
LIST_COLUMNS = [('col_name', 'name', 'Name'), ('col_note', 'note', 'Note')]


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
    new = ([('DataForm', c) for c in (RELATION_FORM, BRAND_FORM, OWNERSHIP_FORM, BUILDER_FORM)]
           + [('ViewNode', VIEW)]
           + [('EntityProvider', p[0]) for p in PROVIDERS]
           + [('EntityRenderer', r[0]) for r in RENDERERS]
           + [('Expression', x[0]) for x in EXPRESSIONS])
    for type_code, code in new:
        if exists(type_code, code):
            raise Stop(f'{type_code} {code} exists already')
    for type_code, code in EXISTING:
        if not exists(type_code, code):
            raise Stop(f'{type_code} {code} is missing')
    company_form = node('DataForm', COMPANY_FORM)
    co = by_code(db, company_form, 'DataFormElement', COMPANY_FORM_BEFORE, COMPANY_FORM)
    if child_value(db, company_form, 'DataFormEntityType') != 'PHOTO_EQUIPMENT_COMPANY':
        raise Stop(f'{COMPANY_FORM}: entity is not PHOTO_EQUIPMENT_COMPANY')
    model_form = node('DataForm', MODEL_FORM)
    mo = by_code(db, model_form, 'DataFormElement', MODEL_FORM_BEFORE, MODEL_FORM)
    if child_value(db, model_form, 'DataFormEntityType') != 'CAMERA_LENS_MODEL':
        raise Stop(f'{MODEL_FORM}: entity is not CAMERA_LENS_MODEL')
    group = node('ViewNode', GROUP)
    by_code(db, group, 'ViewNode', GROUP_BEFORE, GROUP)
    counts = tuple(conn.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]
                   for t in ('company_relation', 'brand', 'brand_ownership', 'camera_lens_model_builder'))
    if counts != (312, 1, 3, 321):
        raise Stop(f'expected 312 relations, 1 brand, 3 ownerships and 321 builders (V0049), found {counts}')

    # ── expressions, providers and renderers (under the root) ──
    for code, expr_type, body, description in EXPRESSIONS:
        expression(db, root, code, expr_type, body, description)
    for code, entity, sorts in PROVIDERS:
        provider(db, root, code, entity, sorts)
    for code, entity, template, search, sorts in RENDERERS:
        renderer(db, root, code, entity, template, search, sorts)

    # ── the relation form ──
    rf = new_form(db, root, RELATION_FORM, 'COMPANY_RELATION', RELATION_LABEL)
    entity_select(db, rf, 'company', 'allCompanies', 'companyName')
    select(db, rf, 'kind')
    oc = entity_select(db, rf, 'otherCompany', 'allCompanies', 'companyName')
    v = db.insert('otherCompany_validity', None, oc, 'ValidityRule')
    db.insert(OTHER_RULE, None, v, 'ValidityExpressionRef')
    years(db, rf, 'companyRelationFromYearValid', 'companyRelationToYearValid')
    select(db, rf, 'certainty')
    element(db, rf, 'note', 'INPUT_STRING')

    # ── the ownership form ──
    of = new_form(db, root, OWNERSHIP_FORM, 'BRAND_OWNERSHIP', OWNERSHIP_LABEL)
    entity_select(db, of, 'brand', 'brandsByName', 'brandName')
    entity_select(db, of, 'company', 'allCompanies', 'companyName')
    select(db, of, 'kind')
    years(db, of, 'brandOwnershipFromYearValid', 'brandOwnershipToYearValid')
    select(db, of, 'certainty')
    element(db, of, 'note', 'INPUT_STRING')

    # ── the brand form and the Brands list (UN) ──
    bf = new_form(db, root, BRAND_FORM, 'BRAND', BRAND_LABEL)
    element(db, bf, 'name', 'INPUT_STRING', mandatory=True)
    element(db, bf, 'note', 'INPUT_STRING')
    table(db, bf, 'ownerships', OWNERSHIP_COLUMNS, 'brand', OWNERSHIP_FORM, 'ownershipsOfBrand')
    v = db.insert(VIEW, None, group, 'ViewNode')
    db.insert(f'{VIEW}_type', 'ENTITY_LIST', v, 'ViewNodeType')
    db.insert(VIEW_LABEL, None, v, 'ViewNodeLabel')
    db.insert('brandsByName', None, v, 'ViewNodeProviderRef')
    db.insert(BRAND_FORM, None, v, 'ViewNodeDataFormRef')
    for c_code, key, header in LIST_COLUMNS:
        c = db.insert(c_code, None, v, 'TableColumn')
        db.insert(key, None, c, 'TableColumnKey')
        db.insert(header, None, c, 'TableColumnHeader')

    # ── the builder form ──
    uf = new_form(db, root, BUILDER_FORM, 'CAMERA_LENS_MODEL_BUILDER', BUILDER_LABEL)
    entity_select(db, uf, 'model', 'allLensModels', 'lensModelCaption')
    bc = optional_select(db, uf, 'company', 'allCompanies', 'companyName')
    v = db.insert('company_validity', None, bc, 'ValidityRule')
    db.insert(BUILDER_RULE, None, v, 'ValidityExpressionRef')
    element(db, uf, 'text', 'INPUT_STRING')
    years(db, uf, 'modelBuilderFromYearValid', 'modelBuilderToYearValid')
    select(db, uf, 'certainty')
    element(db, uf, 'note', 'INPUT_STRING')

    # ── the company form ──
    element(db, company_form, 'note', 'TEXTAREA')
    for code in COMPANY_FORM_BEFORE[4:]:
        db.move(co[code])
    table(db, company_form, 'relations', RELATION_COLUMNS, 'company', RELATION_FORM, 'relationsOfCompany')
    table(db, company_form, 'relationsTo', RELATION_TO_COLUMNS, 'otherCompany', RELATION_FORM, 'relationsToCompany')
    table(db, company_form, 'brandOwnerships', COMPANY_OWNERSHIP_COLUMNS, 'company', OWNERSHIP_FORM,
          'ownershipsOfCompany')

    # ── the model form ──
    optional_select(db, model_form, 'soldUnder', 'brandsByName', 'brandName')
    for code in MODEL_FORM_BEFORE[2:25]:
        db.move(mo[code])
    table(db, model_form, 'builders', BUILDER_COLUMNS, 'model', BUILDER_FORM, 'buildersOfModel')
    for code in MODEL_FORM_BEFORE[25:]:
        db.move(mo[code])

    # ── the result, read back ──
    by_code(db, company_form, 'DataFormElement', COMPANY_FORM_AFTER, f'{COMPANY_FORM} after')
    by_code(db, model_form, 'DataFormElement', MODEL_FORM_AFTER, f'{MODEL_FORM} after')
    by_code(db, group, 'ViewNode', GROUP_BEFORE + [VIEW], f'{GROUP} after')
    by_code(db, rf, 'DataFormElement', ['company', 'kind', 'otherCompany', 'fromYear', 'toYear', 'certainty', 'note'],
            RELATION_FORM)
    by_code(db, of, 'DataFormElement', ['brand', 'company', 'kind', 'fromYear', 'toYear', 'certainty', 'note'],
            OWNERSHIP_FORM)
    by_code(db, bf, 'DataFormElement', ['name', 'note', 'ownerships'], BRAND_FORM)
    by_code(db, uf, 'DataFormElement', ['model', 'company', 'text', 'fromYear', 'toYear', 'certainty', 'note'],
            BUILDER_FORM)
    refs = conn.execute("""SELECT o.code FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                           WHERE t.code LIKE '%ExpressionRef' OR t.code IN ('EntityProviderRef',
                           'EntityRendererRef', 'ViewNodeProviderRef')""").fetchall()
    used = {r[0] for r in refs}
    unused = [c for c in [x[0] for x in EXPRESSIONS] + [p[0] for p in PROVIDERS] + [r[0] for r in RENDERERS]
              if c not in used]
    if unused:
        raise Stop(f'not referenced: {unused}')

    def codes(parent, type_code='DataFormElement'):
        return ', '.join(c[1] for c in db.children(parent, type_code))

    report += [
        f'inserted {db.inserted} rows, moved {len(db.moved)}, ids up to '
        + str(conn.execute('SELECT MAX(id) FROM app_config_object').fetchone()[0]),
        f'{COMPANY_FORM}: {codes(company_form)}',
        f'{MODEL_FORM}: {codes(model_form)}',
        f'{GROUP}: {codes(group, "ViewNode")}',
    ]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0049'").fetchone():
        raise Stop('needs V0049')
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
