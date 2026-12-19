#!/usr/bin/env python3
"""V0026 One certainty list on the lens (lens model update, phase A2a;
2026-12-17; lenses.md L18.11, L18.12, L18.19; decisions DC, MC, UD, IU,
ND2, IB).

  python3 V0026__one_certainty_list.py <db> [--dry-run]

`Certainty` (SURE, PROBABLE, GUESSED, UNKNOWN) replaces `MountCertainty`;
the field keeps its name `mountCertainty` (IB). One transaction:

 1. Column swap of camera_lens.mount_certainty (new column with the new
    CHECK, copy, drop the old, rename; the column is then last in
    camera_lens): NOT NULL DEFAULT 'UNKNOWN' (ND2). CERTAIN -> SURE,
    PARTLY -> PROBABLE, UNCLEAR -> GUESSED, empty -> UNKNOWN (IU: the 666
    lenses that V0024 moved to the Unknown mount and left empty).
 2. Lens form `lensForm`: a `Mandatory` row on the SELECT `mountCertainty`
    (ND2), appended to its children (no row moves).

Frozen counts after V0024 (with V0022, same in both DBs): CERTAIN 10,255,
PARTLY 375, UNCLEAR 0, empty 666 (all on mount 53 "Unknown mount") ->
SURE 10,255, PROBABLE 375, GUESSED 0, UNKNOWN 666. The script checks
them before and after, checks that the lens form element is as V0025
left it (found by code and parent, never by id), and that a NULL
certainty is refused afterwards; any difference stops it with nothing
written. A real run is refused when the ledger already holds V0026; the
ledger row is written in the same transaction. The Db helper is a copy
of V0019's (ledger checksum, L18.19).
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0026'
NAME = 'one_certainty_list'

CERTAINTIES = ('SURE', 'PROBABLE', 'GUESSED', 'UNKNOWN')
NEW_DDL = ("varchar(255) not null default 'UNKNOWN' check ((mount_certainty_new in ("
           + ','.join(f"'{c}'" for c in CERTAINTIES) + ')))')
MAPPING = {'CERTAIN': 'SURE', 'PARTLY': 'PROBABLE', 'UNCLEAR': 'GUESSED'}
UNKNOWN_MOUNT = 53

BEFORE = {'CERTAIN': 10255, 'PARTLY': 375, None: 666}
AFTER = {'SURE': 10255, 'PROBABLE': 375, 'UNKNOWN': 666}
LENSES = 11296

LENS_FORM = 'lensForm'
LENS_FORM_ELEMENTS = ['model', 'mount', 'applicationArea', 'fromYear', 'toYear', 'mountCertainty']
CERTAINTY_CHILDREN = [('mountCertainty_type', 'SELECT', 'DataFormElementType'),
                      ('mountCertainty', None, 'DataBinding'),
                      ('true', None, 'Editable')]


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


def by_code(db, parent, type_code, expected, what):
    rows = db.children(parent, type_code)
    codes = [r[1] for r in rows]
    if codes != expected:
        raise Stop(f'{what}: expected {expected}, found {codes}')
    return {r[1]: r[0] for r in rows}


# ── data ────────────────────────────────────────────────────────────

def certainties(conn):
    return dict(conn.execute('SELECT mount_certainty, count(*) FROM camera_lens GROUP BY 1').fetchall())


def check_before(conn):
    lenses = conn.execute('SELECT count(*) FROM camera_lens').fetchone()[0]
    if lenses != LENSES:
        raise Stop(f'lenses before: expected {LENSES}, found {lenses}')
    got = certainties(conn)
    if got != BEFORE:
        raise Stop(f'mount certainties before: expected {BEFORE}, found {got}')
    off = conn.execute('SELECT count(*) FROM camera_lens WHERE mount_certainty IS NULL AND mount_id IS NOT ?',
                       (UNKNOWN_MOUNT,)).fetchone()[0]
    if off:
        raise Stop(f'{off} lenses with an empty certainty are not on the Unknown mount')
    cols = {r[1]: r for r in conn.execute('PRAGMA table_info(camera_lens)')}
    if 'mount_certainty' not in cols or 'mount_certainty_new' in cols:
        raise Stop(f'camera_lens columns are not as V0024 left them: {sorted(cols)}')
    used = conn.execute("""SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = 'camera_lens'
                           AND sql LIKE '%mount_certainty%'""").fetchall()
    if used:
        raise Stop(f'indexes on mount_certainty: {used}')


def swap_column(conn):
    conn.execute(f'ALTER TABLE camera_lens ADD COLUMN mount_certainty_new {NEW_DDL}')
    for old, new in MAPPING.items():
        conn.execute('UPDATE camera_lens SET mount_certainty_new = ? WHERE mount_certainty = ?', (new, old))
    conn.execute("UPDATE camera_lens SET mount_certainty_new = 'UNKNOWN' WHERE mount_certainty IS NULL")
    conn.execute('ALTER TABLE camera_lens DROP COLUMN mount_certainty')
    conn.execute('ALTER TABLE camera_lens RENAME COLUMN mount_certainty_new TO mount_certainty')


def check_after(conn):
    got = certainties(conn)
    if got != AFTER:
        raise Stop(f'certainties after: expected {AFTER}, found {got}')
    on_unknown = dict(conn.execute('SELECT mount_certainty, count(*) FROM camera_lens WHERE mount_id = ? GROUP BY 1',
                                   (UNKNOWN_MOUNT,)).fetchall())
    if on_unknown != {'UNKNOWN': 666}:
        raise Stop(f'certainties on the Unknown mount: {on_unknown}')
    col = {r[1]: r for r in conn.execute('PRAGMA table_info(camera_lens)')}.get('mount_certainty')
    if col is None or col[3] != 1 or col[4] != "'UNKNOWN'":
        raise Stop(f'mount_certainty column: {col}')
    lenses = conn.execute('SELECT count(*) FROM camera_lens').fetchone()[0]
    if lenses != LENSES:
        raise Stop(f'lenses after: expected {LENSES}, found {lenses}')
    # NULL and an old value are refused; a row without the column gets UNKNOWN (ND2)
    lens = conn.execute('SELECT id, model_id, mount_id FROM camera_lens ORDER BY id LIMIT 1').fetchone()
    for value in (None, 'CERTAIN'):
        conn.execute('SAVEPOINT probe')
        try:
            conn.execute('UPDATE camera_lens SET mount_certainty = ? WHERE id = ?', (value, lens[0]))
            raise Stop(f'mount_certainty {value!r} was accepted')
        except sqlite3.IntegrityError:
            pass
        finally:
            conn.execute('ROLLBACK TO probe')
            conn.execute('RELEASE probe')
    conn.execute('SAVEPOINT probe')
    try:
        conn.execute("INSERT INTO camera_lens (model_id, mount_id, application_area) VALUES (?, ?, 'PROJECTION')",
                     (lens[1], lens[2]))
        default = conn.execute('SELECT mount_certainty FROM camera_lens WHERE id = last_insert_rowid()').fetchone()[0]
    finally:
        conn.execute('ROLLBACK TO probe')
        conn.execute('RELEASE probe')
    if default != 'UNKNOWN':
        raise Stop(f'a new lens gets {default!r}, not UNKNOWN')
    if conn.execute('SELECT count(*) FROM camera_lens').fetchone()[0] != LENSES:
        raise Stop('the probe row was not rolled back')


# ── configuration ───────────────────────────────────────────────────

def mandatory(db, report):
    lens_form = db.one("""SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id
                          WHERE t.code = 'DataForm' AND o.code = ?""", (LENS_FORM,), LENS_FORM)
    el = by_code(db, lens_form, 'DataFormElement', LENS_FORM_ELEMENTS, LENS_FORM)
    children = [(c[1], c[2], c[3]) for c in db.children(el['mountCertainty'])]
    if children != CERTAINTY_CHILDREN:
        raise Stop(f'{LENS_FORM}.mountCertainty: expected {CERTAINTY_CHILDREN}, found {children}')
    db.insert('true', None, el['mountCertainty'], 'Mandatory')
    after = [(c[1], c[2], c[3]) for c in db.children(el['mountCertainty'])]
    if after != CERTAINTY_CHILDREN + [('true', None, 'Mandatory')]:
        raise Stop(f'{LENS_FORM}.mountCertainty after: {after}')
    report.append(f'{LENS_FORM}.mountCertainty: Mandatory row added (id '
                  + str(db.conn.execute('SELECT MAX(id) FROM app_config_object').fetchone()[0]) + ')')


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    path, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(path, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {path}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0025'").fetchone():
        raise Stop('needs V0025')
    report = []
    conn.execute('BEGIN')
    try:
        check_before(conn)
        swap_column(conn)
        check_after(conn)
        mandatory(Db(conn), report)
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
    print('  mount_certainty: CERTAIN 10,255 -> SURE, PARTLY 375 -> PROBABLE, UNCLEAR 0 -> GUESSED, '
          'empty 666 -> UNKNOWN; NOT NULL DEFAULT UNKNOWN')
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
