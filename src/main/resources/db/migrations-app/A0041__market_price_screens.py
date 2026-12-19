#!/usr/bin/env python3
"""V0041 Market price screens and the Sources list (lens model update,
phase B5; 2026-12-17; lenses.md L18.13, L18.16, L18.19 B5, L18.25;
decisions MU, UR, UN).

  python3 V0041__market_price_screens.py <db> [--dry-run]

What V0040 stored becomes visible and editable:

- model form `lensModelForm`: GRID `marketPrices` at the end (columns Date
  priceDate, Low, High, Currency, Version versionText, Source
  source.title; sorted by date by the provider marketPricesOfModel; parent
  reference `model`, row form lensMarketPriceForm); "market prices
  (editable, UR)" of the L18.25 table.
- price form `lensMarketPriceForm` (CAMERA_LENS_MARKET_PRICE, new): `model`
  (ENTITY_SELECT, mandatory; locked when opened from the model's table),
  `low` / `high` (INPUT_NUMBER, mandatory; low at least 0, high not below
  low), `currency` (mandatory), `priceDate` (text, empty or a real date
  YYYY-MM-DD), `versionText`, `source` (ENTITY_SELECT over all sources,
  optional).
- menu group `grpSources` "Sources" (decision UN: a list comes with the
  phase that fills it; V0040 stored 3,765 sources) before "Cameras" (the
  group order of UN: … Companies, Sources, Cameras); only the group row of
  grpCameras gets a new id above all others, its lists keep theirs. In it
  the list `sources` "Sources" (columns Title, Kind, Link; provider
  allSources by title) with the form `sourceForm` (SOURCE, new): `title`,
  `author`, `link`, `kind` (SELECT over the source kinds of SK).

Labels stay element codes (form layout is CW51B). Rows are found by code
and parent, never by id (ids differ between dev and snapshot); the script
checks the model form, the root views and V0040's data are as expected and
none of the new codes exists, else it stops. A real run is refused when the
ledger already holds V0041; the ledger row is written in the same
transaction. The Db helper is a copy of V0019's (ledger checksum, L18.19).
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0041'
NAME = 'market_price_screens'

MODEL_FORM = 'lensModelForm'
MODEL_FORM_BEFORE = ['producer', 'company', 'name', 'kind', 'fromEarliest', 'fromLatest', 'fromCirca',
                     'toEarliest', 'toLatest', 'toOngoing', 'datingCertainty', 'datingReason', 'elements',
                     'groups', 'design', 'note', 'milestone', 'versions', 'lenses']
PRICE_FORM, PRICE_LABEL = 'lensMarketPriceForm', 'Market Price'
SOURCE_FORM, SOURCE_LABEL = 'sourceForm', 'Source'
GROUP, GROUP_LABEL = 'grpSources', 'Sources'
VIEW, VIEW_LABEL = 'sources', 'Sources'
ROOT_VIEWS_BEFORE = ['grpLenses', 'grpMounts', 'grpCompanies', 'grpCameras']

PROVIDERS = [  # (code, entity, [(sort field, direction)])
    ('marketPricesOfModel', 'CAMERA_LENS_MARKET_PRICE', [('priceDate', 'ASC'), ('low', 'ASC')]),
    ('allSources', 'SOURCE', [('title', 'ASC')]),
]
RENDERERS = [  # (code, entity, template, search fields, sort fields)
    ('sourceCaption', 'SOURCE', '{{title}}', ['title', 'link'], ['title']),
]
EXISTING = [('EntityProvider', 'allLensModels'), ('EntityRenderer', 'lensModelCaption')]

PRICE = 'CameraLensMarketPrice'
LOW_BODY = '\n'.join([
    'private String message;',
    '',
    '@Override',
    'public void execute() {',
    f'    {PRICE} r = ({PRICE}) getInjectionContext().getEditorEntity();',
    '    Integer low = r == null ? null : r.getLow();',
    '    if (low != null && low.intValue() < 0) {',
    '        message = "Must be 0 or more.";',
    '        setResult(false);',
    '        return;',
    '    }',
    '    setResult(true);',
    '}',
    '',
    '@Override',
    'public String getMessage() { return message; }',
])
HIGH_BODY = '\n'.join([
    'private String message;',
    '',
    '@Override',
    'public void execute() {',
    f'    {PRICE} r = ({PRICE}) getInjectionContext().getEditorEntity();',
    '    Integer high = r == null ? null : r.getHigh();',
    '    Integer low = r == null ? null : r.getLow();',
    '    if (high != null && low != null && high.intValue() < low.intValue()) {',
    '        message = "Must not be below low.";',
    '        setResult(false);',
    '        return;',
    '    }',
    '    setResult(true);',
    '}',
    '',
    '@Override',
    'public String getMessage() { return message; }',
])
DATE_BODY = '\n'.join([
    'private String message;',
    '',
    '@Override',
    'public void execute() {',
    f'    {PRICE} r = ({PRICE}) getInjectionContext().getEditorEntity();',
    '    String d = r == null ? null : r.getPriceDate();',
    '    if (d == null || d.trim().isEmpty()) { setResult(true); return; }',
    '    boolean ok = d.matches("\\\\d{4}-\\\\d{2}-\\\\d{2}");',
    '    if (ok) {',
    '        try {',
    '            java.time.LocalDate.parse(d);',
    '        } catch (RuntimeException e) {',
    '            ok = false;',
    '        }',
    '    }',
    '    if (!ok) message = "Must be a date YYYY-MM-DD.";',
    '    setResult(ok);',
    '}',
    '',
    '@Override',
    'public String getMessage() { return message; }',
])
SUFFIX = ' (validity rule, lens model update B5)'
EXPRESSIONS = [
    ('marketPriceLowValid', 'INJECTABLE_CLASS', LOW_BODY, f'{PRICE_FORM}.low: empty or 0 and more' + SUFFIX),
    ('marketPriceHighValid', 'INJECTABLE_CLASS', HIGH_BODY, f'{PRICE_FORM}.high: not below low' + SUFFIX),
    ('marketPriceDateValid', 'INJECTABLE_CLASS', DATE_BODY,
     f'{PRICE_FORM}.priceDate: empty or a date YYYY-MM-DD' + SUFFIX),
]

PRICE_COLUMNS = [
    ('col_date', 'priceDate', 'Date'),
    ('col_low', 'low', 'Low'),
    ('col_high', 'high', 'High'),
    ('col_currency', 'currency', 'Currency'),
    ('col_version', 'versionText', 'Version'),
    ('col_source', 'source.title', 'Source'),
]
VIEW_COLUMNS = [
    ('col_title', 'title', 'Title'),
    ('col_kind', 'kind', 'Kind'),
    ('col_link', 'link', 'Link'),
]

PRICES, SOURCES = 3766, 3765  # V0040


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


def provider_sorted(db, root, code, entity, sorts):
    p = db.insert(code, None, root, 'EntityProvider')
    db.insert(entity, entity, p, 'EntityProviderEntityType')
    for i, (field, direction) in enumerate(sorts, 1):
        s = db.insert(f'sortBy{i}', None, p, 'SortField')
        db.insert(field, None, s, 'SortFieldField')
        db.insert(direction, direction, s, 'SortDirection')


def optional_select(db, form, code, provider_ref, renderer_ref):
    e = db.insert(code, None, form, 'DataFormElement')
    db.insert(f'{code}_type', 'ENTITY_SELECT', e, 'DataFormElementType')
    db.insert(code, None, e, 'DataBinding')
    db.insert(provider_ref, None, e, 'EntityProviderRef')
    db.insert(renderer_ref, None, e, 'EntityRendererRef')
    db.insert('true', None, e, 'Editable')
    return e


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
    new = ([('DataForm', c) for c in (PRICE_FORM, SOURCE_FORM)]
           + [('ViewNode', GROUP), ('ViewNode', VIEW)]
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
    by_code(db, model_form, 'DataFormElement', MODEL_FORM_BEFORE, MODEL_FORM)
    if child_value(db, model_form, 'DataFormEntityType') != 'CAMERA_LENS_MODEL':
        raise Stop(f'{MODEL_FORM}: entity is not CAMERA_LENS_MODEL')
    views = by_code(db, root, 'ViewNode', ROOT_VIEWS_BEFORE, 'root views')
    counts = (conn.execute('SELECT COUNT(*) FROM camera_lens_market_price').fetchone()[0],
              conn.execute('SELECT COUNT(*) FROM source').fetchone()[0])
    if counts != (PRICES, SOURCES):
        raise Stop(f'expected {PRICES} prices and {SOURCES} sources (V0040), found {counts}')

    # ── expressions, providers and renderers (under the root) ──
    for code, expr_type, body, description in EXPRESSIONS:
        expression(db, root, code, expr_type, body, description)
    for code, entity, sorts in PROVIDERS:
        provider_sorted(db, root, code, entity, sorts)
    for code, entity, template, search, sorts in RENDERERS:
        renderer(db, root, code, entity, template, search, sorts)

    # ── the price form and the price table on the model form ──
    pf = new_form(db, root, PRICE_FORM, 'CAMERA_LENS_MARKET_PRICE', PRICE_LABEL)
    entity_select(db, pf, 'model', 'allLensModels', 'lensModelCaption')
    element(db, pf, 'low', 'INPUT_NUMBER', mandatory=True, rule='marketPriceLowValid')
    element(db, pf, 'high', 'INPUT_NUMBER', mandatory=True, rule='marketPriceHighValid')
    element(db, pf, 'currency', 'INPUT_STRING', mandatory=True)
    element(db, pf, 'priceDate', 'INPUT_STRING', rule='marketPriceDateValid')
    element(db, pf, 'versionText', 'INPUT_STRING')
    optional_select(db, pf, 'source', 'allSources', 'sourceCaption')
    grid(db, model_form, 'marketPrices', PRICE_COLUMNS, 'model', PRICE_FORM, provider_ref='marketPricesOfModel')

    # ── the source form, the Sources group and list (UN) ──
    sf = new_form(db, root, SOURCE_FORM, 'SOURCE', SOURCE_LABEL)
    element(db, sf, 'title', 'INPUT_STRING')
    element(db, sf, 'author', 'INPUT_STRING')
    element(db, sf, 'link', 'INPUT_STRING')
    element(db, sf, 'kind', 'SELECT')
    g = db.insert(GROUP, None, root, 'ViewNode')
    db.insert(f'{GROUP}_type', 'GROUP', g, 'ViewNodeType')
    db.insert(GROUP_LABEL, None, g, 'ViewNodeLabel')
    v = db.insert(VIEW, None, g, 'ViewNode')
    db.insert(f'{VIEW}_type', 'ENTITY_LIST', v, 'ViewNodeType')
    db.insert(VIEW_LABEL, None, v, 'ViewNodeLabel')
    db.insert('allSources', None, v, 'ViewNodeProviderRef')
    db.insert(SOURCE_FORM, None, v, 'ViewNodeDataFormRef')
    for c_code, key, header in VIEW_COLUMNS:
        c = db.insert(c_code, None, v, 'TableColumn')
        db.insert(key, None, c, 'TableColumnKey')
        db.insert(header, None, c, 'TableColumnHeader')
    move_one(db, views['grpCameras'])

    # ── the result, read back ──
    by_code(db, model_form, 'DataFormElement', MODEL_FORM_BEFORE + ['marketPrices'], f'{MODEL_FORM} after')
    by_code(db, root, 'ViewNode', ['grpLenses', 'grpMounts', 'grpCompanies', GROUP, 'grpCameras'], 'root views after')
    by_code(db, pf, 'DataFormElement', ['model', 'low', 'high', 'currency', 'priceDate', 'versionText', 'source'],
            PRICE_FORM)
    by_code(db, sf, 'DataFormElement', ['title', 'author', 'link', 'kind'], SOURCE_FORM)
    cameras = node('ViewNode', 'grpCameras')
    if child_value(db, cameras, 'ViewNodeLabel') != 'Cameras' or len(db.children(cameras, 'ViewNode')) != 4:
        raise Stop('grpCameras after the move: label or lists differ')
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
        f'inserted {db.inserted} rows, moved {len(db.moved)} (grpCameras {db.moved[0][0]} -> {db.moved[0][1]}), '
        f'ids up to ' + str(conn.execute('SELECT MAX(id) FROM app_config_object').fetchone()[0]),
        f'{MODEL_FORM}: {codes(model_form)}',
        f'root views: {codes(root, "ViewNode")}',
        f'{PRICE_FORM}: {codes(pf)}',
        f'{SOURCE_FORM}: {codes(sf)}',
    ]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0040'").fetchone():
        raise Stop('needs V0040')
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
