#!/usr/bin/env python3
"""V0031 Versions and generations on the screens (lens model update, phase
A3a-2; 2026-12-17; lenses.md L18.19, L18.25; decisions UV, UE, VN, VNO,
UK, IB, VS; mock-up MA3A = A; review gaps 10 and 19).

  python3 V0031__versions_and_generations_on_the_screens.py <db> [--dry-run]

What V0030 stored becomes visible and editable:

- version form `lensVersionForm` (CAMERA_LENS_VERSION, new): `model`
  (ENTITY_SELECT, mandatory; locked when opened from the model's table),
  `name` (optional, VN), the eight dating fields in the order of the model
  form (A2c, MA2C = A) with the MDT save rules of V0028 on the version, and
  `note` (TEXTAREA, VNO).
- generation form `lensGenerationForm` (CAMERA_LENS_MOUNT_GENERATION, new):
  `mount` (ENTITY_SELECT, mandatory; locked when opened from the mount's
  table), `name` (mandatory: the generation select shows only the name),
  `fromYear` / `toYear` (YEAR_PICKER with the year rules of V0017 / V0025).
- model form `lensModelForm`: GRID `versions` (columns Name, From, To,
  Certainty, Note; parent reference `model`, row form lensVersionForm)
  right before the lens GRID `lenses` (Db.move); the lens GRID gets the
  columns Version (first) and Generation (after Mount): Version, Mount,
  Generation, From, To, Certainty.
- mount form `cameraLensMount`: GRID `generations` at the end (columns
  Name, From, To; parent reference `mount`, row form lensGenerationForm).
- lens form `lensForm`: mandatory ENTITY_SELECT `version` right after
  `model`, filtered by the lens's model (provider versionsForLens, FILTER
  lensVersionFilter, reloaded on a change of model) with the validity rule
  lensVersionOfModel ("the version belongs to the lens's model"), and a
  mandatory ENTITY_SELECT `generation` right after `mount`, filtered by the
  lens's mount (generationsForLens, lensGenerationFilter, reloaded on a
  change of mount). mount, applicationArea, fromYear, toYear and
  mountCertainty move behind them (Db.move, whole subtrees). Both are
  required on a new lens (IB); without a model / mount the select offers
  nothing.
- renderers: `lensVersionCaption` is the computed label of VN, the model
  name plus " · " and the version name when it is not empty;
  `lensGenerationCaption` is the generation name.

No automatic "unknown" rows for new models or mounts (UK): they are added
in the tables. No new menu entry. Labels stay element codes (form layout
is CW51B). Rows are found by code and parent, never by id (ids differ
between dev and snapshot); the script checks the forms are exactly as
V0025 / V0028 left them and none of the new codes exists, else it stops.
A real run is refused when the ledger already holds V0031; the ledger row
is written in the same transaction. The Db helper is a copy of V0019's
(ledger checksum, L18.19).
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0031'
NAME = 'versions_and_generations_on_the_screens'

MODEL_FORM = 'lensModelForm'
MODEL_FORM_BEFORE = ['producer', 'company', 'name', 'focalKind', 'focalFrom', 'focalTo', 'apertureFrom',
                     'apertureTo', 'kind', 'fromEarliest', 'fromLatest', 'fromCirca', 'toEarliest', 'toLatest',
                     'toOngoing', 'datingCertainty', 'datingReason', 'elements', 'groups', 'design', 'note',
                     'milestone', 'lenses']
LENS_GRID_BEFORE = ['col_mount', 'col_from', 'col_to', 'col_certainty']
LENS_GRID_AFTER = ['col_version', 'col_mount', 'col_generation', 'col_from', 'col_to', 'col_certainty']
MOUNT_FORM = 'cameraLensMount'
MOUNT_FORM_BEFORE = ['name', 'producer', 'kind', 'flangeMm', 'fromYear', 'toYear']
LENS_FORM = 'lensForm'
LENS_FORM_BEFORE = ['model', 'mount', 'applicationArea', 'fromYear', 'toYear', 'mountCertainty']
LENS_FORM_AFTER = ['model', 'version', 'mount', 'generation', 'applicationArea', 'fromYear', 'toYear',
                   'mountCertainty']

VERSION_FORM, VERSION_LABEL = 'lensVersionForm', 'Lens Version'
GENERATION_FORM, GENERATION_LABEL = 'lensGenerationForm', 'Mount Generation'
VERSION_CAPTION = 'lensVersionCaption'
VERSION_TEMPLATE = '{{model.name}}{{#name}} · {{name}}{{/name}}'
GENERATION_CAPTION = 'lensGenerationCaption'
VERSIONS_FOR_LENS, GENERATIONS_FOR_LENS = 'versionsForLens', 'generationsForLens'

FIRST_YEAR = 1700


class Stop(Exception):
    pass


# ── expressions ─────────────────────────────────────────────────────

def year_body(entity, getter, not_before=()):
    """The year rule of V0017 / V0028: empty, or 1700 .. next year, and not
    before the (element, getter) pairs, checked in order."""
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


ONGOING_BODY = '\n'.join([
    'private String message;',
    '',
    '@Override',
    'public void execute() {',
    '    CameraLensVersion r = (CameraLensVersion) getInjectionContext().getEditorEntity();',
    '    if (r == null || !Boolean.TRUE.equals(r.getToOngoing())) { setResult(true); return; }',
    '    message = "Only with empty toEarliest and toLatest.";',
    '    setResult(r.getToEarliest() == null && r.getToLatest() == null);',
    '}',
    '',
    '@Override',
    'public String getMessage() { return message; }',
])

VERSION_OF_MODEL_BODY = '\n'.join([
    'private String message;',
    '',
    '@Override',
    'public void execute() {',
    '    CameraLens l = (CameraLens) getInjectionContext().getEditorEntity();',
    '    if (l == null || l.getVersion() == null || l.getModel() == null) { setResult(true); return; }',
    '    message = "The version must belong to the lens\'s model.";',
    '    setResult(java.util.Objects.equals(l.getVersion().getModel().getId(), l.getModel().getId()));',
    '}',
    '',
    '@Override',
    'public String getMessage() { return message; }',
])


def filter_body(getter, field):
    """FILTER: the records of the lens's model / mount; nothing while it has none."""
    return '\n'.join([
        '@Override',
        'public void execute() {',
        '    CameraLens l = (CameraLens) getInjectionContext().getEditorEntity();',
        f'    if (l == null || l.{getter}() == null || l.{getter}().getId() == null) {{',
        '        setResult(isNull("id"));',
        '        return;',
        '    }',
        f'    setResult(comparison("{field}", FilterOperator.EQUALS, l.{getter}().getId()));',
        '}',
    ])


# (expression, base class, body, description)
EXPRESSIONS = [
    ('lensVersionFilter', 'FILTER', filter_body('getModel', 'model.id'),
     f'{LENS_FORM}.version: the versions of the lens\'s model, none without a model (filter, lens model update A3a-2)'),
    ('lensGenerationFilter', 'FILTER', filter_body('getMount', 'mount.id'),
     f'{LENS_FORM}.generation: the generations of the lens\'s mount, none without a mount '
     '(filter, lens model update A3a-2)'),
    ('lensVersionOfModel', 'BOOLEAN_VALUE', VERSION_OF_MODEL_BODY,
     f'{LENS_FORM}.version: belongs to the lens\'s model (validity rule, lens model update A3a-2)'),
    ('lensVersionFromEarliestValid', 'BOOLEAN_VALUE', year_body('CameraLensVersion', 'getFromEarliest'),
     f'{VERSION_FORM}.fromEarliest: empty, or {FIRST_YEAR} .. next year (validity rule, lens model update A3a-2)'),
    ('lensVersionFromLatestValid', 'BOOLEAN_VALUE',
     year_body('CameraLensVersion', 'getFromLatest', [('fromEarliest', 'getFromEarliest')]),
     f'{VERSION_FORM}.fromLatest: empty, or {FIRST_YEAR} .. next year, and not before fromEarliest '
     '(validity rule, lens model update A3a-2)'),
    ('lensVersionToEarliestValid', 'BOOLEAN_VALUE', year_body('CameraLensVersion', 'getToEarliest'),
     f'{VERSION_FORM}.toEarliest: empty, or {FIRST_YEAR} .. next year (validity rule, lens model update A3a-2)'),
    ('lensVersionToLatestValid', 'BOOLEAN_VALUE',
     year_body('CameraLensVersion', 'getToLatest',
               [('toEarliest', 'getToEarliest'), ('fromEarliest', 'getFromEarliest')]),
     f'{VERSION_FORM}.toLatest: empty, or {FIRST_YEAR} .. next year, not before toEarliest and not before '
     'fromEarliest (validity rule, lens model update A3a-2)'),
    ('lensVersionToOngoingValid', 'BOOLEAN_VALUE', ONGOING_BODY,
     f'{VERSION_FORM}.toOngoing: only with empty toEarliest and toLatest (validity rule, lens model update A3a-2)'),
    ('generationFromYearValid', 'BOOLEAN_VALUE', year_body('CameraLensMountGeneration', 'getFromYear'),
     f'{GENERATION_FORM}.fromYear: empty, or {FIRST_YEAR} .. next year (validity rule, lens model update A3a-2)'),
    ('generationToYearValid', 'BOOLEAN_VALUE',
     year_body('CameraLensMountGeneration', 'getToYear', [('fromYear', 'getFromYear')]),
     f'{GENERATION_FORM}.toYear: empty, or {FIRST_YEAR} .. next year, and not before fromYear '
     '(validity rule, lens model update A3a-2)'),
]

# version form: (code, element type, mandatory, rule); the dating block as on the model form (A2c)
VERSION_ELEMENTS = [
    ('name', 'INPUT_STRING', False, None),
    ('fromEarliest', 'YEAR_PICKER', False, 'lensVersionFromEarliestValid'),
    ('fromLatest', 'YEAR_PICKER', False, 'lensVersionFromLatestValid'),
    ('fromCirca', 'CHECKBOX', False, None),
    ('toEarliest', 'YEAR_PICKER', False, 'lensVersionToEarliestValid'),
    ('toLatest', 'YEAR_PICKER', False, 'lensVersionToLatestValid'),
    ('toOngoing', 'CHECKBOX', False, 'lensVersionToOngoingValid'),
    ('datingCertainty', 'SELECT', True, None),
    ('datingReason', 'INPUT_STRING', False, None),
    ('note', 'TEXTAREA', False, None),
]
GENERATION_ELEMENTS = [
    ('name', 'INPUT_STRING', True, None),
    ('fromYear', 'YEAR_PICKER', False, 'generationFromYearValid'),
    ('toYear', 'YEAR_PICKER', False, 'generationToYearValid'),
]
# (code, key, header, renderer)
VERSION_COLUMNS = [
    ('col_name', 'name', 'Name', None),
    ('col_from', 'fromEarliest', 'From', None),
    ('col_to', 'toLatest', 'To', None),
    ('col_certainty', 'datingCertainty', 'Certainty', None),
    ('col_note', 'note', 'Note', None),
]
GENERATION_COLUMNS = [
    ('col_name', 'name', 'Name', None),
    ('col_from', 'fromYear', 'From', None),
    ('col_to', 'toYear', 'To', None),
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


def entity_select(db, form, code, binding, provider, renderer, reload_on=None, rule=None):
    e = db.insert(code, None, form, 'DataFormElement')
    db.insert(f'{code}_type', 'ENTITY_SELECT', e, 'DataFormElementType')
    db.insert(binding, None, e, 'DataBinding')
    db.insert(provider, None, e, 'EntityProviderRef')
    db.insert(renderer, None, e, 'EntityRendererRef')
    if reload_on:
        db.insert(reload_on, None, e, 'ReloadOnChangeOf')
    db.insert('true', None, e, 'Mandatory')
    db.insert('true', None, e, 'Editable')
    if rule:
        v = db.insert(f'{code}_validity', None, e, 'ValidityRule')
        db.insert(rule, None, v, 'ValidityExpressionRef')
    return e


def grid_column(db, grid, code, key, header, renderer=None):
    c = db.insert(code, None, grid, 'GridTableColumn')
    db.insert(key, None, c, 'GridTableColumnKey')
    db.insert(header, None, c, 'GridTableColumnHeader')
    if renderer:
        db.insert(renderer, None, c, 'GridTableColumnRendererRef')
    return c


def grid(db, form, code, columns, parent_reference, row_form):
    g = db.insert(code, None, form, 'DataFormElement')
    db.insert('GRID', 'GRID', g, 'DataFormElementType')
    for col in columns:
        grid_column(db, g, *col)
    db.insert('true', None, g, 'Editable')
    db.insert(parent_reference, None, g, 'ParentReference')
    db.insert(row_form, None, g, 'GridDataFormRef')
    return g


def new_form(db, root, code, entity, label):
    f = db.insert(code, None, root, 'DataForm')
    db.insert(f'{code}_entity', entity, f, 'DataFormEntityType')
    db.insert(label, None, f, 'DataFormLabel')
    return f


def expression(db, root, code, base, body, description):
    x = db.insert(code, None, root, 'Expression')
    db.insert('INJECTABLE_CLASS', 'INJECTABLE_CLASS', x, 'ExpressionType')
    db.insert(base, base, x, 'InjectableBaseClass')
    db.insert(body, None, x, 'ExpressionBody')
    db.insert(description, None, x, 'ExpressionDescription')


def sort_field(db, parent, code, field, prefix):
    s = db.insert(code, None, parent, f'{prefix}')
    db.insert(field, None, s, f'{prefix}Field')
    db.insert('ASC', 'ASC', s, 'SortDirection' if prefix == 'SortField' else f'{prefix}Direction')


def provider(db, root, code, entity, filter_ref, sorts):
    p = db.insert(code, None, root, 'EntityProvider')
    db.insert(entity, entity, p, 'EntityProviderEntityType')
    db.insert(filter_ref, None, p, 'FilterInjectableRef')
    for i, field in enumerate(sorts, 1):
        sort_field(db, p, f'sortBy{i}', field, 'SortField')


def renderer(db, root, code, entity, template, search, sorts):
    r = db.insert(code, None, root, 'EntityRenderer')
    db.insert(entity, entity, r, 'EntityRendererEntityType')
    db.insert(template, None, r, 'EntityRendererTemplate')
    for field in search:
        db.insert(field, None, r, 'EntityRendererSearchField')
    for i, field in enumerate(sorts, 1):
        sort_field(db, r, f'sortBy{i}', field, 'EntityRendererSortField')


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

    def exists(type_code, code):
        return conn.execute("""SELECT 1 FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                               WHERE t.code = ? AND o.code = ?""", (type_code, code)).fetchone() is not None

    # ── the state before: as V0025 / V0028 left it, none of the new codes ──
    for type_code, code in ([('DataForm', VERSION_FORM), ('DataForm', GENERATION_FORM),
                             ('EntityRenderer', VERSION_CAPTION), ('EntityRenderer', GENERATION_CAPTION),
                             ('EntityProvider', VERSIONS_FOR_LENS), ('EntityProvider', GENERATIONS_FOR_LENS)]
                            + [('Expression', x[0]) for x in EXPRESSIONS]):
        if exists(type_code, code):
            raise Stop(f'{type_code} {code} exists already')
    for type_code, code in (('EntityProvider', 'allLensModels'), ('EntityRenderer', 'lensModelCaption'),
                            ('EntityProvider', 'allCameraLensMounts'),
                            ('EntityRenderer', 'lensMountWithProducerCaption')):
        if not exists(type_code, code):
            raise Stop(f'{type_code} {code} is missing')

    model_form = form(MODEL_FORM)
    mel = by_code(db, model_form, 'DataFormElement', MODEL_FORM_BEFORE, MODEL_FORM)
    lens_grid = mel['lenses']
    if (child_value(db, lens_grid, 'ParentReference'), child_value(db, lens_grid, 'GridDataFormRef')) \
            != ('model', LENS_FORM):
        raise Stop(f'{MODEL_FORM}.lenses: expected parent reference model and row form {LENS_FORM}')
    gcol = by_code(db, lens_grid, 'GridTableColumn', LENS_GRID_BEFORE, f'{MODEL_FORM}.lenses columns')
    mount_form = form(MOUNT_FORM)
    by_code(db, mount_form, 'DataFormElement', MOUNT_FORM_BEFORE, MOUNT_FORM)
    lens_form = form(LENS_FORM)
    lel = by_code(db, lens_form, 'DataFormElement', LENS_FORM_BEFORE, LENS_FORM)
    for code, binding in (('model', 'model'), ('mount', 'mount')):
        if child_value(db, lel[code], 'DataBinding') != binding:
            raise Stop(f'{LENS_FORM}.{code}: binding is not {binding}')
    for code, entity in ((LENS_FORM, 'CAMERA_LENS'), (MODEL_FORM, 'CAMERA_LENS_MODEL'),
                         (MOUNT_FORM, 'CAMERA_LENS_MOUNT')):
        if child_value(db, form(code), 'DataFormEntityType') != entity:
            raise Stop(f'{code}: entity is not {entity}')

    # ── expressions, providers and renderers (under the root; order does not matter) ──
    for code, base, body, description in EXPRESSIONS:
        expression(db, root, code, base, body, description)
    provider(db, root, VERSIONS_FOR_LENS, 'CAMERA_LENS_VERSION', 'lensVersionFilter', ['model.name', 'name'])
    provider(db, root, GENERATIONS_FOR_LENS, 'CAMERA_LENS_MOUNT_GENERATION', 'lensGenerationFilter',
             ['name'])
    renderer(db, root, VERSION_CAPTION, 'CAMERA_LENS_VERSION', VERSION_TEMPLATE, ['model.name', 'name'],
             ['model.name', 'name'])
    renderer(db, root, GENERATION_CAPTION, 'CAMERA_LENS_MOUNT_GENERATION', '{{name}}', ['name'], ['name'])

    # ── the version form (MA3A = A) ──
    vf = new_form(db, root, VERSION_FORM, 'CAMERA_LENS_VERSION', VERSION_LABEL)
    m = db.insert('model', None, vf, 'DataFormElement')
    db.insert('model_type', 'ENTITY_SELECT', m, 'DataFormElementType')
    db.insert('model', None, m, 'DataBinding')
    db.insert('allLensModels', None, m, 'EntityProviderRef')
    db.insert('lensModelCaption', None, m, 'EntityRendererRef')
    db.insert('true', None, m, 'Mandatory')
    db.insert('true', None, m, 'Editable')
    for code, type_value, mandatory, rule in VERSION_ELEMENTS:
        element(db, vf, code, type_value, code, mandatory=mandatory, rule=rule)

    # ── the generation form ──
    gf = new_form(db, root, GENERATION_FORM, 'CAMERA_LENS_MOUNT_GENERATION', GENERATION_LABEL)
    m = db.insert('mount', None, gf, 'DataFormElement')
    db.insert('mount_type', 'ENTITY_SELECT', m, 'DataFormElementType')
    db.insert('mount', None, m, 'DataBinding')
    db.insert('allCameraLensMounts', None, m, 'EntityProviderRef')
    db.insert('lensMountWithProducerCaption', None, m, 'EntityRendererRef')
    db.insert('true', None, m, 'Mandatory')
    db.insert('true', None, m, 'Editable')
    for code, type_value, mandatory, rule in GENERATION_ELEMENTS:
        element(db, gf, code, type_value, code, mandatory=mandatory, rule=rule)

    # ── the model form: versions table before the lens table; lens table columns ──
    grid(db, model_form, 'versions', VERSION_COLUMNS, 'model', VERSION_FORM)
    lens_grid = db.move(lens_grid)
    gcol = by_code(db, lens_grid, 'GridTableColumn', LENS_GRID_BEFORE, f'{MODEL_FORM}.lenses columns moved')
    grid_column(db, lens_grid, 'col_version', 'version', 'Version', VERSION_CAPTION)
    db.move(gcol['col_mount'])
    grid_column(db, lens_grid, 'col_generation', 'generation', 'Generation', GENERATION_CAPTION)
    for code in ('col_from', 'col_to', 'col_certainty'):
        db.move(gcol[code])

    # ── the mount form: generations table at the end ──
    grid(db, mount_form, 'generations', GENERATION_COLUMNS, 'mount', GENERATION_FORM)

    # ── the lens form: version after model, generation after mount ──
    entity_select(db, lens_form, 'version', 'version', VERSIONS_FOR_LENS, VERSION_CAPTION, reload_on='model',
                  rule='lensVersionOfModel')
    db.move(lel['mount'])
    entity_select(db, lens_form, 'generation', 'generation', GENERATIONS_FOR_LENS, GENERATION_CAPTION,
                  reload_on='mount')
    for code in ('applicationArea', 'fromYear', 'toYear', 'mountCertainty'):
        db.move(lel[code])

    # ── the result, read back ──
    model_after = MODEL_FORM_BEFORE[:-1] + ['versions', 'lenses']
    mel2 = by_code(db, model_form, 'DataFormElement', model_after, f'{MODEL_FORM} after')
    by_code(db, mel2['lenses'], 'GridTableColumn', LENS_GRID_AFTER, f'{MODEL_FORM}.lenses columns after')
    by_code(db, mel2['versions'], 'GridTableColumn', [c[0] for c in VERSION_COLUMNS], f'{MODEL_FORM}.versions')
    by_code(db, mount_form, 'DataFormElement', MOUNT_FORM_BEFORE + ['generations'], f'{MOUNT_FORM} after')
    by_code(db, lens_form, 'DataFormElement', LENS_FORM_AFTER, f'{LENS_FORM} after')
    by_code(db, vf, 'DataFormElement', ['model'] + [e[0] for e in VERSION_ELEMENTS], VERSION_FORM)
    by_code(db, gf, 'DataFormElement', ['mount'] + [e[0] for e in GENERATION_ELEMENTS], GENERATION_FORM)
    refs = conn.execute("""SELECT o.code FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                           WHERE t.code LIKE '%ExpressionRef' OR t.code = 'FilterInjectableRef'""").fetchall()
    used = {r[0] for r in refs}
    unused = [x[0] for x in EXPRESSIONS if x[0] not in used]
    if unused:
        raise Stop(f'expressions not referenced: {unused}')

    def codes(parent, type_code='DataFormElement'):
        return ', '.join(c[1] for c in db.children(parent, type_code))

    report += [
        f'inserted {db.inserted} rows, ids up to '
        + str(conn.execute('SELECT MAX(id) FROM app_config_object').fetchone()[0]),
        f'moved {len(db.moved)} rows: ' + ', '.join(f'{o}->{n}' for o, n in db.moved),
        f'{MODEL_FORM}: {codes(model_form)}',
        f'{MODEL_FORM}.versions: {codes(mel2["versions"], "GridTableColumn")}',
        f'{MODEL_FORM}.lenses: {codes(mel2["lenses"], "GridTableColumn")}',
        f'{MOUNT_FORM}: {codes(mount_form)}',
        f'{LENS_FORM}: {codes(lens_form)}',
        f'{VERSION_FORM}: {codes(vf)}',
        f'{GENERATION_FORM}: {codes(gf)}',
        f'{VERSION_CAPTION}: {VERSION_TEMPLATE}',
    ]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0030'").fetchone():
        raise Stop('needs V0030')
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
