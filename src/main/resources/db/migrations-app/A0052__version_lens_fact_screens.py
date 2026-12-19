#!/usr/bin/env python3
"""V0052 Versions, lens facts and master data on the screens (lens model
update, phase B3; 2026-12-18; lenses.md L18.5, L18.14, L18.16, L18.19 B3,
L18.25, L18.33; decisions VF, VT, AN, LF, VNO, RL, UE, UN, UR).

  python3 V0052__version_lens_fact_screens.py <db> [--dry-run]

What V0051 stored becomes visible and editable:

- version form `lensVersionForm`: after the dating block the version facts
  weightG, diameterMm, lengthMm, minFocusM, maxMagnification (INPUT_NUMBER),
  apertureBlades (INPUT_NUMBER), roundedBlades (CHECKBOX), smallestAperture
  (INPUT_NUMBER), apertureScale (SELECT, optional), hood (ENTITY_SELECT over
  the lens hoods, optional), then `note` and `lenses` as before, then the
  tables `filters` (Filter system; row form lensVersionFilterForm),
  `orderCodes` (Code, Note: the names of kind CODE of the version, VT; row
  form lensVersionOrderCodeForm, the model and the kind CODE are set from
  the version by the entity) and `pricesNew` (Amount, Currency, Year,
  Market, Note; row form lensPriceForm).
- lens form `lensForm`: after `mountCertainty` apertureMechanism (SELECT,
  mandatory, default UNKNOWN), focusDrive (ENTITY_SELECT, optional),
  stabilised and oftenSoldAsKit (CHECKBOX), then `shutterOptions` as
  before, then the table `notes` (Kind, From, To, Text; row form
  lensNoteForm).
- model form `lensModelForm`: after `imageCircleMm` converterFactor
  (INPUT_NUMBER, shown only for lens type CONVERTER: snippet
  modelIsConverter, reloaded on a change of kind, L18.25). The names table
  keeps its columns: its row form has no version field, the order codes
  are edited on the version form.
- menu group `grpMasterData` "Master data" (UN, L18.25) before Cameras with
  the lists filterSystems "Filter Systems" (Name, Kind, Size), lensHoods
  "Lens Hoods" (Code, Note) and focusDrives "Focus Drives" (Name, Note),
  forms filterSystemForm, lensHoodForm, focusDriveForm; only the group row
  grpCameras gets a new id, its lists keep theirs (as V0041).

Labels stay element codes (form layout is CW51B). Rows are found by code
and parent, never by id; the script checks the forms are as V0048 / V0050
left them and none of the new codes exists, else it stops. A real run is
refused when the ledger already holds V0052; the ledger row is written in
the same transaction. The Db helper is a copy of V0019's (ledger checksum,
L18.19).
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0052'
NAME = 'version_lens_fact_screens'
FIRST_YEAR = 1700
SUFFIX = ' (validity rule, lens model update B3)'

VERSION_FORM = 'lensVersionForm'
VERSION_FORM_BEFORE = ['model', 'name', 'fromEarliest', 'fromLatest', 'fromCirca', 'toEarliest', 'toLatest',
                       'toOngoing', 'datingCertainty', 'datingReason', 'note', 'lenses']
VERSION_FACTS = ['weightG', 'diameterMm', 'lengthMm', 'minFocusM', 'maxMagnification', 'apertureBlades',
                 'roundedBlades', 'smallestAperture', 'apertureScale', 'hood']
VERSION_FORM_AFTER = VERSION_FORM_BEFORE[:10] + VERSION_FACTS + ['note', 'lenses', 'filters', 'orderCodes',
                                                                 'pricesNew']
LENS_FORM = 'lensForm'
LENS_FORM_BEFORE = ['model', 'company', 'version', 'mount', 'generation', 'focalKind', 'focalFrom', 'focalTo',
                    'apertureFrom', 'apertureTo', 'applicationArea', 'fromEarliest', 'fromLatest', 'fromCirca',
                    'toEarliest', 'toLatest', 'toOngoing', 'datingCertainty', 'datingReason', 'mountCertainty',
                    'shutterOptions']
LENS_FORM_AFTER = LENS_FORM_BEFORE[:20] + ['apertureMechanism', 'focusDrive', 'stabilised', 'oftenSoldAsKit',
                                           'shutterOptions', 'notes']
MODEL_FORM = 'lensModelForm'
MODEL_FORM_BEFORE = ['producer', 'company', 'soldUnder', 'name', 'kind', 'summary', 'description', 'fromEarliest',
                     'fromLatest', 'fromCirca', 'toEarliest', 'toLatest', 'toOngoing', 'datingCertainty',
                     'datingReason', 'elements', 'groups', 'design', 'format', 'imageCircleMm', 'note', 'milestone',
                     'milestoneReason', 'versions', 'lenses', 'names', 'builders', 'relations', 'marketPrices']
MODEL_FORM_AFTER = MODEL_FORM_BEFORE[:20] + ['converterFactor'] + MODEL_FORM_BEFORE[20:]
NAME_COLUMNS_BEFORE = ['col_name', 'col_kind', 'col_from', 'col_to', 'col_note']

FILTER_FORM, FILTER_LABEL = 'lensVersionFilterForm', 'Version Filter'
CODE_FORM, CODE_LABEL = 'lensVersionOrderCodeForm', 'Order Code'
PRICE_FORM, PRICE_LABEL = 'lensPriceForm', 'Price When New'
NOTE_FORM, NOTE_LABEL = 'lensNoteForm', 'Lens Note'
FILTER_SYSTEM_FORM, FILTER_SYSTEM_LABEL = 'filterSystemForm', 'Filter System'
HOOD_FORM, HOOD_LABEL = 'lensHoodForm', 'Lens Hood'
DRIVE_FORM, DRIVE_LABEL = 'focusDriveForm', 'Focus Drive'
GROUP, GROUP_LABEL = 'grpMasterData', 'Master data'
ROOT_VIEWS_BEFORE = ['grpLenses', 'grpMounts', 'grpCompanies', 'grpSources', 'grpCameras']
IS_CONVERTER = 'modelIsConverter'

PROVIDERS = [  # (code, entity, sort fields)
    ('allFilterSystems', 'FILTER_SYSTEM', ['kind', 'size', 'name']),
    ('allLensHoods', 'LENS_HOOD', ['code']),
    ('allFocusDrives', 'FOCUS_DRIVE', ['name']),
    ('allLensVersions', 'CAMERA_LENS_VERSION', ['model.name', 'name']),
    ('filtersOfVersion', 'CAMERA_LENS_VERSION_FILTER_SYSTEM', ['filterSystem.name']),
    ('orderCodesOfVersion', 'CAMERA_LENS_MODEL_NAME', ['name']),
    ('pricesOfVersion', 'CAMERA_LENS_PRICE', ['year']),
    ('notesOfLens', 'CAMERA_LENS_NOTE', ['fromYear', 'kind']),
]
RENDERERS = [  # (code, entity, template, search fields, sort fields)
    ('filterSystemName', 'FILTER_SYSTEM', '{{name}}', ['name'], ['name']),
    ('lensHoodCode', 'LENS_HOOD', '{{code}}', ['code'], ['code']),
    ('focusDriveName', 'FOCUS_DRIVE', '{{name}}', ['name'], ['name']),
]
EXISTING = [('EntityProvider', 'lensesByProducer'), ('EntityRenderer', 'lensCaption'),
            ('EntityRenderer', 'lensVersionCaption'), ('EntityProvider', 'allSources'),
            ('EntityRenderer', 'sourceCaption')]

FILTER_COLUMNS = [('col_filterSystem', 'filterSystem.name', 'Filter system')]
CODE_COLUMNS = [('col_code', 'name', 'Code'), ('col_note', 'note', 'Note')]
PRICE_COLUMNS = [('col_amount', 'amount', 'Amount'), ('col_currency', 'currency', 'Currency'),
                 ('col_year', 'year', 'Year'), ('col_market', 'market', 'Market'), ('col_note', 'note', 'Note')]
NOTE_COLUMNS = [('col_kind', 'kind', 'Kind'), ('col_from', 'fromYear', 'From'), ('col_to', 'toYear', 'To'),
                ('col_text', 'text', 'Text')]
LISTS = [  # (view code, label, provider, form, columns)
    ('filterSystems', 'Filter Systems', 'allFilterSystems', FILTER_SYSTEM_FORM,
     [('col_name', 'name', 'Name'), ('col_kind', 'kind', 'Kind'), ('col_size', 'size', 'Size')]),
    ('lensHoods', 'Lens Hoods', 'allLensHoods', HOOD_FORM, [('col_code', 'code', 'Code'), ('col_note', 'note', 'Note')]),
    ('focusDrives', 'Focus Drives', 'allFocusDrives', DRIVE_FORM,
     [('col_name', 'name', 'Name'), ('col_note', 'note', 'Note')]),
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









def year_rules(prefix, entity, form, getter_from='getFromYear', getter_to='getToYear'):
    return [
        (f'{prefix}FromYearValid', 'INJECTABLE_CLASS', year_body(entity, getter_from),
         f'{form}.fromYear: empty, or {FIRST_YEAR} .. next year' + SUFFIX),
        (f'{prefix}ToYearValid', 'INJECTABLE_CLASS', year_body(entity, getter_to, [('fromYear', getter_from)]),
         f'{form}.toYear: empty, or {FIRST_YEAR} .. next year, and not before fromYear' + SUFFIX),
    ]


# (code, expression type, body, description)
EXPRESSIONS = ([(IS_CONVERTER, 'INJECTABLE_SNIPPET',
                 'CameraLensModel m = (CameraLensModel) getInjectionContext().getEditorEntity();\n'
                 'setResult(m != null && m.getKind() == CameraLensKind.CONVERTER);',
                 f'{MODEL_FORM}.converterFactor: shown only for lens type CONVERTER (lens model update B3)'),
                ('lensPriceYearValid', 'INJECTABLE_CLASS', year_body('CameraLensPrice', 'getYear'),
                 f'{PRICE_FORM}.year: empty, or {FIRST_YEAR} .. next year' + SUFFIX)]
               + year_rules('lensNote', 'CameraLensNote', NOTE_FORM))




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
    new = ([('DataForm', c) for c in (FILTER_FORM, CODE_FORM, PRICE_FORM, NOTE_FORM, FILTER_SYSTEM_FORM, HOOD_FORM,
                                      DRIVE_FORM)]
           + [('ViewNode', GROUP)] + [('ViewNode', v[0]) for v in LISTS]
           + [('EntityProvider', p[0]) for p in PROVIDERS]
           + [('EntityRenderer', r[0]) for r in RENDERERS]
           + [('Expression', x[0]) for x in EXPRESSIONS])
    for type_code, code in new:
        if exists(type_code, code):
            raise Stop(f'{type_code} {code} exists already')
    for type_code, code in EXISTING:
        if not exists(type_code, code):
            raise Stop(f'{type_code} {code} is missing')
    version_form = node('DataForm', VERSION_FORM)
    vf = by_code(db, version_form, 'DataFormElement', VERSION_FORM_BEFORE, VERSION_FORM)
    lens_form = node('DataForm', LENS_FORM)
    lf = by_code(db, lens_form, 'DataFormElement', LENS_FORM_BEFORE, LENS_FORM)
    model_form = node('DataForm', MODEL_FORM)
    mf = by_code(db, model_form, 'DataFormElement', MODEL_FORM_BEFORE, MODEL_FORM)
    by_code(db, mf['names'], 'GridTableColumn', NAME_COLUMNS_BEFORE, f'{MODEL_FORM}.names')
    for code, entity in ((VERSION_FORM, 'CAMERA_LENS_VERSION'), (LENS_FORM, 'CAMERA_LENS'),
                         (MODEL_FORM, 'CAMERA_LENS_MODEL')):
        if child_value(db, node('DataForm', code), 'DataFormEntityType') != entity:
            raise Stop(f'{code}: entity is not {entity}')
    views = by_code(db, root, 'ViewNode', ROOT_VIEWS_BEFORE, 'root views')
    counts = tuple(conn.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]
                   for t in ('filter_system', 'lens_hood', 'focus_drive', 'camera_lens_note', 'camera_lens_price'))
    if counts != (81, 1125, 8, 1214, 62):
        raise Stop(f'expected 81 filter systems, 1125 hoods, 8 focus drives, 1214 lens notes, 62 prices (V0051), '
                   f'found {counts}')

    # ── expressions, providers and renderers (under the root) ──
    for code, expr_type, body, description in EXPRESSIONS:
        expression(db, root, code, expr_type, body, description)
    for code, entity, sorts in PROVIDERS:
        provider(db, root, code, entity, sorts)
    for code, entity, template, search, sorts in RENDERERS:
        renderer(db, root, code, entity, template, search, sorts)

    # ── row forms ──
    ff = new_form(db, root, FILTER_FORM, 'CAMERA_LENS_VERSION_FILTER_SYSTEM', FILTER_LABEL)
    entity_select(db, ff, 'version', 'allLensVersions', 'lensVersionCaption')
    entity_select(db, ff, 'filterSystem', 'allFilterSystems', 'filterSystemName')
    cf = new_form(db, root, CODE_FORM, 'CAMERA_LENS_MODEL_NAME', CODE_LABEL)
    entity_select(db, cf, 'version', 'allLensVersions', 'lensVersionCaption')
    element(db, cf, 'name', 'INPUT_STRING', mandatory=True)
    element(db, cf, 'note', 'INPUT_STRING')
    pf = new_form(db, root, PRICE_FORM, 'CAMERA_LENS_PRICE', PRICE_LABEL)
    entity_select(db, pf, 'version', 'allLensVersions', 'lensVersionCaption')
    element(db, pf, 'amount', 'INPUT_NUMBER', mandatory=True)
    element(db, pf, 'currency', 'INPUT_STRING', mandatory=True)
    element(db, pf, 'year', 'YEAR_PICKER', rule='lensPriceYearValid')
    element(db, pf, 'market', 'INPUT_STRING')
    element(db, pf, 'note', 'INPUT_STRING')
    optional_select(db, pf, 'source', 'allSources', 'sourceCaption')
    nf = new_form(db, root, NOTE_FORM, 'CAMERA_LENS_NOTE', NOTE_LABEL)
    entity_select(db, nf, 'lens', 'lensesByProducer', 'lensCaption')
    select(db, nf, 'kind')
    years(db, nf, 'lensNoteFromYearValid', 'lensNoteToYearValid')
    element(db, nf, 'text', 'INPUT_STRING', mandatory=True)

    # ── the version form ──
    for code in ('weightG', 'diameterMm', 'lengthMm', 'minFocusM', 'maxMagnification', 'apertureBlades'):
        element(db, version_form, code, 'INPUT_NUMBER')
    checkbox(db, version_form, 'roundedBlades')
    element(db, version_form, 'smallestAperture', 'INPUT_NUMBER')
    select(db, version_form, 'apertureScale', mandatory=False)
    optional_select(db, version_form, 'hood', 'allLensHoods', 'lensHoodCode')
    db.move(vf['note'])
    db.move(vf['lenses'])
    table(db, version_form, 'filters', FILTER_COLUMNS, 'version', FILTER_FORM, 'filtersOfVersion')
    table(db, version_form, 'orderCodes', CODE_COLUMNS, 'version', CODE_FORM, 'orderCodesOfVersion')
    table(db, version_form, 'pricesNew', PRICE_COLUMNS, 'version', PRICE_FORM, 'pricesOfVersion')

    # ── the lens form ──
    select(db, lens_form, 'apertureMechanism')
    optional_select(db, lens_form, 'focusDrive', 'allFocusDrives', 'focusDriveName')
    checkbox(db, lens_form, 'stabilised')
    checkbox(db, lens_form, 'oftenSoldAsKit')
    db.move(lf['shutterOptions'])
    table(db, lens_form, 'notes', NOTE_COLUMNS, 'lens', NOTE_FORM, 'notesOfLens')

    # ── the model form ──
    cfe = element(db, model_form, 'converterFactor', 'INPUT_NUMBER')
    db.insert('kind', None, cfe, 'ReloadOnChangeOf')
    v = db.insert('converterFactor_visibility', None, cfe, 'VisibilityRule')
    db.insert(IS_CONVERTER, None, v, 'VisibilityExpressionRef')
    for code in MODEL_FORM_BEFORE[20:]:
        db.move(mf[code])
    names = by_code(db, model_form, 'DataFormElement', MODEL_FORM_AFTER, f'{MODEL_FORM} after')['names']

    # ── master data: forms, the group and its lists (UN) ──
    sf = new_form(db, root, FILTER_SYSTEM_FORM, 'FILTER_SYSTEM', FILTER_SYSTEM_LABEL)
    element(db, sf, 'name', 'INPUT_STRING', mandatory=True)
    select(db, sf, 'kind')
    element(db, sf, 'size', 'INPUT_NUMBER')
    hf = new_form(db, root, HOOD_FORM, 'LENS_HOOD', HOOD_LABEL)
    element(db, hf, 'code', 'INPUT_STRING', mandatory=True)
    element(db, hf, 'note', 'INPUT_STRING')
    df = new_form(db, root, DRIVE_FORM, 'FOCUS_DRIVE', DRIVE_LABEL)
    element(db, df, 'name', 'INPUT_STRING', mandatory=True)
    element(db, df, 'note', 'INPUT_STRING')
    g = db.insert(GROUP, None, root, 'ViewNode')
    db.insert(f'{GROUP}_type', 'GROUP', g, 'ViewNodeType')
    db.insert(GROUP_LABEL, None, g, 'ViewNodeLabel')
    for code, label, prov, form, cols in LISTS:
        vn = db.insert(code, None, g, 'ViewNode')
        db.insert(f'{code}_type', 'ENTITY_LIST', vn, 'ViewNodeType')
        db.insert(label, None, vn, 'ViewNodeLabel')
        db.insert(prov, None, vn, 'ViewNodeProviderRef')
        db.insert(form, None, vn, 'ViewNodeDataFormRef')
        for c_code, key, header in cols:
            c = db.insert(c_code, None, vn, 'TableColumn')
            db.insert(key, None, c, 'TableColumnKey')
            db.insert(header, None, c, 'TableColumnHeader')
    move_one(db, views['grpCameras'])

    # ── the result, read back ──
    by_code(db, version_form, 'DataFormElement', VERSION_FORM_AFTER, f'{VERSION_FORM} after')
    by_code(db, lens_form, 'DataFormElement', LENS_FORM_AFTER, f'{LENS_FORM} after')
    by_code(db, model_form, 'DataFormElement', MODEL_FORM_AFTER, f'{MODEL_FORM} after')
    by_code(db, names, 'GridTableColumn', NAME_COLUMNS_BEFORE, f'{MODEL_FORM}.names after')
    by_code(db, root, 'ViewNode', ROOT_VIEWS_BEFORE[:4] + [GROUP, 'grpCameras'], 'root views after')
    by_code(db, g, 'ViewNode', [x[0] for x in LISTS], GROUP)
    cameras = node('ViewNode', 'grpCameras')
    if child_value(db, cameras, 'ViewNodeLabel') != 'Cameras' or len(db.children(cameras, 'ViewNode')) != 4:
        raise Stop('grpCameras after the move: label or lists differ')
    refs = conn.execute("""SELECT o.code FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                           WHERE t.code LIKE '%ExpressionRef' OR t.code IN ('EntityProviderRef',
                           'EntityRendererRef', 'ViewNodeProviderRef', 'GridTableColumnRendererRef')""").fetchall()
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
        f'{VERSION_FORM}: {codes(version_form)}',
        f'{LENS_FORM}: {codes(lens_form)}',
        f'{MODEL_FORM}: {codes(model_form)}',
        f'{GROUP}: {codes(g, "ViewNode")}',
    ]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0051'").fetchone():
        raise Stop('needs V0051')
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
