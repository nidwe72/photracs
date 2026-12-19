#!/usr/bin/env python3
"""V0037 Shutter screens (lens model update, phase A4b; 2026-12-17;
lenses.md L18.8, L18.19; decisions SH, US, SR, USP, WM; review 10 F12).

  python3 V0037__shutter_screens.py <db> [--dry-run]

What V0036 stored becomes visible and editable:

- lens form `lensForm`: GRID `shutterOptions` at the end (columns Shutter
  size.shutter.name, Size size.size, From, To, Certainty; parent reference
  `lens`, row form lensShutterOptionForm). Shown only for a lens on a mount
  of kind SHUTTER: visibility snippet lensHasShutterMount on mount.kind; the
  table reloads on a change of mount, so choosing another mount shows or
  hides it.
- option form `lensShutterOptionForm` (CAMERA_LENS_SHUTTER_OPTION, new):
  `lens` (ENTITY_SELECT, mandatory; locked when opened from the lens's
  table), `size` (ENTITY_SELECT, mandatory, every shutter size as
  "shutter · size"), `fromYear` / `toYear` (YEAR_PICKER with the year rules
  of V0017), `certainty` (SELECT, mandatory; UNKNOWN by default).
- list `lensShutters` "Shutters" in the menu group "Mounts and shutters"
  (grpMounts, after the mount assignments; A0): columns Producer, Name,
  From year, To year; form `lensShutterForm` (CAMERA_LENS_SHUTTER, new):
  `producer` (ENTITY_SELECT over the shutter-producer roles, mandatory,
  USP), `name` (mandatory), `fromYear` / `toYear`, and the GRID `sizes`
  (columns Size, Cell thread; parent reference `shutter`, row form
  lensShutterSizeForm).
- size form `lensShutterSizeForm` (CAMERA_LENS_SHUTTER_SIZE, new): `shutter`
  (ENTITY_SELECT, mandatory; locked when opened from the sizes table),
  `size` (mandatory), `cellThread`.
- company form `companyForm`: GRID `shutterRoles` after `lensRoles`
  (columns "Shutters from", To; parent reference `company`, row form
  shutterProducerForm), the role beside the camera and lens roles (WM).
- role form `shutterProducerForm` (CAMERA_LENS_SHUTTER_PRODUCER, new):
  `company` (ENTITY_SELECT, mandatory; locked when opened from the company
  form), `fromYear` / `toYear` with the year rules.

Labels stay element codes (form layout is CW51B). Rows are found by code
and parent, never by id (ids differ between dev and snapshot); the script
checks the forms and the menu group are as V0023 / V0033 / V0035 left them
and none of the new codes exists, else it stops. A real run is refused when
the ledger already holds V0037; the ledger row is written in the same
transaction. The Db helper is a copy of V0019's (ledger checksum, L18.19).
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0037'
NAME = 'shutter_screens'

LENS_FORM = 'lensForm'
LENS_FORM_BEFORE = ['model', 'company', 'version', 'mount', 'generation', 'focalKind', 'focalFrom', 'focalTo',
                    'apertureFrom', 'apertureTo', 'applicationArea', 'fromYear', 'toYear', 'mountCertainty']
COMPANY_FORM = 'companyForm'
COMPANY_FORM_BEFORE = ['name', 'fullName', 'foundedYear', 'closedYear', 'names', 'cameraRoles', 'lensRoles']
GROUP = 'grpMounts'
GROUP_BEFORE = ['cameraLensMounts', 'lensMountMappings']

OPTION_FORM, OPTION_LABEL = 'lensShutterOptionForm', 'Shutter Option'
SHUTTER_FORM, SHUTTER_LABEL = 'lensShutterForm', 'Shutter'
SIZE_FORM, SIZE_LABEL = 'lensShutterSizeForm', 'Shutter Size'
ROLE_FORM, ROLE_LABEL = 'shutterProducerForm', 'Shutter Producer'
VIEW, VIEW_LABEL = 'lensShutters', 'Shutters'
VISIBLE = 'lensHasShutterMount'

# providers: (code, entity, sort fields)
PROVIDERS = [
    ('allLensShutters', 'CAMERA_LENS_SHUTTER', ['producer.company.name', 'name']),
    ('allShutterSizes', 'CAMERA_LENS_SHUTTER_SIZE', ['shutter.name', 'size']),
    ('allShutterProducers', 'CAMERA_LENS_SHUTTER_PRODUCER', ['company.name']),
    ('shutterRolesOfCompany', 'CAMERA_LENS_SHUTTER_PRODUCER', ['fromYear']),
]
# renderers: (code, entity, template, search fields, sort fields)
RENDERERS = [
    ('lensShutterCaption', 'CAMERA_LENS_SHUTTER', '{{name}}{{#producer.company}} ({{producer.company.name}}){{/producer.company}}',
     ['name'], ['name']),
    ('shutterSizeCaption', 'CAMERA_LENS_SHUTTER_SIZE', '{{shutter.name}} · {{size}}', ['shutter.name', 'size'],
     ['shutter.name', 'size']),
    ('shutterProducerCaption', 'CAMERA_LENS_SHUTTER_PRODUCER', '{{company.name}}', ['company.name'],
     ['company.name']),
]
# reused, must exist
EXISTING = [('EntityProvider', 'lensesByProducer'), ('EntityRenderer', 'lensCaption'),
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


VISIBILITY_BODY = ('CameraLens l = (CameraLens) getInjectionContext().getEditorEntity();\n'
                   'setResult(l != null && l.getMount() != null\n'
                   '        && l.getMount().getKind() == CameraLensMountKind.SHUTTER);')

SUFFIX = ' (validity rule, lens model update A4b)'
# (code, expression type, body, description)
EXPRESSIONS = [
    (VISIBLE, 'INJECTABLE_SNIPPET', VISIBILITY_BODY,
     f'{LENS_FORM}.shutterOptions: shown only for a lens on a mount of kind SHUTTER (lens model update A4b)'),
    ('shutterOptionFromYearValid', 'INJECTABLE_CLASS', year_body('CameraLensShutterOption', 'getFromYear'),
     f'{OPTION_FORM}.fromYear: empty, or {FIRST_YEAR} .. next year' + SUFFIX),
    ('shutterOptionToYearValid', 'INJECTABLE_CLASS',
     year_body('CameraLensShutterOption', 'getToYear', [('fromYear', 'getFromYear')]),
     f'{OPTION_FORM}.toYear: empty, or {FIRST_YEAR} .. next year, and not before fromYear' + SUFFIX),
    ('shutterFromYearValid', 'INJECTABLE_CLASS', year_body('CameraLensShutter', 'getFromYear'),
     f'{SHUTTER_FORM}.fromYear: empty, or {FIRST_YEAR} .. next year' + SUFFIX),
    ('shutterToYearValid', 'INJECTABLE_CLASS',
     year_body('CameraLensShutter', 'getToYear', [('fromYear', 'getFromYear')]),
     f'{SHUTTER_FORM}.toYear: empty, or {FIRST_YEAR} .. next year, and not before fromYear' + SUFFIX),
    ('shutterProducerFromYearValid', 'INJECTABLE_CLASS', year_body('CameraLensShutterProducer', 'getFromYear'),
     f'{ROLE_FORM}.fromYear: empty, or {FIRST_YEAR} .. next year' + SUFFIX),
    ('shutterProducerToYearValid', 'INJECTABLE_CLASS',
     year_body('CameraLensShutterProducer', 'getToYear', [('fromYear', 'getFromYear')]),
     f'{ROLE_FORM}.toYear: empty, or {FIRST_YEAR} .. next year, and not before fromYear' + SUFFIX),
]

# grids: (code, key, header)
OPTION_COLUMNS = [
    ('col_shutter', 'size.shutter.name', 'Shutter'),
    ('col_size', 'size.size', 'Size'),
    ('col_from', 'fromYear', 'From'),
    ('col_to', 'toYear', 'To'),
    ('col_certainty', 'certainty', 'Certainty'),
]
SIZE_COLUMNS = [
    ('col_size', 'size', 'Size'),
    ('col_cellThread', 'cellThread', 'Cell thread'),
]
ROLE_COLUMNS = [
    ('col_from', 'fromYear', 'Shutters from'),
    ('col_to', 'toYear', 'To'),
]
VIEW_COLUMNS = [
    ('col_producer', 'producer.company.name', 'Producer'),
    ('col_name', 'name', 'Name'),
    ('col_fromYear', 'fromYear', 'From year'),
    ('col_toYear', 'toYear', 'To year'),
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

    # ── the state before: as V0023 / V0033 / V0035 left it, none of the new codes ──
    new = ([('DataForm', c) for c in (OPTION_FORM, SHUTTER_FORM, SIZE_FORM, ROLE_FORM)]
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
    lens_form = node('DataForm', LENS_FORM)
    by_code(db, lens_form, 'DataFormElement', LENS_FORM_BEFORE, LENS_FORM)
    company_form = node('DataForm', COMPANY_FORM)
    by_code(db, company_form, 'DataFormElement', COMPANY_FORM_BEFORE, COMPANY_FORM)
    group = node('ViewNode', GROUP)
    by_code(db, group, 'ViewNode', GROUP_BEFORE, GROUP)
    if child_value(db, group, 'ViewNodeLabel') != 'Mounts and shutters':
        raise Stop(f'{GROUP}: label is not "Mounts and shutters"')
    for code, entity in ((LENS_FORM, 'CAMERA_LENS'), (COMPANY_FORM, 'PHOTO_EQUIPMENT_COMPANY')):
        if child_value(db, node('DataForm', code), 'DataFormEntityType') != entity:
            raise Stop(f'{code}: entity is not {entity}')
    shutter_mounts = conn.execute("SELECT COUNT(*) FROM camera_lens_mount WHERE kind = 'SHUTTER'").fetchone()[0]
    options = conn.execute('SELECT COUNT(*) FROM camera_lens_shutter_option').fetchone()[0]
    if (shutter_mounts, options) != (1, 625):
        raise Stop(f'expected 1 mount of kind SHUTTER and 625 options (V0036), found {shutter_mounts} / {options}')

    # ── expressions, providers and renderers (under the root) ──
    for code, expr_type, body, description in EXPRESSIONS:
        expression(db, root, code, expr_type, body, description)
    for code, entity, sorts in PROVIDERS:
        provider(db, root, code, entity, sorts)
    for code, entity, template, search, sorts in RENDERERS:
        renderer(db, root, code, entity, template, search, sorts)

    # ── the option form and the option table on the lens form ──
    of = new_form(db, root, OPTION_FORM, 'CAMERA_LENS_SHUTTER_OPTION', OPTION_LABEL)
    entity_select(db, of, 'lens', 'lensesByProducer', 'lensCaption')
    entity_select(db, of, 'size', 'allShutterSizes', 'shutterSizeCaption')
    years(db, of, 'shutterOptionFromYearValid', 'shutterOptionToYearValid')
    element(db, of, 'certainty', 'SELECT', mandatory=True)
    grid(db, lens_form, 'shutterOptions', OPTION_COLUMNS, 'lens', OPTION_FORM, reload_on='mount', visible=VISIBLE)

    # ── the size form, the shutter form with its sizes table, the Shutters list ──
    zf = new_form(db, root, SIZE_FORM, 'CAMERA_LENS_SHUTTER_SIZE', SIZE_LABEL)
    entity_select(db, zf, 'shutter', 'allLensShutters', 'lensShutterCaption')
    element(db, zf, 'size', 'INPUT_STRING', mandatory=True)
    element(db, zf, 'cellThread', 'INPUT_STRING')
    sf = new_form(db, root, SHUTTER_FORM, 'CAMERA_LENS_SHUTTER', SHUTTER_LABEL)
    entity_select(db, sf, 'producer', 'allShutterProducers', 'shutterProducerCaption')
    element(db, sf, 'name', 'INPUT_STRING', mandatory=True)
    years(db, sf, 'shutterFromYearValid', 'shutterToYearValid')
    grid(db, sf, 'sizes', SIZE_COLUMNS, 'shutter', SIZE_FORM)
    v = db.insert(VIEW, None, group, 'ViewNode')
    db.insert(f'{VIEW}_type', 'ENTITY_LIST', v, 'ViewNodeType')
    db.insert(VIEW_LABEL, None, v, 'ViewNodeLabel')
    db.insert('allLensShutters', None, v, 'ViewNodeProviderRef')
    db.insert(SHUTTER_FORM, None, v, 'ViewNodeDataFormRef')
    for c_code, key, header in VIEW_COLUMNS:
        c = db.insert(c_code, None, v, 'TableColumn')
        db.insert(key, None, c, 'TableColumnKey')
        db.insert(header, None, c, 'TableColumnHeader')

    # ── the role form and the role table on the company form (WM, USP) ──
    rf = new_form(db, root, ROLE_FORM, 'CAMERA_LENS_SHUTTER_PRODUCER', ROLE_LABEL)
    entity_select(db, rf, 'company', 'allCompanies', 'companyName')
    years(db, rf, 'shutterProducerFromYearValid', 'shutterProducerToYearValid')
    grid(db, company_form, 'shutterRoles', ROLE_COLUMNS, 'company', ROLE_FORM, provider_ref='shutterRolesOfCompany')

    # ── the result, read back ──
    by_code(db, lens_form, 'DataFormElement', LENS_FORM_BEFORE + ['shutterOptions'], f'{LENS_FORM} after')
    by_code(db, company_form, 'DataFormElement', COMPANY_FORM_BEFORE + ['shutterRoles'], f'{COMPANY_FORM} after')
    by_code(db, group, 'ViewNode', GROUP_BEFORE + [VIEW], f'{GROUP} after')
    by_code(db, of, 'DataFormElement', ['lens', 'size', 'fromYear', 'toYear', 'certainty'], OPTION_FORM)
    by_code(db, sf, 'DataFormElement', ['producer', 'name', 'fromYear', 'toYear', 'sizes'], SHUTTER_FORM)
    by_code(db, zf, 'DataFormElement', ['shutter', 'size', 'cellThread'], SIZE_FORM)
    by_code(db, rf, 'DataFormElement', ['company', 'fromYear', 'toYear'], ROLE_FORM)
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
        f'inserted {db.inserted} rows, ids up to '
        + str(conn.execute('SELECT MAX(id) FROM app_config_object').fetchone()[0]),
        f'{LENS_FORM}: {codes(lens_form)}',
        f'{COMPANY_FORM}: {codes(company_form)}',
        f'{GROUP}: {codes(group, "ViewNode")}',
        f'{OPTION_FORM}: {codes(of)}',
        f'{SHUTTER_FORM}: {codes(sf)}',
        f'{SIZE_FORM}: {codes(zf)}',
        f'{ROLE_FORM}: {codes(rf)}',
    ]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0036'").fetchone():
        raise Stop('needs V0036')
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
