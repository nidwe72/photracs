#!/usr/bin/env python3
"""V0033 Focal and aperture: screens and rules move to the lens (lens model
update, phase A3b-2; 2026-12-17; lenses.md L18.19; decisions KF, AN, FT;
reviews 8 and 10, review 11 F14).

  python3 V0033__lens_focal_on_the_screens.py <db> [--dry-run]

V0032 copied focal kind, focal and largest apertures to every lens; now the
screens and rules follow (the model's DB columns and Java fields go in
A3c-1, V0034):

- the V0019 block moves from `lensModelForm` to `lensForm`: the elements
  focalKind (RADIO_GROUP, mandatory), focalFrom, focalTo (mandatory,
  visible for VARIOFOCAL and RANGE), apertureFrom, apertureTo (visible
  like focalTo) keep their rows (re-parented and moved as whole subtrees,
  Db.move); the aperture bindings become the lens's largestApertureWide /
  largestApertureTele (AN). The lens form gets the read-only element
  `company` (model.producer.company.name; reloads on model and focalKind)
  right after model, the relay of the V0019 chain: focalTo and apertureTo
  reload on company, so a change of the focal kind refreshes their
  visibility without emptying their values (the frontend empties only
  direct dependents). Lens form order: model, company, version, mount,
  generation, focalKind, focalFrom, focalTo, apertureFrom, apertureTo,
  applicationArea, fromYear, toYear, mountCertainty (the focal block
  after the other parts of the lens key; no mock-up, form layout is CW51B).
- the five expressions (bodies 769-789) are rewritten for CameraLens and
  renamed: lensModelHasFocalRange -> lensHasFocalRange,
  lensModel{FocalFrom,FocalTo,ApertureFrom,ApertureTo}Valid ->
  lens{...}Valid (the references follow). Same rules and messages.
- `lensModelForm`: the five elements are gone; `company` stays (producer
  info) but no longer reloads on focalKind.
- list `lensModels`: the four focal columns are removed (the focal text
  columns go in A3c-1, FT, review 10).
- list `lenses`: a new column Focal kind before Focal from; the four focal
  columns read the lens's own fields (focalMin, focalMax,
  largestApertureWide, largestApertureTele) instead of model.*.

Rows are found by code and parent, never by id. The script checks the
forms, lists and expressions are as V0019 / V0028 / V0031 left them and
none of the new codes exists, else it stops; afterwards it asserts that no
stored configuration names a model focal field (Done when of A3b-2). A real
run is refused when the ledger already holds V0033; the ledger row is
written in the same transaction. The Db helper is a copy of V0019's
(ledger checksum, L18.19).
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0033'
NAME = 'lens_focal_on_the_screens'

MODEL_FORM = 'lensModelForm'
MODEL_FORM_BEFORE = ['producer', 'company', 'name', 'focalKind', 'focalFrom', 'focalTo', 'apertureFrom',
                     'apertureTo', 'kind', 'fromEarliest', 'fromLatest', 'fromCirca', 'toEarliest', 'toLatest',
                     'toOngoing', 'datingCertainty', 'datingReason', 'elements', 'groups', 'design', 'note',
                     'milestone', 'versions', 'lenses']
FOCAL_ELEMENTS = ['focalKind', 'focalFrom', 'focalTo', 'apertureFrom', 'apertureTo']
LENS_FORM = 'lensForm'
LENS_FORM_BEFORE = ['model', 'version', 'mount', 'generation', 'applicationArea', 'fromYear', 'toYear',
                    'mountCertainty']
LENS_FORM_AFTER = ['model', 'company', 'version', 'mount', 'generation'] + FOCAL_ELEMENTS \
    + ['applicationArea', 'fromYear', 'toYear', 'mountCertainty']

MODELS_VIEW = 'lensModels'
MODELS_BEFORE = ['col_producer', 'col_name', 'col_focalFrom', 'col_focalTo', 'col_apertureFrom',
                 'col_apertureTo', 'col_kind', 'col_fromEarliest', 'col_datingCertainty', 'col_note']
MODELS_FOCAL = ['col_focalFrom', 'col_focalTo', 'col_apertureFrom', 'col_apertureTo']
LENSES_VIEW = 'lenses'
LENSES_BEFORE = ['col_producer', 'col_lens', 'col_mount', 'col_applicationArea', 'col_focalFrom', 'col_focalTo',
                 'col_apertureFrom', 'col_apertureTo', 'col_kind', 'col_fromEarliest', 'col_note']
LENSES_AFTER = LENSES_BEFORE[:4] + ['col_focalKind'] + LENSES_BEFORE[4:]
# column: (key before, key after)
LENSES_KEYS = {
    'col_focalFrom': ('model.focalMin', 'focalMin'),
    'col_focalTo': ('model.focalMax', 'focalMax'),
    'col_apertureFrom': ('model.apertureMin', 'largestApertureWide'),
    'col_apertureTo': ('model.apertureMax', 'largestApertureTele'),
}
# element: (binding before, binding after)
BINDINGS = {
    'focalKind': ('focalKind', 'focalKind'),
    'focalFrom': ('focalMin', 'focalMin'),
    'focalTo': ('focalMax', 'focalMax'),
    'apertureFrom': ('apertureMin', 'largestApertureWide'),
    'apertureTo': ('apertureMax', 'largestApertureTele'),
}
MODEL_FOCAL_FIELDS = ['focalKind', 'focalMin', 'focalMax', 'apertureMin', 'apertureMax']
RANGE_MESSAGE = 'At least 0.5, at most 2 decimals.'


class Stop(Exception):
    pass


# ── expressions (V0019's bodies, on the lens) ───────────────────────

VISIBILITY_BODY = ('CameraLens l = (CameraLens) getInjectionContext().getEditorEntity();\n'
                   'setResult(l != null && (l.getFocalKind() == FocalKind.VARIOFOCAL\n'
                   '        || l.getFocalKind() == FocalKind.RANGE));')


def rule_body(getter, from_getter=None, from_label=None, pair=False):
    """>= 0.5 and at most 2 decimals; optionally not before 'from', or the aperture pair rule (V0019)."""
    lines = [
        'private String message;',
        '',
        '@Override',
        'public void execute() {',
        '    CameraLens r = (CameraLens) getInjectionContext().getEditorEntity();',
        f'    Double v = r == null ? null : r.{getter}();',
    ]
    if pair:
        lines += [
            '    if (v == null) {',
            '        message = "Fill in \'to\' as well.";',
            f'        setResult(r == null || r.{from_getter}() == null);',
            '        return;',
            '    }',
        ]
    else:
        lines += ['    if (v == null) { setResult(true); return; }']
    lines += [
        '    if (v.doubleValue() < 0.5',
        '            || java.math.BigDecimal.valueOf(v.doubleValue()).stripTrailingZeros().scale() > 2) {',
        f'        message = "{RANGE_MESSAGE}";',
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


SUFFIX = ' (lens model update A3b-2; CW51A W8 on the model before)'
# old code -> (new code, body, description)
EXPRESSIONS = {
    'lensModelHasFocalRange': ('lensHasFocalRange', VISIBILITY_BODY,
                               'True when the lens has a focal "to": VARIOFOCAL or RANGE'),
    'lensModelFocalFromValid': ('lensFocalFromValid', rule_body('getFocalMin'),
                                'focalFrom: empty, or at least 0.5 with at most 2 decimals'),
    'lensModelFocalToValid': ('lensFocalToValid', rule_body('getFocalMax', 'getFocalMin', 'focalFrom'),
                              'focalTo: empty, or at least 0.5 with at most 2 decimals and not before focalFrom'),
    'lensModelApertureFromValid': ('lensApertureFromValid', rule_body('getLargestApertureWide'),
                                   'apertureFrom (largest aperture wide): empty, or at least 0.5 with at most '
                                   '2 decimals'),
    'lensModelApertureToValid': ('lensApertureToValid',
                                 rule_body('getLargestApertureTele', 'getLargestApertureWide', pair=True),
                                 'apertureTo (largest aperture tele): filled when apertureFrom is filled; at '
                                 'least 0.5 with at most 2 decimals'),
}
# old code -> number of references (element rules of lensModelForm)
REFERENCES = {'lensModelHasFocalRange': 2, 'lensModelFocalFromValid': 1, 'lensModelFocalToValid': 1,
              'lensModelApertureFromValid': 1, 'lensModelApertureToValid': 1}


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


def child_id(db, parent, type_code, what):
    rows = db.children(parent, type_code)
    if len(rows) != 1:
        raise Stop(f'{what}: expected one {type_code}, found {len(rows)}')
    return rows[0][0]


def column(db, view, code, key, header):
    c = db.insert(code, None, view, 'TableColumn')
    db.insert(key, None, c, 'TableColumnKey')
    db.insert(header, None, c, 'TableColumnHeader')
    return c


def migrate(db, report):
    conn = db.conn

    def of_type(type_code, code):
        return conn.execute("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                               WHERE t.code = ? AND o.code = ?""", (type_code, code)).fetchall()

    def form(code):
        return db.one("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                         WHERE t.code = 'DataForm' AND o.code = ?""", (code,), code)

    def view(code):
        return db.one("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                         WHERE t.code = 'ViewNode' AND o.code = ?""", (code,), f'view {code}')

    def refs(code):
        return conn.execute("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                               WHERE t.code LIKE '%ExpressionRef' AND o.code = ? ORDER BY o.id""",
                            (code,)).fetchall()

    # ── the state before: as V0019 / V0028 / V0031 left it, none of the new codes ──
    for old, (new, _, _) in EXPRESSIONS.items():
        if len(of_type('Expression', old)) != 1:
            raise Stop(f'expression {old} is missing')
        if of_type('Expression', new):
            raise Stop(f'expression {new} exists already')
        if len(refs(old)) != REFERENCES[old]:
            raise Stop(f'expression {old}: expected {REFERENCES[old]} references, found {len(refs(old))}')
    model_form, lens_form = form(MODEL_FORM), form(LENS_FORM)
    for code, entity in ((MODEL_FORM, 'CAMERA_LENS_MODEL'), (LENS_FORM, 'CAMERA_LENS')):
        if child_value(db, form(code), 'DataFormEntityType') != entity:
            raise Stop(f'{code}: entity is not {entity}')
    mel = by_code(db, model_form, 'DataFormElement', MODEL_FORM_BEFORE, MODEL_FORM)
    lel = by_code(db, lens_form, 'DataFormElement', LENS_FORM_BEFORE, LENS_FORM)
    for code, (binding, _) in BINDINGS.items():
        if child_value(db, mel[code], 'DataBinding') != binding:
            raise Stop(f'{MODEL_FORM}.{code}: binding is not {binding}')
    company_reloads = [r[1] for r in db.children(mel['company'], 'ReloadOnChangeOf')]
    if company_reloads != ['producer', 'focalKind']:
        raise Stop(f'{MODEL_FORM}.company: reloads on {company_reloads}, expected producer, focalKind')
    for code in ('focalTo', 'apertureTo'):
        if [r[1] for r in db.children(mel[code], 'ReloadOnChangeOf')] != ['company']:
            raise Stop(f'{MODEL_FORM}.{code}: expected to reload on company')
    models_view, lenses_view = view(MODELS_VIEW), view(LENSES_VIEW)
    mcol = by_code(db, models_view, 'TableColumn', MODELS_BEFORE, f'view {MODELS_VIEW} columns')
    lcol = by_code(db, lenses_view, 'TableColumn', LENSES_BEFORE, f'view {LENSES_VIEW} columns')
    for code, (key, _) in LENSES_KEYS.items():
        if child_value(db, lcol[code], 'TableColumnKey') != key:
            raise Stop(f'{LENSES_VIEW}.{code}: key is not {key}')

    # ── the five expressions: rewritten for CameraLens and renamed, references follow ──
    for old, (new, body, description) in EXPRESSIONS.items():
        x = of_type('Expression', old)[0][0]
        conn.execute('UPDATE app_config_object SET code = ? WHERE id = ?', (new, x))
        conn.execute('UPDATE app_config_object SET code = ? WHERE id = ?',
                     (body, child_id(db, x, 'ExpressionBody', old)))
        conn.execute('UPDATE app_config_object SET code = ? WHERE id = ?',
                     (description + SUFFIX, child_id(db, x, 'ExpressionDescription', old)))
        for (r,) in refs(old):
            conn.execute('UPDATE app_config_object SET code = ? WHERE id = ?', (new, r))

    # ── the lens form: company after model, the focal block after generation ──
    company = db.insert('company', None, lens_form, 'DataFormElement')
    db.insert('company_type', 'INPUT_STRING', company, 'DataFormElementType')
    db.insert('model.producer.company.name', None, company, 'DataBinding')
    db.insert('false', None, company, 'Editable')
    db.insert('model', None, company, 'ReloadOnChangeOf')
    db.insert('focalKind', None, company, 'ReloadOnChangeOf')
    for code in ('version', 'mount', 'generation'):
        db.move(lel[code])
    for code in FOCAL_ELEMENTS:
        conn.execute('UPDATE app_config_object SET parent_object_id = ? WHERE id = ?', (lens_form, mel[code]))
        moved = db.move(mel[code])
        before, after = BINDINGS[code]
        if before != after:
            conn.execute('UPDATE app_config_object SET code = ? WHERE id = ?',
                         (after, child_id(db, moved, 'DataBinding', code)))
    for code in ('applicationArea', 'fromYear', 'toYear', 'mountCertainty'):
        db.move(lel[code])

    # ── the model form: company no longer reloads on focalKind ──
    removed = []
    for rid, rcode, _, _ in db.children(mel['company'], 'ReloadOnChangeOf'):
        if rcode == 'focalKind':
            removed += db.delete(rid)

    # ── the lists ──
    for code in MODELS_FOCAL:
        removed += db.delete(mcol[code])
    column(db, lenses_view, 'col_focalKind', 'focalKind', 'Focal kind')
    for code in LENSES_BEFORE[4:]:
        moved = db.move(lcol[code])
        if code in LENSES_KEYS:
            conn.execute('UPDATE app_config_object SET code = ? WHERE id = ?',
                         (LENSES_KEYS[code][1], child_id(db, moved, 'TableColumnKey', code)))

    # ── the result, read back ──
    model_after = [c for c in MODEL_FORM_BEFORE if c not in FOCAL_ELEMENTS]
    by_code(db, model_form, 'DataFormElement', model_after, f'{MODEL_FORM} after')
    lel2 = by_code(db, lens_form, 'DataFormElement', LENS_FORM_AFTER, f'{LENS_FORM} after')
    for code, (_, binding) in BINDINGS.items():
        if child_value(db, lel2[code], 'DataBinding') != binding:
            raise Stop(f'{LENS_FORM}.{code}: binding is not {binding} after')
    for code in ('focalTo', 'apertureTo'):
        if child_value(db, lel2[code], 'ReloadOnChangeOf') != 'company':
            raise Stop(f'{LENS_FORM}.{code}: does not reload on company after')
    by_code(db, models_view, 'TableColumn', [c for c in MODELS_BEFORE if c not in MODELS_FOCAL],
            f'view {MODELS_VIEW} after')
    lcol2 = by_code(db, lenses_view, 'TableColumn', LENSES_AFTER, f'view {LENSES_VIEW} after')
    lens_keys = [child_value(db, lcol2[c], 'TableColumnKey') for c in LENSES_AFTER]

    # ── Done when: no stored configuration names a model focal field ──
    model_forms = [r[0] for r in conn.execute(
        """SELECT o.parent_object_id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
           WHERE t.code = 'DataFormEntityType' AND o.enum_value = 'CAMERA_LENS_MODEL'""")]
    found = []
    for f in model_forms:
        for e in db.children(f, 'DataFormElement'):
            b = child_value(db, e[0], 'DataBinding')
            if b in MODEL_FOCAL_FIELDS:
                found.append(f'form {f} element {e[1]} binds {b}')
    model_views = [r[0] for r in conn.execute(
        """SELECT v.id FROM app_config_object v JOIN app_config_type t ON t.id = v.type_id
           WHERE t.code = 'ViewNode' AND EXISTS (
             SELECT 1 FROM app_config_object r JOIN app_config_type rt ON rt.id = r.type_id
             JOIN app_config_object f ON f.code = r.code
             JOIN app_config_type ft ON ft.id = f.type_id AND ft.code = 'DataForm'
             JOIN app_config_object fe ON fe.parent_object_id = f.id
             JOIN app_config_type fet ON fet.id = fe.type_id AND fet.code = 'DataFormEntityType'
             WHERE r.parent_object_id = v.id AND rt.code = 'ViewNodeDataFormRef'
               AND fe.enum_value = 'CAMERA_LENS_MODEL')""")]
    for v in model_views:
        for c in db.children(v, 'TableColumn'):
            k = child_value(db, c[0], 'TableColumnKey')
            if k in MODEL_FOCAL_FIELDS:
                found.append(f'view {v} column {c[1]} key {k}')
    dotted = tuple(f'model.{f}' for f in MODEL_FOCAL_FIELDS)
    for oid, tcode, code in conn.execute(
            """SELECT o.id, t.code, o.code FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
               WHERE t.code IN ('DataBinding', 'TableColumnKey', 'GridTableColumnKey', 'SortField',
                                'EntityRendererSortField', 'EntityRendererSearchField', 'EntityRendererTemplate',
                                'ExpressionBody')"""):
        text = code or ''
        if any(d in text for d in dotted):
            found.append(f'{tcode} {oid} names {text[:60]}')
        if tcode == 'ExpressionBody' and 'CameraLensModel' in text and any(
                g in text for g in ('getFocalKind', 'getFocalMin', 'getFocalMax', 'getApertureMin',
                                    'getApertureMax')):
            found.append(f'ExpressionBody {oid} calls a model focal getter')
    for old in EXPRESSIONS:
        if refs(old) or of_type('Expression', old):
            found.append(f'{old} still named')
    if found:
        raise Stop('a model focal field is still named: ' + '; '.join(found))

    def codes(parent, type_code='DataFormElement'):
        return ', '.join(c[1] for c in db.children(parent, type_code))

    report += [
        f'removed {len(removed)} rows: ' + ', '.join(str(i) for i in removed),
        f'inserted {db.inserted} rows, ids up to '
        + str(conn.execute('SELECT MAX(id) FROM app_config_object').fetchone()[0]),
        f'moved {len(db.moved)} rows',
        'expressions: ' + ', '.join(f'{o} -> {n}' for o, (n, _, _) in EXPRESSIONS.items()),
        f'{MODEL_FORM}: {codes(model_form)}',
        f'{LENS_FORM}: {codes(lens_form)}',
        f'{MODELS_VIEW}: {codes(models_view, "TableColumn")}',
        f'{LENSES_VIEW}: ' + ', '.join(f'{c} ({k})' for c, k in zip(LENSES_AFTER, lens_keys)),
        'no stored configuration names a model focal field',
    ]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0032'").fetchone():
        raise Stop('needs V0032')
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
