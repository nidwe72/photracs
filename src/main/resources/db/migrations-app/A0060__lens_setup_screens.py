#!/usr/bin/env python3
"""V0060 The lens setup on the screens (lens model update, phase B9;
2026-12-18; lenses.md L18.10, L18.19 B9, L18.25, L18.33; decisions LS, UR).

  python3 V0060__lens_setup_screens.py <db> [--dry-run]

What V0059 stored becomes visible and editable (UR: editable after the
import; L18.25 "Construction: features, patents, models using it, surfaces,
aspherics, zoom positions and gaps"):

- construction form `constructionForm`: after the read-only table `models`
  come the GRIDs `surfaces` (No., Radius, Thickness, nd, vd, Semi-diameter,
  Stop, Mirror, Conic; parent reference `construction`, provider
  surfacesOfConstruction, row form constructionSurfaceForm) and
  `zoomPositions` (Position, Focal, Back focus, f-number; provider
  zoomPositionsOfConstruction, row form zoomPositionForm).
- row form `constructionSurfaceForm` (CAMERA_LENS_SURFACE): construction
  (locked from the table), surfaceIndex (mandatory), radius, thickness, nd,
  vd, semiDiameter, stop, mirror, conic, extra, then the GRID
  `asphericCoefficients` (Power, Coefficient; row form asphericCoefficientForm).
- row form `asphericCoefficientForm` (CAMERA_LENS_ASPHERIC_COEFFICIENT):
  surface, power and coefficient (both mandatory).
- row form `zoomPositionForm` (CAMERA_LENS_ZOOM_POSITION): construction,
  position (mandatory), focal, backFocus, fNumber, then the GRID `gaps`
  (After surface, Distance; row form zoomGapForm).
- row form `zoomGapForm` (CAMERA_LENS_ZOOM_GAP): zoomPosition, surfaceIndex
  and distance (both mandatory).

No list of its own (the setup belongs to its construction). Labels stay
element codes (form layout is CW51B). Rows are found by code and parent,
never by id; the script checks the construction form is as V0057 left it and
none of the new codes exists, else it stops. A real run is refused when the
ledger already holds V0060; the ledger row is written in the same
transaction. The Db helper is a copy of V0019's (ledger checksum, L18.19).
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0060'
NAME = 'lens_setup_screens'

CONSTRUCTION_FORM = 'constructionForm'
CONSTRUCTION_FORM_BEFORE = ['name', 'elementCount', 'groupCount', 'type', 'typeCertainty', 'designer', 'note',
                            'features', 'patents', 'models']
CONSTRUCTION_FORM_AFTER = CONSTRUCTION_FORM_BEFORE + ['surfaces', 'zoomPositions']
SURFACE_FORM, SURFACE_LABEL = 'constructionSurfaceForm', 'Surface'
COEFFICIENT_FORM, COEFFICIENT_LABEL = 'asphericCoefficientForm', 'Aspheric Coefficient'
POSITION_FORM, POSITION_LABEL = 'zoomPositionForm', 'Zoom Position'
GAP_FORM, GAP_LABEL = 'zoomGapForm', 'Zoom Gap'

PROVIDERS = [  # (code, entity, sort fields)
    ('allSurfaces', 'CAMERA_LENS_SURFACE', ['construction.name', 'surfaceIndex']),
    ('allZoomPositions', 'CAMERA_LENS_ZOOM_POSITION', ['construction.name', 'position']),
    ('surfacesOfConstruction', 'CAMERA_LENS_SURFACE', ['surfaceIndex']),
    ('zoomPositionsOfConstruction', 'CAMERA_LENS_ZOOM_POSITION', ['position']),
    ('coefficientsOfSurface', 'CAMERA_LENS_ASPHERIC_COEFFICIENT', ['power']),
    ('gapsOfZoomPosition', 'CAMERA_LENS_ZOOM_GAP', ['surfaceIndex']),
]
RENDERERS = [  # (code, entity, template, search fields, sort fields)
    ('surfaceCaption', 'CAMERA_LENS_SURFACE', '{{construction.name}} · surface {{surfaceIndex}}',
     ['construction.name'], ['construction.name', 'surfaceIndex']),
    ('zoomPositionCaption', 'CAMERA_LENS_ZOOM_POSITION', '{{construction.name}} · position {{position}}',
     ['construction.name'], ['construction.name', 'position']),
]
EXISTING = [('EntityProvider', 'allConstructions'), ('EntityRenderer', 'constructionName')]

SURFACE_COLUMNS = [  # (code, key, header, renderer)
    ('col_index', 'surfaceIndex', 'No.', None), ('col_radius', 'radius', 'Radius', None),
    ('col_thickness', 'thickness', 'Thickness', None), ('col_nd', 'nd', 'nd', None), ('col_vd', 'vd', 'vd', None),
    ('col_semiDiameter', 'semiDiameter', 'Semi-diameter', None), ('col_stop', 'stop', 'Stop', None),
    ('col_mirror', 'mirror', 'Mirror', None), ('col_conic', 'conic', 'Conic', None),
]
POSITION_COLUMNS = [('col_position', 'position', 'Position', None), ('col_focal', 'focal', 'Focal', None),
                    ('col_backFocus', 'backFocus', 'Back focus', None), ('col_fNumber', 'fNumber', 'f-number', None)]
COEFFICIENT_COLUMNS = [('col_power', 'power', 'Power', None), ('col_coefficient', 'coefficient', 'Coefficient', None)]
GAP_COLUMNS = [('col_surface', 'surfaceIndex', 'After surface', None), ('col_distance', 'distance', 'Distance', None)]


class Stop(Exception):
    pass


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
    new = ([('DataForm', c) for c in (SURFACE_FORM, COEFFICIENT_FORM, POSITION_FORM, GAP_FORM)]
           + [('EntityProvider', p[0]) for p in PROVIDERS]
           + [('EntityRenderer', r[0]) for r in RENDERERS])
    for type_code, code in new:
        if exists(type_code, code):
            raise Stop(f'{type_code} {code} exists already')
    for type_code, code in EXISTING:
        if not exists(type_code, code):
            raise Stop(f'{type_code} {code} is missing')
    cf = node('DataForm', CONSTRUCTION_FORM)
    by_code(db, cf, 'DataFormElement', CONSTRUCTION_FORM_BEFORE, CONSTRUCTION_FORM)
    if child_value(db, cf, 'DataFormEntityType') != 'CAMERA_LENS_CONSTRUCTION':
        raise Stop(f'{CONSTRUCTION_FORM}: entity is not CAMERA_LENS_CONSTRUCTION')
    counts = tuple(conn.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in (
        'camera_lens_surface', 'camera_lens_aspheric_coefficient', 'camera_lens_zoom_position',
        'camera_lens_zoom_gap'))
    if counts != (28733, 9391, 2356, 9430):
        raise Stop(f'expected 28733 surfaces, 9391 coefficients, 2356 zoom positions, 9430 gaps (V0059), '
                   f'found {counts}')

    # ── providers and renderers (under the root) ──
    for code, entity, sorts in PROVIDERS:
        provider(db, root, code, entity, sorts)
    for code, entity, template, search, sorts in RENDERERS:
        renderer(db, root, code, entity, template, search, sorts)

    # ── row forms ──
    af = new_form(db, root, COEFFICIENT_FORM, 'CAMERA_LENS_ASPHERIC_COEFFICIENT', COEFFICIENT_LABEL)
    entity_select(db, af, 'surface', 'allSurfaces', 'surfaceCaption')
    element(db, af, 'power', 'INPUT_NUMBER', mandatory=True)
    element(db, af, 'coefficient', 'INPUT_NUMBER', mandatory=True)
    sf = new_form(db, root, SURFACE_FORM, 'CAMERA_LENS_SURFACE', SURFACE_LABEL)
    entity_select(db, sf, 'construction', 'allConstructions', 'constructionName')
    element(db, sf, 'surfaceIndex', 'INPUT_NUMBER', mandatory=True)
    for code in ('radius', 'thickness', 'nd', 'vd', 'semiDiameter'):
        element(db, sf, code, 'INPUT_NUMBER')
    checkbox(db, sf, 'stop')
    checkbox(db, sf, 'mirror')
    element(db, sf, 'conic', 'INPUT_NUMBER')
    element(db, sf, 'extra', 'INPUT_STRING')
    table(db, sf, 'asphericCoefficients', COEFFICIENT_COLUMNS, 'surface', COEFFICIENT_FORM, 'coefficientsOfSurface')
    gf = new_form(db, root, GAP_FORM, 'CAMERA_LENS_ZOOM_GAP', GAP_LABEL)
    entity_select(db, gf, 'zoomPosition', 'allZoomPositions', 'zoomPositionCaption')
    element(db, gf, 'surfaceIndex', 'INPUT_NUMBER', mandatory=True)
    element(db, gf, 'distance', 'INPUT_NUMBER', mandatory=True)
    pf = new_form(db, root, POSITION_FORM, 'CAMERA_LENS_ZOOM_POSITION', POSITION_LABEL)
    entity_select(db, pf, 'construction', 'allConstructions', 'constructionName')
    element(db, pf, 'position', 'INPUT_NUMBER', mandatory=True)
    for code in ('focal', 'backFocus', 'fNumber'):
        element(db, pf, code, 'INPUT_NUMBER')
    table(db, pf, 'gaps', GAP_COLUMNS, 'zoomPosition', GAP_FORM, 'gapsOfZoomPosition')

    # ── the construction form: the setup tables after the models ──
    table(db, cf, 'surfaces', SURFACE_COLUMNS, 'construction', SURFACE_FORM, 'surfacesOfConstruction')
    table(db, cf, 'zoomPositions', POSITION_COLUMNS, 'construction', POSITION_FORM, 'zoomPositionsOfConstruction')

    # ── the result, read back ──
    by_code(db, cf, 'DataFormElement', CONSTRUCTION_FORM_AFTER, f'{CONSTRUCTION_FORM} after')
    by_code(db, sf, 'DataFormElement', ['construction', 'surfaceIndex', 'radius', 'thickness', 'nd', 'vd',
                                        'semiDiameter', 'stop', 'mirror', 'conic', 'extra', 'asphericCoefficients'],
            SURFACE_FORM)
    by_code(db, pf, 'DataFormElement', ['construction', 'position', 'focal', 'backFocus', 'fNumber', 'gaps'],
            POSITION_FORM)
    refs = conn.execute("""SELECT o.code FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                           WHERE t.code IN ('EntityProviderRef', 'EntityRendererRef', 'ViewNodeProviderRef',
                           'GridTableColumnRendererRef', 'GridDataFormRef')""").fetchall()
    used = {r[0] for r in refs}
    unused = [c for c in [p[0] for p in PROVIDERS] + [r[0] for r in RENDERERS]
              + [SURFACE_FORM, COEFFICIENT_FORM, POSITION_FORM, GAP_FORM] if c not in used]
    if unused:
        raise Stop(f'not referenced: {unused}')

    def codes(parent, type_code='DataFormElement'):
        return ', '.join(c[1] for c in db.children(parent, type_code))

    report += [
        f'inserted {db.inserted} rows, moved {len(db.moved)}, ids up to '
        + str(conn.execute('SELECT MAX(id) FROM app_config_object').fetchone()[0]),
        f'{CONSTRUCTION_FORM}: {codes(cf)}',
        f'{SURFACE_FORM}: {codes(sf)}',
        f'{POSITION_FORM}: {codes(pf)}',
    ]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0059'").fetchone():
        raise Stop('needs V0059')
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
