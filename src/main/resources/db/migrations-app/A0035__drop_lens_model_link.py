#!/usr/bin/env python3
"""V0035 Contract: the lens loses its model link (lens model update, phase
A3c-2; 2026-12-17; lenses.md L18.19; decisions LV, IL, VS; reviews 8, 10
and 11 F8).

  python3 V0035__drop_lens_model_link.py <db> [--dry-run]

Since V0030 every lens has a version of its own model; now the second step
of LV: the stored paths read lens -> version -> model and the column
camera_lens.model_id goes.

Configuration (rows found by code and parent, never by id):

- `lensForm`: the element `model` becomes read-only text
  (INPUT_STRING, binding version.model.name, reloads on version; no
  provider, renderer or Mandatory). The read-only relay `company` reads
  version.model.producer.company.name and reloads on version and focalKind
  (it reloaded on model before). `version` no longer reloads on model and
  loses its validity rule lensVersionOfModel (the expression is deleted:
  the lens has no model of its own to compare); its filter
  lensVersionFilter now offers the versions of the model of the lens's
  version (none without a version). A new lens comes only from a version's
  lens table, where the version is the locked parent (VS).
- `lensVersionForm`: a new GRID `lenses` at the end (parent reference
  version, row form lensForm, "+" allowed; columns Mount, Generation,
  Focal from, Focal to, From, To, Certainty): lenses are added and edited
  here (IL, UE).
- `lensModelForm`: the GRID `lenses` becomes a read-only overview (IL):
  parent reference version.model (a dotted reference, allowed only without
  "+", gridElement.md G9.6), no row form; its provider lensesOfModel stays.
- list `lenses`: no "+" (ViewNodeAllowAdd false, VS); its column keys
  model.producer.company.name, model.name, model.kind, model.fromEarliest,
  model.note read version.model.*; the provider lensesByProducer sorts by
  version.model.producer.company.name and version.model.name.
- renderer `lensCaption`: template, search and sort field read
  version.model.name.

The script checks the state V0031 / V0033 left and asserts afterwards that
no stored configuration on a lens names the model link (bindings, reloads,
column keys, sort and search fields, templates, grid parent references and
columns, expression bodies calling getModel() on a CameraLens).

Data: before, the frozen state (7,789 models, 7,789 versions, 11,296
lenses, every lens on a version of its own model, so nothing is lost);
then DROP INDEX idx_camera_lens_model (DROP COLUMN fails while an index
holds the column, review 8) and DROP COLUMN model_id; after, the column
and index are gone, every lens still has a version, the lens count per
model (through the version) is the same as before, foreign key and
integrity checks clean.

A real run is refused when the ledger already holds V0035; the ledger row
is written in the same transaction. The Db helper is a copy of V0019's
(ledger checksum, L18.19). Undo only by the `_pre_V0035` backups
(L18.19, rollback).
"""
import hashlib
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0035'
NAME = 'drop_lens_model_link'

MODELS = 7789
VERSIONS = 7789
LENSES = 11296
LENS_COLUMNS_AFTER = 16  # 17 with model_id (the generated focal_key counts as a column)

LENS_FORM = 'lensForm'
LENS_FORM_ELEMENTS = ['model', 'company', 'version', 'mount', 'generation', 'focalKind', 'focalFrom', 'focalTo',
                      'apertureFrom', 'apertureTo', 'applicationArea', 'fromYear', 'toYear', 'mountCertainty']
VERSION_FORM = 'lensVersionForm'
VERSION_FORM_BEFORE = ['model', 'name', 'fromEarliest', 'fromLatest', 'fromCirca', 'toEarliest', 'toLatest',
                       'toOngoing', 'datingCertainty', 'datingReason', 'note']
MODEL_FORM = 'lensModelForm'
LENSES_VIEW = 'lenses'
LENSES_COLUMNS = ['col_producer', 'col_lens', 'col_mount', 'col_applicationArea', 'col_focalKind',
                  'col_focalFrom', 'col_focalTo', 'col_apertureFrom', 'col_apertureTo', 'col_kind',
                  'col_fromEarliest', 'col_note']
# column: (key before, key after)
LENSES_KEYS = {
    'col_producer': ('model.producer.company.name', 'version.model.producer.company.name'),
    'col_lens': ('model.name', 'version.model.name'),
    'col_kind': ('model.kind', 'version.model.kind'),
    'col_fromEarliest': ('model.fromEarliest', 'version.model.fromEarliest'),
    'col_note': ('model.note', 'version.model.note'),
}
LENSES_PROVIDER = 'lensesByProducer'
PROVIDER_SORTS = {
    'sortByProducer': ('model.producer.company.name', 'version.model.producer.company.name'),
    'sortByModel': ('model.name', 'version.model.name'),
    'sortByMount': ('mount.name', 'mount.name'),
}
LENS_CAPTION = 'lensCaption'
CAPTION_BEFORE = '{{#model}}{{model.name}}{{/model}}{{#mount}} ({{mount.name}}){{/mount}}'
CAPTION_AFTER = '{{#version}}{{version.model.name}}{{/version}}{{#mount}} ({{mount.name}}){{/mount}}'

VERSION_FILTER = 'lensVersionFilter'
VERSION_FILTER_BODY = '''@Override
public void execute() {
    CameraLens l = (CameraLens) getInjectionContext().getEditorEntity();
    if (l == null || l.getVersion() == null || l.getVersion().getModel() == null
            || l.getVersion().getModel().getId() == null) {
        setResult(isNull("id"));
        return;
    }
    setResult(comparison("model.id", FilterOperator.EQUALS, l.getVersion().getModel().getId()));
}'''
VERSION_FILTER_DESCRIPTION = ("lensForm.version: the versions of the model of the lens's version, none without a "
                              "version (filter, lens model update A3c-2; by the lens's own model in A3a-2)")
VERSION_RULE = 'lensVersionOfModel'

# new GRID on the version form: (code, key, header, renderer)
VERSION_LENS_COLUMNS = [
    ('col_mount', 'mount', 'Mount', 'lensMountCaption'),
    ('col_generation', 'generation', 'Generation', 'lensGenerationCaption'),
    ('col_focalFrom', 'focalMin', 'Focal from', None),
    ('col_focalTo', 'focalMax', 'Focal to', None),
    ('col_from', 'fromYear', 'From', None),
    ('col_to', 'toYear', 'To', None),
    ('col_certainty', 'mountCertainty', 'Certainty', None),
]


class Stop(Exception):
    pass


def expect(what, got, want):
    if got != want:
        raise Stop(f'{what}: expected {want}, found {got}')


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

    def delete(self, root):
        ids = self.subtree(root)
        self.conn.executemany('DELETE FROM app_config_object WHERE id = ?', [(i,) for i in ids])
        return ids


def by_code(db, parent, type_code, expected, what):
    rows = db.children(parent, type_code)
    codes = [r[1] for r in rows]
    if codes != expected:
        raise Stop(f'{what}: expected {expected}, found {codes}')
    return {r[1]: r[0] for r in rows}


def child_value(db, parent, type_code):
    rows = db.children(parent, type_code)
    return rows[0][2] or rows[0][1] if len(rows) == 1 else None


def child_codes(db, parent, type_code):
    return [r[1] for r in db.children(parent, type_code)]


def child_id(db, parent, type_code, what):
    rows = db.children(parent, type_code)
    if len(rows) != 1:
        raise Stop(f'{what}: expected one {type_code}, found {len(rows)}')
    return rows[0][0]


def set_code(db, row, code):
    db.conn.execute('UPDATE app_config_object SET code = ? WHERE id = ?', (code, row))


# ── configuration ───────────────────────────────────────────────────

def migrate_config(db, report):
    conn = db.conn

    def of_type(type_code, code):
        return [r[0] for r in conn.execute("""SELECT o.id FROM app_config_object o
                   JOIN app_config_type t ON t.id = o.type_id WHERE t.code = ? AND o.code = ?""",
                                           (type_code, code))]

    def single(type_code, code):
        rows = of_type(type_code, code)
        if len(rows) != 1:
            raise Stop(f'{type_code} {code}: expected one, found {len(rows)}')
        return rows[0]

    def refs(code):
        return [r[0] for r in conn.execute("""SELECT o.id FROM app_config_object o
                   JOIN app_config_type t ON t.id = o.type_id
                   WHERE t.code LIKE '%ExpressionRef' AND o.code = ? ORDER BY o.id""", (code,))]

    lens_form, version_form, model_form = (single('DataForm', c) for c in (LENS_FORM, VERSION_FORM, MODEL_FORM))
    for form, entity in ((lens_form, 'CAMERA_LENS'), (version_form, 'CAMERA_LENS_VERSION'),
                         (model_form, 'CAMERA_LENS_MODEL')):
        expect(f'entity of form {form}', child_value(db, form, 'DataFormEntityType'), entity)

    # ── the state before: as V0031 / V0033 left it ──
    lel = by_code(db, lens_form, 'DataFormElement', LENS_FORM_ELEMENTS, LENS_FORM)
    model_el, company_el, version_el = lel['model'], lel['company'], lel['version']
    expect('lensForm.model type', child_value(db, model_el, 'DataFormElementType'), 'ENTITY_SELECT')
    expect('lensForm.model binding', child_value(db, model_el, 'DataBinding'), 'model')
    expect('lensForm.model provider', child_value(db, model_el, 'EntityProviderRef'), 'allLensModels')
    expect('lensForm.model renderer', child_value(db, model_el, 'EntityRendererRef'), 'lensModelCaption')
    expect('lensForm.model mandatory', child_value(db, model_el, 'Mandatory'), 'true')
    expect('lensForm.model editable', child_value(db, model_el, 'Editable'), 'true')
    expect('lensForm.company binding', child_value(db, company_el, 'DataBinding'), 'model.producer.company.name')
    expect('lensForm.company reloads', child_codes(db, company_el, 'ReloadOnChangeOf'), ['model', 'focalKind'])
    expect('lensForm.version binding', child_value(db, version_el, 'DataBinding'), 'version')
    expect('lensForm.version provider', child_value(db, version_el, 'EntityProviderRef'), 'versionsForLens')
    expect('lensForm.version reloads', child_codes(db, version_el, 'ReloadOnChangeOf'), ['model'])
    rules = db.children(version_el, 'ValidityRule')
    expect('lensForm.version validity rules', len(rules), 1)
    expect('lensForm.version rule', child_value(db, rules[0][0], 'ValidityExpressionRef'), VERSION_RULE)
    expect(f'references of {VERSION_RULE}', len(refs(VERSION_RULE)), 1)
    rule_expr = single('Expression', VERSION_RULE)
    filter_expr = single('Expression', VERSION_FILTER)
    expect(f'references of {VERSION_FILTER}', len(of_type('FilterInjectableRef', VERSION_FILTER)), 1)
    if 'l.getModel()' not in (conn.execute('SELECT code FROM app_config_object WHERE id = ?',
                                           (child_id(db, filter_expr, 'ExpressionBody', VERSION_FILTER),))
                              .fetchone()[0] or ''):
        raise Stop(f'{VERSION_FILTER}: body is not the A3a-2 one')

    by_code(db, version_form, 'DataFormElement', VERSION_FORM_BEFORE, VERSION_FORM)
    model_grid = {r[1]: r[0] for r in db.children(model_form, 'DataFormElement')}.get('lenses')
    if model_grid is None:
        raise Stop('lensModelForm has no element lenses')
    expect('lensModelForm.lenses type', child_value(db, model_grid, 'DataFormElementType'), 'GRID')
    expect('lensModelForm.lenses parent reference', child_value(db, model_grid, 'ParentReference'), 'model')
    expect('lensModelForm.lenses row form', child_value(db, model_grid, 'GridDataFormRef'), LENS_FORM)
    expect('lensModelForm.lenses provider', child_value(db, model_grid, 'EntityProviderRef'), 'lensesOfModel')

    lenses_view = single('ViewNode', LENSES_VIEW)
    expect('lenses list form', child_value(db, lenses_view, 'ViewNodeDataFormRef'), LENS_FORM)
    expect('lenses list allow add', db.children(lenses_view, 'ViewNodeAllowAdd'), [])
    lcol = by_code(db, lenses_view, 'TableColumn', LENSES_COLUMNS, f'view {LENSES_VIEW} columns')
    for code, (before, _) in LENSES_KEYS.items():
        expect(f'{LENSES_VIEW}.{code} key', child_value(db, lcol[code], 'TableColumnKey'), before)
    provider = single('EntityProvider', LENSES_PROVIDER)
    sorts = by_code(db, provider, 'SortField', list(PROVIDER_SORTS), LENSES_PROVIDER)
    for code, (before, _) in PROVIDER_SORTS.items():
        expect(f'{LENSES_PROVIDER}.{code}', child_value(db, sorts[code], 'SortFieldField'), before)
    caption = single('EntityRenderer', LENS_CAPTION)
    expect(f'{LENS_CAPTION} template', child_value(db, caption, 'EntityRendererTemplate'), CAPTION_BEFORE)
    expect(f'{LENS_CAPTION} search fields', child_codes(db, caption, 'EntityRendererSearchField'),
           ['model.name', 'mount.name'])
    csorts = db.children(caption, 'EntityRendererSortField')
    expect(f'{LENS_CAPTION} sort fields', [child_value(db, s[0], 'EntityRendererSortFieldField') for s in csorts],
           ['model.name', 'mount.name'])
    if of_type('DataFormElement', 'lenses') != [model_grid]:
        raise Stop('a DataFormElement lenses exists outside lensModelForm')

    removed = []

    # ── lensForm.model: read-only text through the version ──
    conn.execute('UPDATE app_config_object SET enum_value = ? WHERE id = ?',
                 ('INPUT_STRING', child_id(db, model_el, 'DataFormElementType', 'model')))
    set_code(db, child_id(db, model_el, 'DataBinding', 'model'), 'version.model.name')
    set_code(db, child_id(db, model_el, 'Editable', 'model'), 'false')
    for type_code in ('EntityProviderRef', 'EntityRendererRef', 'Mandatory'):
        removed += db.delete(child_id(db, model_el, type_code, 'model'))
    db.insert('version', None, model_el, 'ReloadOnChangeOf')

    # ── lensForm.company: the relay through the version ──
    set_code(db, child_id(db, company_el, 'DataBinding', 'company'), 'version.model.producer.company.name')
    for rid, rcode, _, _ in db.children(company_el, 'ReloadOnChangeOf'):
        if rcode == 'model':
            set_code(db, rid, 'version')

    # ── lensForm.version: no reload on model, no "version of the model" rule, filter by the version's model ──
    removed += db.delete(child_id(db, version_el, 'ReloadOnChangeOf', 'version'))
    removed += db.delete(rules[0][0])
    removed += db.delete(rule_expr)
    set_code(db, child_id(db, filter_expr, 'ExpressionBody', VERSION_FILTER), VERSION_FILTER_BODY)
    set_code(db, child_id(db, filter_expr, 'ExpressionDescription', VERSION_FILTER), VERSION_FILTER_DESCRIPTION)

    # ── lensVersionForm: the lens table (IL, UE, VS) ──
    grid = db.insert('lenses', None, version_form, 'DataFormElement')
    db.insert('GRID', 'GRID', grid, 'DataFormElementType')
    db.insert('true', None, grid, 'Editable')
    db.insert('version', None, grid, 'ParentReference')
    db.insert(LENS_FORM, None, grid, 'GridDataFormRef')
    for code, key, header, renderer in VERSION_LENS_COLUMNS:
        c = db.insert(code, None, grid, 'GridTableColumn')
        db.insert(key, None, c, 'GridTableColumnKey')
        db.insert(header, None, c, 'GridTableColumnHeader')
        if renderer:
            if len(of_type('EntityRenderer', renderer)) != 1:
                raise Stop(f'renderer {renderer} missing')
            db.insert(renderer, None, c, 'GridTableColumnRendererRef')

    # ── lensModelForm.lenses: read-only overview through version.model ──
    set_code(db, child_id(db, model_grid, 'ParentReference', 'lensModelForm.lenses'), 'version.model')
    removed += db.delete(child_id(db, model_grid, 'GridDataFormRef', 'lensModelForm.lenses'))

    # ── list lenses: no "+", keys through the version; its provider's sorts ──
    db.insert('false', None, lenses_view, 'ViewNodeAllowAdd')
    for code, (_, after) in LENSES_KEYS.items():
        set_code(db, child_id(db, lcol[code], 'TableColumnKey', code), after)
    for code, (before, after) in PROVIDER_SORTS.items():
        if before != after:
            set_code(db, child_id(db, sorts[code], 'SortFieldField', code), after)

    # ── lensCaption ──
    set_code(db, child_id(db, caption, 'EntityRendererTemplate', LENS_CAPTION), CAPTION_AFTER)
    for rid, rcode, _, _ in db.children(caption, 'EntityRendererSearchField'):
        if rcode == 'model.name':
            set_code(db, rid, 'version.model.name')
    for s in csorts:
        f = child_id(db, s[0], 'EntityRendererSortFieldField', LENS_CAPTION)
        if conn.execute('SELECT code FROM app_config_object WHERE id = ?', (f,)).fetchone()[0] == 'model.name':
            set_code(db, f, 'version.model.name')

    # ── the result, read back ──
    by_code(db, lens_form, 'DataFormElement', LENS_FORM_ELEMENTS, f'{LENS_FORM} after')
    expect('lensForm.model after', (child_value(db, model_el, 'DataFormElementType'),
                                     child_value(db, model_el, 'DataBinding'), child_value(db, model_el, 'Editable'),
                                     child_codes(db, model_el, 'ReloadOnChangeOf')),
           ('INPUT_STRING', 'version.model.name', 'false', ['version']))
    expect('lensForm.company reloads after', child_codes(db, company_el, 'ReloadOnChangeOf'),
           ['version', 'focalKind'])
    expect('lensForm.version after', (child_codes(db, version_el, 'ReloadOnChangeOf'),
                                       db.children(version_el, 'ValidityRule')), ([], []))
    by_code(db, version_form, 'DataFormElement', VERSION_FORM_BEFORE + ['lenses'], f'{VERSION_FORM} after')
    expect('lensModelForm.lenses after', (child_value(db, model_grid, 'ParentReference'),
                                           db.children(model_grid, 'GridDataFormRef')), ('version.model', []))
    leftovers = model_link_leftovers(db)
    if leftovers:
        raise Stop('a lens path still names the model link: ' + '; '.join(leftovers))

    report += [
        f'removed {len(removed)} rows: ' + ', '.join(str(i) for i in removed),
        f'inserted {db.inserted} rows, ids up to '
        + str(conn.execute('SELECT MAX(id) FROM app_config_object').fetchone()[0]),
        f'{LENS_FORM}.model: read-only version.model.name; company: version.model.producer.company.name; '
        f'version: filter by the version\'s model, rule {VERSION_RULE} deleted',
        f'{VERSION_FORM}: GRID lenses (' + ', '.join(c[2] for c in VERSION_LENS_COLUMNS) + ')',
        f'{MODEL_FORM}.lenses: parent reference version.model, no row form (read-only)',
        f'{LENSES_VIEW}: no "+"; ' + ', '.join(a for _, a in LENSES_KEYS.values()),
        f'{LENSES_PROVIDER}, {LENS_CAPTION}: version.model.*',
        'no stored configuration on a lens names the model link',
    ]


def model_link_leftovers(db):
    """Config rows on a lens (form, list, provider, renderer, grid rows,
    expression) whose path still starts at the lens's model."""
    conn = db.conn
    out = []

    def entity_of(parent, type_code):
        return child_value(db, parent, type_code)

    def starts_at_model(path):
        return path == 'model' or (path or '').startswith('model.')

    forms = {r[1]: r[0] for r in conn.execute(
        """SELECT f.id, f.code FROM app_config_object f JOIN app_config_type t ON t.id = f.type_id
           WHERE t.code = 'DataForm'""")}
    lens_forms = {c: i for c, i in forms.items() if entity_of(i, 'DataFormEntityType') == 'CAMERA_LENS'}
    for code, fid in lens_forms.items():
        for e in db.children(fid, 'DataFormElement'):
            for t in ('DataBinding', 'ReloadOnChangeOf'):
                for v in child_codes(db, e[0], t):
                    if starts_at_model(v):
                        out.append(f'{code}.{e[1]} {t} {v}')
    # grids whose rows are lenses (row form or provider on CAMERA_LENS)
    providers = {r[1]: r[0] for r in conn.execute(
        """SELECT p.id, p.code FROM app_config_object p JOIN app_config_type t ON t.id = p.type_id
           WHERE t.code = 'EntityProvider'""")}
    lens_providers = {c: i for c, i in providers.items()
                      if entity_of(i, 'EntityProviderEntityType') == 'CAMERA_LENS'}
    for (gid,) in conn.execute("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                                  WHERE t.code = 'DataFormElementType' AND o.enum_value = 'GRID'"""):
        grid = conn.execute('SELECT parent_object_id FROM app_config_object WHERE id = ?', (gid,)).fetchone()[0]
        if child_value(db, grid, 'GridDataFormRef') in lens_forms \
                or child_value(db, grid, 'EntityProviderRef') in lens_providers:
            for v in child_codes(db, grid, 'ParentReference'):
                if starts_at_model(v):
                    out.append(f'grid {grid} parent reference {v}')
            for c in db.children(grid, 'GridTableColumn'):
                for v in child_codes(db, c[0], 'GridTableColumnKey'):
                    if starts_at_model(v):
                        out.append(f'grid {grid} column {c[1]} key {v}')
    for code, pid in lens_providers.items():
        for s in db.children(pid, 'SortField'):
            for v in child_codes(db, s[0], 'SortFieldField'):
                if starts_at_model(v):
                    out.append(f'provider {code} sort {v}')
    for (vid,) in conn.execute("""SELECT r.parent_object_id FROM app_config_object r
                                  JOIN app_config_type t ON t.id = r.type_id
                                  WHERE t.code = 'ViewNodeDataFormRef'"""):
        if child_value(db, vid, 'ViewNodeDataFormRef') in lens_forms \
                or child_value(db, vid, 'ViewNodeProviderRef') in lens_providers:
            for c in db.children(vid, 'TableColumn'):
                for v in child_codes(db, c[0], 'TableColumnKey'):
                    if starts_at_model(v):
                        out.append(f'view {vid} column {c[1]} key {v}')
    for (rid,) in conn.execute("""SELECT r.parent_object_id FROM app_config_object r
                                  JOIN app_config_type t ON t.id = r.type_id
                                  WHERE t.code = 'EntityRendererEntityType' AND r.enum_value = 'CAMERA_LENS'"""):
        for v in child_codes(db, rid, 'EntityRendererTemplate'):
            if re.search(r'\{\{[#^/]?model[.}]', v or ''):
                out.append(f'renderer {rid} template {v}')
        for v in child_codes(db, rid, 'EntityRendererSearchField'):
            if starts_at_model(v):
                out.append(f'renderer {rid} search {v}')
        for s in db.children(rid, 'EntityRendererSortField'):
            for v in child_codes(db, s[0], 'EntityRendererSortFieldField'):
                if starts_at_model(v):
                    out.append(f'renderer {rid} sort {v}')
    for oid, body in conn.execute("""SELECT o.id, o.code FROM app_config_object o
                                     JOIN app_config_type t ON t.id = o.type_id WHERE t.code = 'ExpressionBody'"""):
        for var in re.findall(r'\bCameraLens\s+(\w+)\s*=', body or ''):
            if re.search(r'\b' + var + r'\s*\.\s*(getModel|setModel)\s*\(', body):
                out.append(f'ExpressionBody {oid} calls {var}.getModel() on a CameraLens')
    return out


# ── data ────────────────────────────────────────────────────────────

def lens_columns(conn):
    return [r[1] for r in conn.execute('PRAGMA table_xinfo(camera_lens)')]


def per_model(conn, through_version):
    sql = ('SELECT v.model_id, count(*) FROM camera_lens l JOIN camera_lens_version v ON v.id = l.version_id '
           'GROUP BY 1' if through_version else 'SELECT model_id, count(*) FROM camera_lens GROUP BY 1')
    return dict(conn.execute(sql).fetchall())


def one(conn, sql):
    return conn.execute(sql).fetchone()[0]


def check_data_before(conn):
    expect('model_id on camera_lens', 'model_id' in lens_columns(conn), True)
    expect('models', one(conn, 'SELECT count(*) FROM camera_lens_model'), MODELS)
    expect('versions', one(conn, 'SELECT count(*) FROM camera_lens_version'), VERSIONS)
    expect('lenses', one(conn, 'SELECT count(*) FROM camera_lens'), LENSES)
    expect('lenses without a version', one(conn, """SELECT count(*) FROM camera_lens l WHERE NOT EXISTS
        (SELECT 1 FROM camera_lens_version v WHERE v.id = l.version_id)"""), 0)
    expect('lenses whose version is of another model', one(conn, """SELECT count(*) FROM camera_lens l
        JOIN camera_lens_version v ON v.id = l.version_id WHERE v.model_id IS NOT l.model_id"""), 0)
    expect('index idx_camera_lens_model', one(conn, """SELECT count(*) FROM sqlite_master
        WHERE type = 'index' AND name = 'idx_camera_lens_model'"""), 1)
    others = [(t, n) for t, n, sql in conn.execute(
        """SELECT type, name, sql FROM sqlite_master WHERE sql IS NOT NULL AND name != 'idx_camera_lens_model'
           AND (tbl_name = 'camera_lens' OR type IN ('view', 'trigger'))""")
              if t != 'table' and re.search(r'\bmodel_id\b', sql)]
    expect('other indexes, views, triggers naming camera_lens.model_id', others, [])
    expect('foreign keys on camera_lens', conn.execute('PRAGMA foreign_key_list(camera_lens)').fetchall(), [])
    return per_model(conn, through_version=False)


def drop(conn):
    conn.execute('DROP INDEX idx_camera_lens_model')
    conn.execute('ALTER TABLE camera_lens DROP COLUMN model_id')


def check_data_after(conn, counts_before):
    cols = lens_columns(conn)
    expect('model_id left', 'model_id' in cols, False)
    expect('lens columns left', len(cols), LENS_COLUMNS_AFTER)
    expect('index idx_camera_lens_model left', one(conn, """SELECT count(*) FROM sqlite_master
        WHERE name = 'idx_camera_lens_model'"""), 0)
    expect('lenses after', one(conn, 'SELECT count(*) FROM camera_lens'), LENSES)
    expect('lenses per model through the version', per_model(conn, through_version=True), counts_before)
    expect('foreign key check', conn.execute('PRAGMA foreign_key_check').fetchall(), [])
    expect('integrity check', [r[0] for r in conn.execute('PRAGMA integrity_check')], ['ok'])


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0034'").fetchone():
        raise Stop('needs V0034')
    report = []
    conn.execute('BEGIN')
    try:
        counts = check_data_before(conn)
        migrate_config(Db(conn), report)
        drop(conn)
        check_data_after(conn, counts)
        report.append(f'camera_lens: idx_camera_lens_model and model_id dropped ({LENSES:,} lenses, each on a '
                      f'version of its former model; lens counts per model unchanged)')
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
