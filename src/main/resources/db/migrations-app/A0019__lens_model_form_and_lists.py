#!/usr/bin/env python3
"""V0019 Lens model form and the two lens lists after the focal kind
(topic CW51A, phase W8, app use AU4; 2026-12-15; lenses.md L17.8; the
approved W4 mock-ups and decisions N3-N11).

  python3 V0019__lens_model_form_and_lists.py <db> [--dry-run]

Order is row id (AppConfigTreeBuilder: "the official order of elements,
columns and views"). Parts that stay are therefore MOVED to new ids, a
whole subtree at a time, never deleted and created again (review 6 R6-4):
the kind dropdown of V0015, the year pickers and validity rules
757/764 of V0017 and the lens table keep their rows and settings. New
rows are inserted between the moves, so the result is in mock-up order.

lensModelForm, in this order:
  producer (stays) · company (new: read-only producer.company.name,
  reloads on producer and focalKind) · name (moved) · focalKind (new:
  RADIO_GROUP over the enum, mandatory, no default, N3) · focalFrom ·
  focalTo (mandatory; visible for VARIOFOCAL and RANGE; reloads on
  company) · apertureFrom · apertureTo (visible like focalTo, reloads on
  company; rule "Fill in 'to' as well.") · kind, year, yearTo (moved) ·
  elements · groups (new numbers) · design (the element elementsGroups,
  moved and renamed, N7) · note (new TEXTAREA, N6) · milestone,
  doubtful, lenses (moved).
  The chain focalKind -> company -> focalTo/apertureTo refreshes the
  visibility without emptying the "to" values (R4-2 fix b, R5-6, N5).
  Removed: the elements focal and aperture (text fields, N8).

Lists (N11): lensModels: Producer, Lens, Focal from, Focal to, Aperture
from, Aperture to, Kind, Year, Doubtful, Note; lenses: Producer, Lens,
Mount, Focal from, Focal to, Aperture from, Aperture to, Kind, Year,
Note. Removed: the text columns col_focal and col_aperture.

Validity rules (generated INJECTABLE_CLASS expressions with their own
message, N10; "empty is valid" is written into each rule, except the
aperture pair rule, R6-3): focal and aperture "at least 0.5, at most 2
decimals" (checked exactly with BigDecimal, R5-10), focal to not before
focal from, aperture to filled when aperture from is filled, elements
and groups at least 1. The visibility rule is a snippet.

The script checks the form and the lists are exactly as V0013-V0017 left
them (element and column codes in order, the moved rows' types), else it
stops. A real run is refused when the ledger already holds V0019; the
ledger row is written in the same transaction.
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0019'
NAME = 'lens_model_form_and_lists'

FORM = 'lensModelForm'
FORM_BEFORE = ['producer', 'name', 'focal', 'aperture', 'kind', 'year', 'yearTo', 'elementsGroups',
               'milestone', 'doubtful', 'lenses']
MODELS_VIEW, MODELS_BEFORE = 'lensModels', ['col_producer', 'col_name', 'col_focal', 'col_aperture',
                                            'col_kind', 'col_year', 'col_doubtful']
LENSES_VIEW, LENSES_BEFORE = 'lenses', ['col_producer', 'col_lens', 'col_mount', 'col_focal', 'col_aperture',
                                        'col_kind', 'col_year']

VISIBLE = 'lensModelHasFocalRange'
RANGE_MESSAGE = 'At least 0.5, at most 2 decimals.'


class Stop(Exception):
    pass


# ── expressions ─────────────────────────────────────────────────────

def visibility_body():
    return ('CameraLensModel m = (CameraLensModel) getInjectionContext().getEditorEntity();\n'
            'setResult(m != null && (m.getFocalKind() == FocalKind.VARIOFOCAL\n'
            '        || m.getFocalKind() == FocalKind.RANGE));')


def rule_body(getter, kind, from_getter=None, from_label=None, pair=False):
    """kind 'decimal': >= 0.5 and at most 2 decimals (Double); 'count': >= 1 (Integer)."""
    java_type = 'Double' if kind == 'decimal' else 'Integer'
    lines = [
        'private String message;',
        '',
        '@Override',
        'public void execute() {',
        '    CameraLensModel r = (CameraLensModel) getInjectionContext().getEditorEntity();',
        f'    {java_type} v = r == null ? null : r.{getter}();',
    ]
    if pair:
        lines += [
            '    if (v == null) {',
            f'        message = "Fill in \'to\' as well.";',
            f'        setResult(r == null || r.{from_getter}() == null);',
            '        return;',
            '    }',
        ]
    else:
        lines += ['    if (v == null) { setResult(true); return; }']
    if kind == 'decimal':
        lines += [
            '    if (v.doubleValue() < 0.5',
            '            || java.math.BigDecimal.valueOf(v.doubleValue()).stripTrailingZeros().scale() > 2) {',
            f'        message = "{RANGE_MESSAGE}";',
            '        setResult(false);',
            '        return;',
            '    }',
        ]
    else:
        lines += [
            '    if (v.intValue() < 1) {',
            '        message = "At least 1.";',
            '        setResult(false);',
            '        return;',
            '    }',
        ]
    if from_label and not pair:
        lines += [
            f'    Double from = r.{from_getter}();',
            f'    message = "Must not be before {from_label}.";',
            '    setResult(from == null || v.doubleValue() >= from.doubleValue());',
        ]
    else:
        lines += ['    setResult(true);']
    lines += ['}', '', '@Override', 'public String getMessage() { return message; }']
    return '\n'.join(lines)


# (expression, element, body, description)
RULES = [
    ('lensModelFocalFromValid', 'focalFrom', rule_body('getFocalMin', 'decimal'),
     'focalFrom: empty, or at least 0.5 with at most 2 decimals'),
    ('lensModelFocalToValid', 'focalTo', rule_body('getFocalMax', 'decimal', 'getFocalMin', 'focalFrom'),
     'focalTo: empty, or at least 0.5 with at most 2 decimals and not before focalFrom'),
    ('lensModelApertureFromValid', 'apertureFrom', rule_body('getApertureMin', 'decimal'),
     'apertureFrom: empty, or at least 0.5 with at most 2 decimals'),
    ('lensModelApertureToValid', 'apertureTo', rule_body('getApertureMax', 'decimal', 'getApertureMin', pair=True),
     'apertureTo: filled when apertureFrom is filled; at least 0.5 with at most 2 decimals'),
    ('lensModelElementsValid', 'elements', rule_body('getElements', 'count'), 'elements: empty, or at least 1'),
    ('lensModelGroupsValid', 'groups', rule_body('getGroups', 'count'), 'groups: empty, or at least 1'),
]


# ── rows ────────────────────────────────────────────────────────────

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


def element(db, form, code, type_value, binding, editable=True, mandatory=False, reload=(), visible=None,
            rule=None):
    e = db.insert(code, None, form, 'DataFormElement')
    db.insert(f'{code}_type', type_value, e, 'DataFormElementType')
    db.insert(binding, None, e, 'DataBinding')
    if mandatory:
        db.insert('true', None, e, 'Mandatory')
    db.insert('true' if editable else 'false', None, e, 'Editable')
    for r in reload:
        db.insert(r, None, e, 'ReloadOnChangeOf')
    if visible:
        v = db.insert(f'{code}_visibility', None, e, 'VisibilityRule')
        db.insert(visible, None, v, 'VisibilityExpressionRef')
    if rule:
        v = db.insert(f'{code}_validity', None, e, 'ValidityRule')
        db.insert(rule, None, v, 'ValidityExpressionRef')
    return e


def column(db, view, code, key, header):
    c = db.insert(code, None, view, 'TableColumn')
    db.insert(key, None, c, 'TableColumnKey')
    db.insert(header, None, c, 'TableColumnHeader')
    return c


def expression(db, root, code, expr_type, body, description):
    if db.conn.execute("""SELECT 1 FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                          WHERE t.code = 'Expression' AND o.code = ?""", (code,)).fetchone():
        raise Stop(f'expression {code} exists already')
    x = db.insert(code, None, root, 'Expression')
    db.insert(expr_type, expr_type, x, 'ExpressionType')
    db.insert('BOOLEAN_VALUE', 'BOOLEAN_VALUE', x, 'InjectableBaseClass')
    db.insert(body, None, x, 'ExpressionBody')
    db.insert(description + ' (CW51A W8)', None, x, 'ExpressionDescription')


def by_code(db, parent, type_code, expected, what):
    rows = db.children(parent, type_code)
    codes = [r[1] for r in rows]
    if codes != expected:
        raise Stop(f'{what}: expected {expected}, found {codes}')
    return {r[1]: r[0] for r in rows}


def child_value(db, parent, type_code):
    rows = db.children(parent, type_code)
    return rows[0][2] or rows[0][1] if len(rows) == 1 else None


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0018'").fetchone():
        raise Stop('needs V0018')
    conn.execute('BEGIN')
    try:
        db = Db(conn)
        root = db.one("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                         WHERE t.code = 'AppConfig'""", (), 'AppConfig root')
        form = db.one("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                         WHERE t.code = 'DataForm' AND o.code = ?""", (FORM,), FORM)
        el = by_code(db, form, 'DataFormElement', FORM_BEFORE, FORM)
        for code, want in (('kind', 'SELECT'), ('year', 'YEAR_PICKER'), ('yearTo', 'YEAR_PICKER'),
                           ('elementsGroups', 'INPUT_STRING'), ('lenses', 'GRID')):
            if child_value(db, el[code], 'DataFormElementType') != want:
                raise Stop(f'{FORM}.{code}: type is not {want}')
        for code in ('year', 'yearTo'):
            if len(db.children(el[code], 'ValidityRule')) != 1:
                raise Stop(f'{FORM}.{code}: expected its validity rule (V0017)')
        if child_value(db, el['elementsGroups'], 'DataBinding') != 'elementsGroups':
            raise Stop(f'{FORM}.elementsGroups: binding is not elementsGroups')

        def view(code, before):
            v = db.one("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                          WHERE t.code = 'ViewNode' AND o.code = ?""", (code,), f'view {code}')
            return v, by_code(db, v, 'TableColumn', before, f'view {code} columns')
        models_view, mcol = view(MODELS_VIEW, MODELS_BEFORE)
        lenses_view, lcol = view(LENSES_VIEW, LENSES_BEFORE)

        # Expressions first (under the root; their order does not matter)
        expression(db, root, VISIBLE, 'INJECTABLE_SNIPPET', visibility_body(),
                   'True when the lens model has a focal "to": VARIOFOCAL or RANGE')
        for code, _, body, description in RULES:
            expression(db, root, code, 'INJECTABLE_CLASS', body, description)
        rule = {element_code: code for code, element_code, _, _ in RULES}

        removed = []
        removed += db.delete(el['focal'])
        removed += db.delete(el['aperture'])

        # The form, in mock-up order: producer stays first
        element(db, form, 'company', 'INPUT_STRING', 'producer.company.name', editable=False,
                reload=('producer', 'focalKind'))
        db.move(el['name'])
        element(db, form, 'focalKind', 'RADIO_GROUP', 'focalKind', mandatory=True)
        element(db, form, 'focalFrom', 'INPUT_NUMBER', 'focalMin', rule=rule['focalFrom'])
        element(db, form, 'focalTo', 'INPUT_NUMBER', 'focalMax', mandatory=True, reload=('company',),
                visible=VISIBLE, rule=rule['focalTo'])
        element(db, form, 'apertureFrom', 'INPUT_NUMBER', 'apertureMin', rule=rule['apertureFrom'])
        element(db, form, 'apertureTo', 'INPUT_NUMBER', 'apertureMax', reload=('company',),
                visible=VISIBLE, rule=rule['apertureTo'])
        for code in ('kind', 'year', 'yearTo'):
            db.move(el[code])
        element(db, form, 'elements', 'INPUT_NUMBER', 'elements', rule=rule['elements'])
        element(db, form, 'groups', 'INPUT_NUMBER', 'groups', rule=rule['groups'])
        design = db.move(el['elementsGroups'])
        conn.execute('UPDATE app_config_object SET code = ? WHERE id = ?', ('design', design))
        for cid, ccode, _, ctype in db.children(design):
            if ctype == 'DataFormElementType':
                conn.execute('UPDATE app_config_object SET code = ? WHERE id = ?', ('design_type', cid))
            elif ctype == 'DataBinding':
                conn.execute('UPDATE app_config_object SET code = ? WHERE id = ?', ('design', cid))
        element(db, form, 'note', 'TEXTAREA', 'note')
        for code in ('milestone', 'doubtful', 'lenses'):
            db.move(el[code])

        # The lens model list (N11)
        removed += db.delete(mcol['col_focal'])
        removed += db.delete(mcol['col_aperture'])
        column(db, models_view, 'col_focalFrom', 'focalMin', 'Focal from')
        column(db, models_view, 'col_focalTo', 'focalMax', 'Focal to')
        column(db, models_view, 'col_apertureFrom', 'apertureMin', 'Aperture from')
        column(db, models_view, 'col_apertureTo', 'apertureMax', 'Aperture to')
        for code in ('col_kind', 'col_year', 'col_doubtful'):
            db.move(mcol[code])
        column(db, models_view, 'col_note', 'note', 'Note')

        # The lenses list (N11)
        removed += db.delete(lcol['col_focal'])
        removed += db.delete(lcol['col_aperture'])
        column(db, lenses_view, 'col_focalFrom', 'model.focalMin', 'Focal from')
        column(db, lenses_view, 'col_focalTo', 'model.focalMax', 'Focal to')
        column(db, lenses_view, 'col_apertureFrom', 'model.apertureMin', 'Aperture from')
        column(db, lenses_view, 'col_apertureTo', 'model.apertureMax', 'Aperture to')
        for code in ('col_kind', 'col_year'):
            db.move(lcol[code])
        column(db, lenses_view, 'col_note', 'model.note', 'Note')

        report = [
            f'removed {len(removed)} rows: {min(removed)}..{max(removed)} '
            f'({FORM}.focal/aperture, col_focal/col_aperture of {MODELS_VIEW} and {LENSES_VIEW})',
            f'moved {len(db.moved)} rows: ' + ', '.join(
                f'{o}->{n}' for o, n in db.moved),
            f'inserted {db.inserted} rows, ids up to '
            + str(conn.execute('SELECT MAX(id) FROM app_config_object').fetchone()[0]),
            f'{FORM}: ' + ', '.join(c[1] for c in db.children(form, 'DataFormElement')),
            f'{MODELS_VIEW}: ' + ', '.join(c[1] for c in db.children(models_view, 'TableColumn')),
            f'{LENSES_VIEW}: ' + ', '.join(c[1] for c in db.children(lenses_view, 'TableColumn')),
        ]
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
