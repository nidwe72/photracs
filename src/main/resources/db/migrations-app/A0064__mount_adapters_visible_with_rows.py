#!/usr/bin/env python3
"""V0064 Mount adapters table visible while it has rows (lens model update,
phase AD, bug fix; 2026-12-18; lenses.md L18.33 AD, the same fix as BG1).

  python3 V0064__mount_adapters_visible_with_rows.py <db> [--dry-run]

The bug: a mount changed away from the kind ADAPTER_SYSTEM keeps its adapter
rows; the table `cameraLensMount.adapters` was hidden by its visibility
snippet `mountIsAdapterSystem` (V0046), so nobody could see or remove them.
Fix (user, round 141, "fix it the same way" as BG1 / V0063): the table is
shown when the mount is of kind ADAPTER_SYSTEM *or* the table has rows
(`InjectionContext.getGridRowCount()`, the GRID's stored row count).

The script rewrites the body and the description of the expression
`mountIsAdapterSystem`; nothing else changes. It checks the body is exactly
V0046's and that only `cameraLensMount.adapters` uses it, else it stops. The
row is found by code and type, never by id. A real run is refused when the
ledger already holds V0064; the ledger row is written in the same
transaction (L18.19).
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0064'
NAME = 'mount_adapters_visible_with_rows'

CODE = 'mountIsAdapterSystem'
OLD_BODY = ('CameraLensMount m = (CameraLensMount) getInjectionContext().getEditorEntity();\n'
            'setResult(m != null && m.getKind() == CameraLensMountKind.ADAPTER_SYSTEM);')
NEW_BODY = ('CameraLensMount m = (CameraLensMount) getInjectionContext().getEditorEntity();\n'
            'Long rows = getInjectionContext().getGridRowCount();\n'
            'setResult(m != null && m.getKind() == CameraLensMountKind.ADAPTER_SYSTEM\n'
            '        || rows != null && rows.longValue() > 0);')
OLD_DESCRIPTION = ('cameraLensMount.adapters: shown only for a mount of kind ADAPTER_SYSTEM '
                   '(lens model update B2)')
NEW_DESCRIPTION = ('cameraLensMount.adapters: shown for a mount of kind ADAPTER_SYSTEM, and while the '
                   'table has rows (lens model update B2, AD)')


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
        raise Stop(f'{CODE}: the body is not the one of V0046:\n{body}')
    desc_id, desc = child(conn, x, 'ExpressionDescription')
    if desc != OLD_DESCRIPTION:
        raise Stop(f'{CODE}: the description is not the one of V0046: {desc}')
    users = conn.execute("""SELECT form.code, el.code FROM app_config_object r
                            JOIN app_config_type rt ON rt.id = r.type_id
                            JOIN app_config_object rule ON rule.id = r.parent_object_id
                            JOIN app_config_object el ON el.id = rule.parent_object_id
                            JOIN app_config_object form ON form.id = el.parent_object_id
                            WHERE rt.code LIKE '%ExpressionRef' AND r.code = ?""", (CODE,)).fetchall()
    if users != [('cameraLensMount', 'adapters')]:
        raise Stop(f'{CODE}: expected to be used only by cameraLensMount.adapters, found {users}')
    conn.execute('UPDATE app_config_object SET code = ? WHERE id = ?', (NEW_BODY, body_id))
    conn.execute('UPDATE app_config_object SET code = ? WHERE id = ?', (NEW_DESCRIPTION, desc_id))
    report += [f'{CODE} (expression {x}): body {body_id} and description {desc_id} rewritten',
               'used by cameraLensMount.adapters']


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0063'").fetchone():
        raise Stop('needs V0063')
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
