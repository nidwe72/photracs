#!/usr/bin/env python3
"""V0063 Shutter-options table visible while it has rows (lens model update,
phase BG1, bug fix; 2026-12-18; lenses.md L18.33 BG1, review finding F1).

  python3 V0063__shutter_options_visible_with_rows.py <db> [--dry-run]

The bug: a saved lens moved off the Shutter mount keeps its shutter options;
the table `lensForm.shutterOptions` was hidden by its visibility snippet
`lensHasShutterMount` (V0037), so nobody could see or remove the options, and
deleting the lens was refused by the reference guard. Fix A (user, round
131): the table is shown when the lens is on a mount of kind SHUTTER *or*
the table has rows. The rows come from the framework: a GRID's visibility
rule gets the table's stored row count (`InjectionContext.getGridRowCount()`).

The script rewrites the body and the description of the expression
`lensHasShutterMount`; nothing else changes. It checks the body is exactly
V0037's and that only `lensForm.shutterOptions` uses it, else it stops. The
row is found by code and type, never by id. A real run is refused when the
ledger already holds V0063; the ledger row is written in the same
transaction (L18.19).
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0063'
NAME = 'shutter_options_visible_with_rows'

CODE = 'lensHasShutterMount'
OLD_BODY = ('CameraLens l = (CameraLens) getInjectionContext().getEditorEntity();\n'
            'setResult(l != null && l.getMount() != null\n'
            '        && l.getMount().getKind() == CameraLensMountKind.SHUTTER);')
NEW_BODY = ('CameraLens l = (CameraLens) getInjectionContext().getEditorEntity();\n'
            'Long rows = getInjectionContext().getGridRowCount();\n'
            'setResult(l != null && l.getMount() != null\n'
            '        && l.getMount().getKind() == CameraLensMountKind.SHUTTER\n'
            '        || rows != null && rows.longValue() > 0);')
OLD_DESCRIPTION = ('lensForm.shutterOptions: shown only for a lens on a mount of kind SHUTTER '
                   '(lens model update A4b)')
NEW_DESCRIPTION = ('lensForm.shutterOptions: shown for a lens on a mount of kind SHUTTER, and while the '
                   'table has rows (lens model update A4b, BG1)')


class Stop(Exception):
    pass


def one(conn, sql, args, what):
    rows = conn.execute(sql, args).fetchall()
    if len(rows) != 1:
        raise Stop(f'{what}: expected one row, found {len(rows)}')
    return rows[0]


def child(conn, parent, type_code):
    return one(conn, """SELECT o.id, o.code FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                        WHERE o.parent_object_id = ? AND t.code = ?""", (parent, type_code),
               f'{CODE} {type_code}')


def migrate(conn, report):
    (x,) = one(conn, """SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                        WHERE t.code = 'Expression' AND o.code = ?""", (CODE,), f'expression {CODE}')
    body_id, body = child(conn, x, 'ExpressionBody')
    if body != OLD_BODY:
        raise Stop(f'{CODE}: the body is not the one of V0037:\n{body}')
    desc_id, desc = child(conn, x, 'ExpressionDescription')
    if desc != OLD_DESCRIPTION:
        raise Stop(f'{CODE}: the description is not the one of V0037: {desc}')
    users = conn.execute("""SELECT form.code, el.code FROM app_config_object r
                            JOIN app_config_type rt ON rt.id = r.type_id
                            JOIN app_config_object rule ON rule.id = r.parent_object_id
                            JOIN app_config_object el ON el.id = rule.parent_object_id
                            JOIN app_config_object form ON form.id = el.parent_object_id
                            WHERE rt.code LIKE '%ExpressionRef' AND r.code = ?""", (CODE,)).fetchall()
    if users != [('lensForm', 'shutterOptions')]:
        raise Stop(f'{CODE}: expected to be used only by lensForm.shutterOptions, found {users}')
    conn.execute('UPDATE app_config_object SET code = ? WHERE id = ?', (NEW_BODY, body_id))
    conn.execute('UPDATE app_config_object SET code = ? WHERE id = ?', (NEW_DESCRIPTION, desc_id))
    report += [f'{CODE} (expression {x}): body {body_id} and description {desc_id} rewritten',
               'used by lensForm.shutterOptions']


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0062'").fetchone():
        raise Stop('needs V0062')
    report = []
    conn.execute('BEGIN')
    try:
        migrate(conn, report)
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
