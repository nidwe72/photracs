#!/usr/bin/env python3
"""V0046 Mount, generation, adapter and image format screens (lens model
update, phase B2; 2026-12-18; lenses.md L18.4, L18.6, L18.19 B2, L18.25;
decisions PM, VA, LM, OD, SH, UN, MKN).

  python3 V0046__mount_format_adapter_screens.py <db> [--dry-run]

What V0045 stored becomes visible and editable:

- mount form `cameraLensMount`: `kind` mandatory (MKN: the column is NOT
  NULL since V0045); after `flangeMm` the new `threadSize` (INPUT_STRING,
  shown only for a mount of kind THREAD: snippet mountIsThread, SH) and
  `defaultFormat` (ENTITY_SELECT over the image formats, optional, OD); after
  the years `note`; the generations table gets a Note column; at the end
  the GRID `adapters` (columns Camera mount, From, To, Note; parent
  reference `system`, row form lensAdapterForm; shown only for a mount of
  kind ADAPTER_SYSTEM: snippet mountIsAdapterSystem, reloaded on a change
  of the kind; LM).
- generation form `lensGenerationForm`: `note` at the end.
- adapter form `lensAdapterForm` (CAMERA_LENS_ADAPTER, new): `system`
  (ENTITY_SELECT over all mounts, mandatory; locked when opened from the
  mount's table), `cameraMount` (ENTITY_SELECT over all mounts,
  mandatory), `fromYear` / `toYear` (YEAR_PICKER with the year rules of
  V0017), `note`.
- model form `lensModelForm`: after `design` the new `format` (ENTITY_SELECT
  over the image formats, optional) and `imageCircleMm` (INPUT_NUMBER), OD.
- list `imageFormats` "Image Formats" in the menu group "Mounts and
  shutters" after Shutters (UN: V0045 filled 34 formats), columns Name,
  Width, Height; form `imageFormatForm` (IMAGE_FORMAT, new): `name`
  (mandatory), `widthMm`, `heightMm`, `note`.

Labels stay element codes (form layout is CW51B). New elements in the
middle of a form get their place by Db.move of the elements after them
(row id sets the order). Rows are found by code and parent, never by id;
the script checks the forms and the menu group are as V0031 / V0037 / V0041
left them and none of the new codes exists, else it stops. A real run is
refused when the ledger already holds V0046; the ledger row is written in
the same transaction. The Db helper is a copy of V0019's (ledger checksum,
L18.19).
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0046'
NAME = 'mount_format_adapter_screens'

MOUNT_FORM = 'cameraLensMount'
MOUNT_FORM_BEFORE = ['name', 'producer', 'kind', 'flangeMm', 'fromYear', 'toYear', 'generations']
MOUNT_FORM_AFTER = ['name', 'producer', 'kind', 'flangeMm', 'threadSize', 'defaultFormat', 'fromYear', 'toYear',
                    'note', 'generations', 'adapters']
GENERATION_FORM = 'lensGenerationForm'
GENERATION_FORM_BEFORE = ['mount', 'name', 'fromYear', 'toYear']
MODEL_FORM = 'lensModelForm'
MODEL_FORM_BEFORE = ['producer', 'company', 'name', 'kind', 'fromEarliest', 'fromLatest', 'fromCirca',
                     'toEarliest', 'toLatest', 'toOngoing', 'datingCertainty', 'datingReason', 'elements',
                     'groups', 'design', 'note', 'milestone', 'versions', 'lenses', 'marketPrices']
MODEL_FORM_AFTER = MODEL_FORM_BEFORE[:15] + ['format', 'imageCircleMm'] + MODEL_FORM_BEFORE[15:]
GROUP = 'grpMounts'
GROUP_BEFORE = ['cameraLensMounts', 'lensMountMappings', 'lensShutters']

ADAPTER_FORM, ADAPTER_LABEL = 'lensAdapterForm', 'Lens Adapter'
FORMAT_FORM, FORMAT_LABEL = 'imageFormatForm', 'Image Format'
VIEW, VIEW_LABEL = 'imageFormats', 'Image Formats'
IS_THREAD, IS_ADAPTER_SYSTEM = 'mountIsThread', 'mountIsAdapterSystem'

PROVIDERS = [  # (code, entity, sort fields)
    ('allImageFormats', 'IMAGE_FORMAT', ['name']),
]
RENDERERS = [  # (code, entity, template, search fields, sort fields)
    ('imageFormatCaption', 'IMAGE_FORMAT', '{{name}}', ['name'], ['name']),
]
EXISTING = [('EntityProvider', 'allCameraLensMounts'), ('EntityRenderer', 'lensMountWithProducerCaption')]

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



def kind_snippet(kind):
    return ('CameraLensMount m = (CameraLensMount) getInjectionContext().getEditorEntity();\n'
            f'setResult(m != null && m.getKind() == CameraLensMountKind.{kind});')


SUFFIX = ' (validity rule, lens model update B2)'
# (code, expression type, body, description)
EXPRESSIONS = [
    (IS_THREAD, 'INJECTABLE_SNIPPET', kind_snippet('THREAD'),
     f'{MOUNT_FORM}.threadSize: shown only for a mount of kind THREAD (lens model update B2)'),
    (IS_ADAPTER_SYSTEM, 'INJECTABLE_SNIPPET', kind_snippet('ADAPTER_SYSTEM'),
     f'{MOUNT_FORM}.adapters: shown only for a mount of kind ADAPTER_SYSTEM (lens model update B2)'),
    ('adapterFromYearValid', 'INJECTABLE_CLASS', year_body('CameraLensAdapter', 'getFromYear'),
     f'{ADAPTER_FORM}.fromYear: empty, or {FIRST_YEAR} .. next year' + SUFFIX),
    ('adapterToYearValid', 'INJECTABLE_CLASS',
     year_body('CameraLensAdapter', 'getToYear', [('fromYear', 'getFromYear')]),
     f'{ADAPTER_FORM}.toYear: empty, or {FIRST_YEAR} .. next year, and not before fromYear' + SUFFIX),
]

ADAPTER_COLUMNS = [
    ('col_cameraMount', 'cameraMount.name', 'Camera mount'),
    ('col_from', 'fromYear', 'From'),
    ('col_to', 'toYear', 'To'),
    ('col_note', 'note', 'Note'),
]
VIEW_COLUMNS = [
    ('col_name', 'name', 'Name'),
    ('col_widthMm', 'widthMm', 'Width'),
    ('col_heightMm', 'heightMm', 'Height'),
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


def grid(db, form, code, columns, parent_reference, row_form, provider_ref=None, reload_on=None, visible=None):
    g = db.insert(code, None, form, 'DataFormElement')
    db.insert('GRID', 'GRID', g, 'DataFormElementType')
    if provider_ref:
        db.insert(provider_ref, None, g, 'EntityProviderRef')
    for c_code, key, header in columns:
        c = db.insert(c_code, None, g, 'GridTableColumn')
        db.insert(key, None, c, 'GridTableColumnKey')
        db.insert(header, None, c, 'GridTableColumnHeader')
    db.insert('true', None, g, 'Editable')
    db.insert(parent_reference, None, g, 'ParentReference')
    db.insert(row_form, None, g, 'GridDataFormRef')
    if reload_on:
        db.insert(reload_on, None, g, 'ReloadOnChangeOf')
    if visible:
        v = db.insert(f'{code}_visibility', None, g, 'VisibilityRule')
        db.insert(visible, None, v, 'VisibilityExpressionRef')
    return g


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
    new = ([('DataForm', c) for c in (ADAPTER_FORM, FORMAT_FORM)] + [('ViewNode', VIEW)]
           + [('EntityProvider', p[0]) for p in PROVIDERS]
           + [('EntityRenderer', r[0]) for r in RENDERERS]
           + [('Expression', x[0]) for x in EXPRESSIONS])
    for type_code, code in new:
        if exists(type_code, code):
            raise Stop(f'{type_code} {code} exists already')
    for type_code, code in EXISTING:
        if not exists(type_code, code):
            raise Stop(f'{type_code} {code} is missing')
    mount_form = node('DataForm', MOUNT_FORM)
    mf = by_code(db, mount_form, 'DataFormElement', MOUNT_FORM_BEFORE, MOUNT_FORM)
    generation_form = node('DataForm', GENERATION_FORM)
    by_code(db, generation_form, 'DataFormElement', GENERATION_FORM_BEFORE, GENERATION_FORM)
    model_form = node('DataForm', MODEL_FORM)
    mo = by_code(db, model_form, 'DataFormElement', MODEL_FORM_BEFORE, MODEL_FORM)
    group = node('ViewNode', GROUP)
    by_code(db, group, 'ViewNode', GROUP_BEFORE, GROUP)
    for code, entity in ((MOUNT_FORM, 'CAMERA_LENS_MOUNT'), (GENERATION_FORM, 'CAMERA_LENS_MOUNT_GENERATION'),
                         (MODEL_FORM, 'CAMERA_LENS_MODEL')):
        if child_value(db, node('DataForm', code), 'DataFormEntityType') != entity:
            raise Stop(f'{code}: entity is not {entity}')
    if db.children(mf['kind'], 'Mandatory'):
        raise Stop(f'{MOUNT_FORM}.kind is mandatory already')
    gen_grid = mf['generations']
    by_code(db, gen_grid, 'GridTableColumn', ['col_name', 'col_from', 'col_to'], f'{MOUNT_FORM}.generations')
    counts = (conn.execute('SELECT COUNT(*) FROM image_format').fetchone()[0],
              conn.execute('SELECT COUNT(*) FROM camera_lens_mount WHERE kind IS NULL').fetchone()[0])
    if counts != (34, 0):
        raise Stop(f'expected 34 image formats and no mount without kind (V0045), found {counts}')

    # ── expressions, providers and renderers (under the root) ──
    for code, expr_type, body, description in EXPRESSIONS:
        expression(db, root, code, expr_type, body, description)
    for code, entity, sorts in PROVIDERS:
        provider(db, root, code, entity, sorts)
    for code, entity, template, search, sorts in RENDERERS:
        renderer(db, root, code, entity, template, search, sorts)

    # ── the adapter form ──
    af = new_form(db, root, ADAPTER_FORM, 'CAMERA_LENS_ADAPTER', ADAPTER_LABEL)
    entity_select(db, af, 'system', 'allCameraLensMounts', 'lensMountWithProducerCaption')
    entity_select(db, af, 'cameraMount', 'allCameraLensMounts', 'lensMountWithProducerCaption')
    years(db, af, 'adapterFromYearValid', 'adapterToYearValid')
    element(db, af, 'note', 'INPUT_STRING')

    # ── the mount form ──
    db.insert('true', None, mf['kind'], 'Mandatory')
    ts = element(db, mount_form, 'threadSize', 'INPUT_STRING')
    v = db.insert('threadSize_visibility', None, ts, 'VisibilityRule')
    db.insert(IS_THREAD, None, v, 'VisibilityExpressionRef')
    optional_select(db, mount_form, 'defaultFormat', 'allImageFormats', 'imageFormatCaption')
    db.move(mf['fromYear'])
    db.move(mf['toYear'])
    element(db, mount_form, 'note', 'INPUT_STRING')
    gen_grid = db.move(gen_grid)
    c = db.insert('col_note', None, gen_grid, 'GridTableColumn')
    db.insert('note', None, c, 'GridTableColumnKey')
    db.insert('Note', None, c, 'GridTableColumnHeader')
    grid(db, mount_form, 'adapters', ADAPTER_COLUMNS, 'system', ADAPTER_FORM, reload_on='kind',
         visible=IS_ADAPTER_SYSTEM)

    # ── the generation form ──
    element(db, generation_form, 'note', 'INPUT_STRING')

    # ── the model form (OD) ──
    optional_select(db, model_form, 'format', 'allImageFormats', 'imageFormatCaption')
    element(db, model_form, 'imageCircleMm', 'INPUT_NUMBER')
    for code in MODEL_FORM_BEFORE[15:]:
        db.move(mo[code])

    # ── the image format form and list (UN) ──
    ff = new_form(db, root, FORMAT_FORM, 'IMAGE_FORMAT', FORMAT_LABEL)
    element(db, ff, 'name', 'INPUT_STRING', mandatory=True)
    element(db, ff, 'widthMm', 'INPUT_NUMBER')
    element(db, ff, 'heightMm', 'INPUT_NUMBER')
    element(db, ff, 'note', 'INPUT_STRING')
    vn = db.insert(VIEW, None, group, 'ViewNode')
    db.insert(f'{VIEW}_type', 'ENTITY_LIST', vn, 'ViewNodeType')
    db.insert(VIEW_LABEL, None, vn, 'ViewNodeLabel')
    db.insert('allImageFormats', None, vn, 'ViewNodeProviderRef')
    db.insert(FORMAT_FORM, None, vn, 'ViewNodeDataFormRef')
    for c_code, key, header in VIEW_COLUMNS:
        c = db.insert(c_code, None, vn, 'TableColumn')
        db.insert(key, None, c, 'TableColumnKey')
        db.insert(header, None, c, 'TableColumnHeader')

    # ── the result, read back ──
    mf2 = by_code(db, mount_form, 'DataFormElement', MOUNT_FORM_AFTER, f'{MOUNT_FORM} after')
    if not db.children(mf2['kind'], 'Mandatory'):
        raise Stop(f'{MOUNT_FORM}.kind is not mandatory')
    by_code(db, mf2['generations'], 'GridTableColumn', ['col_name', 'col_from', 'col_to', 'col_note'],
            f'{MOUNT_FORM}.generations after')
    by_code(db, generation_form, 'DataFormElement', GENERATION_FORM_BEFORE + ['note'], f'{GENERATION_FORM} after')
    by_code(db, model_form, 'DataFormElement', MODEL_FORM_AFTER, f'{MODEL_FORM} after')
    by_code(db, group, 'ViewNode', GROUP_BEFORE + [VIEW], f'{GROUP} after')
    by_code(db, af, 'DataFormElement', ['system', 'cameraMount', 'fromYear', 'toYear', 'note'], ADAPTER_FORM)
    by_code(db, ff, 'DataFormElement', ['name', 'widthMm', 'heightMm', 'note'], FORMAT_FORM)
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
        f'{MOUNT_FORM}: {codes(mount_form)}',
        f'{GENERATION_FORM}: {codes(generation_form)}',
        f'{MODEL_FORM}: {codes(model_form)}',
        f'{GROUP}: {codes(group, "ViewNode")}',
        f'{ADAPTER_FORM}: {codes(af)}',
        f'{FORMAT_FORM}: {codes(ff)}',
    ]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0045'").fetchone():
        raise Stop('needs V0045')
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
