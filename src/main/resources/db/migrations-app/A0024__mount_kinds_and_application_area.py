#!/usr/bin/env python3
"""V0024 Mount kinds and application area: schema and data (lens model
update, phase A1a; 2026-12-17; lenses.md L18.6, L18.18, L18.19;
decisions PM, MK, EC, FG, PJ, AA, UA, UM, IU, IK, EA, MCK, XM, XU, XP,
ND2).

  python3 V0024__mount_kinds_and_application_area.py <db> [--dry-run]

Every lens gets a mount and an application area; the mount kind only
says how a lens attaches. One transaction, in this order:

 1. camera_lens.application_area NOT NULL DEFAULT 'CAMERA' with CHECK
    (CAMERA, ENLARGER, CINE, PROJECTION) (ND2; PRAGMA guard: only if
    missing). Existing rows get CAMERA.
 2. Areas: mount 31 Cine -> CINE (34), 104 Projection -> PROJECTION (4),
    41 Enlarger -> ENLARGER (55); then, only on lenses still CAMERA,
    ENLARGER for every lens on mount 67 "M39 enlarger" and every lens
    whose model has lens type ENLARGER (EA).
 3. Delete the 15 lenses on Fixed (43) whose model also has a lens on
    Rollei SLX/6000 (112) (a parser artefact). The frozen list of their
    ids must match the rule exactly before the delete; afterwards the
    count must be 11,296 and every other lens id still there.
 4. Drop uk_camera_lens_model_mount; move the lenses without a mount and
    those of 31 / 41 / 104 to mount 53 (51 + 522 + 55 + 34 + 4 = 666);
    the mount certainty of all 666 becomes empty (UNKNOWN exists from
    A2a on, which maps empty -> UNKNOWN; IU); create
    uk_camera_lens_model_mount_area (model, mount, area; UA).
 5. Column swap of camera_lens_mount.kind (new column with the new
    CHECK, copy, drop the old, rename): BAYONET, THREAD, BARREL, SHUTTER,
    ATTACHMENT, FIXED, UNKNOWN, ADAPTER_SYSTEM, NULL allowed (IK).
    13 / 25 / 33 / 107 -> ATTACHMENT, 67 M39 enlarger -> THREAD,
    53 -> UNKNOWN; Visoflex (124), Ricoh GXR (108) and Mamiya C (75,
    MCK) stay without a kind until the export's mounts file (SM).
 6. Mount 53 "Interchangeable (general)" becomes "Unknown mount" with the
    source key mount:unknown (XU).
 7. Delete the two mount-producer rows of mount 3 "X-Mount" (6 ->
    Fujifilm, 9 -> testCP001), then mount 3 (XM); delete mounts 31, 41
    and 104 (EC, PJ).

The lens source keys are not changed (XP). No config rows are touched,
so V0019's Db helper is not needed here.

The script checks the frozen state first (counts, the touched mounts by
id, name, kind and lens count, the two mapping rows, the 15 ids) and the
frozen result at the end (lenses 11,296, mounts 125 all with a source
key, mappings 7, Fixed 243, none without a mount, 666 on the Unknown
mount all with an empty certainty, the areas, the kinds); any difference
stops it with nothing written. A real run is refused when the ledger
already holds V0024; the ledger row is written in the same transaction.
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0024'
NAME = 'mount_kinds_and_application_area'

AREAS = ('CAMERA', 'ENLARGER', 'CINE', 'PROJECTION')
KINDS = ('BAYONET', 'THREAD', 'BARREL', 'SHUTTER', 'ATTACHMENT', 'FIXED', 'UNKNOWN', 'ADAPTER_SYSTEM')
AREA_DDL = ("varchar(255) not null default 'CAMERA' check ((application_area in ("
            + ','.join(f"'{a}'" for a in AREAS) + ')))')
KIND_DDL = 'varchar(255) check ((kind_new in (' + ','.join(f"'{k}'" for k in KINDS) + ')))'

UNKNOWN_MOUNT, CINE, ENLARGER, PROJECTION, M39_ENLARGER, X_MOUNT = 53, 31, 41, 104, 67, 3
FIXED, ROLLEI_SLX = 43, 112

# id -> (name, kind, source key, lenses) before the script
MOUNTS_BEFORE = {
    3: ('X-Mount', None, None, 0),
    13: ('Attachment/front element', 'OTHER', 'mount:attachment', 25),
    25: ('Canon EX (interchangeable front element)', 'OTHER', 'mount:canon-ex', 4),
    31: ('Cine (small gauge)', 'CINE', 'mount:cine', 34),
    33: ('Contaflex interchangeable front element', 'OTHER', 'mount:contaflex-front', 9),
    41: ('Enlarger', 'ENLARGER', 'mount:enlarger', 55),
    43: ('Fixed (built in)', 'FIXED', 'mount:fixed', 258),
    53: ('Interchangeable (general)', 'ADAPTER_SYSTEM', 'mount:interchangeable', 51),
    67: ('M39 enlarger', 'ENLARGER', 'mount:m39-enlarger', 14),
    75: ('Mamiya C (TLR)', 'OTHER', 'mount:mamiya-c', 8),
    104: ('Projection/lantern', 'OTHER', 'mount:projection', 4),
    107: ('Kodak Retina interchangeable front element', 'OTHER', 'mount:retina-front', 9),
    108: ('Ricoh GXR', 'OTHER', 'mount:ricoh-gxr', 5),
    112: ('Rollei SLX/6000', 'BAYONET', 'mount:rollei-slx', 25),
    124: ('Visoflex', 'OTHER', 'mount:visoflex', 11),
}
# new kind by mount id; every other mount keeps its kind (which must be a new one)
KIND_BY_ID = {13: 'ATTACHMENT', 25: 'ATTACHMENT', 33: 'ATTACHMENT', 107: 'ATTACHMENT',
              67: 'THREAD', 53: 'UNKNOWN', 75: None, 108: None, 124: None}
DELETED_MOUNTS = (X_MOUNT, CINE, ENLARGER, PROJECTION)
# camera_lens_mount_2_camera_producer rows of X-Mount: id -> (mount, camera producer)
X_MOUNT_MAPPINGS = {6: (3, 5), 9: (3, 10)}

# The 15 lenses on Fixed whose model also has a lens on Rollei SLX/6000 (review 10)
ROLLEI_DUPLICATES = (3111, 3116, 3121, 3127, 3134, 3814, 5678, 6981, 6994, 7880, 8664, 8680, 9741, 9753, 9759)

BEFORE = {'lenses': 11311, 'mounts': 129, 'mounts with a source key': 128, 'mappings': 9,
          'lenses without a mount': 522}
AFTER = {'lenses': 11296, 'mounts': 125, 'mounts with a source key': 125, 'mappings': 7,
         'lenses without a mount': 0, 'lenses on Fixed': 243, 'lenses on the Unknown mount': 666,
         'Unknown mount lenses with a certainty': 0}
AREAS_AFTER = {'CAMERA': 11150, 'ENLARGER': 108, 'CINE': 34, 'PROJECTION': 4}
AREAS_ON_UNKNOWN = {'CAMERA': 566, 'ENLARGER': 62, 'CINE': 34, 'PROJECTION': 4}


class Stop(Exception):
    pass


def one(conn, sql, *args):
    return conn.execute(sql, args).fetchone()[0]


def counts(conn):
    return {
        'lenses': one(conn, 'SELECT count(*) FROM camera_lens'),
        'mounts': one(conn, 'SELECT count(*) FROM camera_lens_mount'),
        'mounts with a source key': one(conn, 'SELECT count(*) FROM camera_lens_mount WHERE source_key IS NOT NULL'),
        'mappings': one(conn, 'SELECT count(*) FROM camera_lens_mount_2_camera_producer'),
        'lenses without a mount': one(conn, 'SELECT count(*) FROM camera_lens WHERE mount_id IS NULL'),
    }


def check_before(conn):
    got = counts(conn)
    if got != BEFORE:
        raise Stop(f'counts before differ: expected {BEFORE}, found {got}')
    for mid, expected in MOUNTS_BEFORE.items():
        row = conn.execute('SELECT name, kind, source_key, (SELECT count(*) FROM camera_lens WHERE mount_id = m.id) '
                           'FROM camera_lens_mount m WHERE id = ?', (mid,)).fetchone()
        if row != expected:
            raise Stop(f'mount {mid}: expected {expected}, found {row}')
    for mid, expected in X_MOUNT_MAPPINGS.items():
        row = conn.execute('SELECT camera_lens_mount_id, camera_producer_id FROM camera_lens_mount_2_camera_producer '
                           'WHERE id = ?', (mid,)).fetchone()
        if row != expected:
            raise Stop(f'mount mapping {mid}: expected {expected}, found {row}')
    used = conn.execute('SELECT id FROM camera_lens_mount_2_camera_producer WHERE camera_lens_mount_id IN '
                        f'({",".join("?" * len(DELETED_MOUNTS))}) ', DELETED_MOUNTS).fetchall()
    if sorted(r[0] for r in used) != sorted(X_MOUNT_MAPPINGS):
        raise Stop(f'mount mappings of the deleted mounts: {used}, expected only {sorted(X_MOUNT_MAPPINGS)}')
    cameras = one(conn, 'SELECT count(*) FROM camera WHERE camera_lens_mount_2_camera_producer_id IN (6, 9)')
    if cameras:
        raise Stop(f'{cameras} cameras use the X-Mount mappings 6 / 9')
    bad = conn.execute(f'SELECT id, kind FROM camera_lens_mount WHERE id NOT IN ({",".join("?" * len(KIND_BY_ID))}) '
                       f'AND id NOT IN ({",".join("?" * len(DELETED_MOUNTS))}) AND (kind IS NULL OR kind NOT IN '
                       f'({",".join("?" * len(KINDS))}))',
                       (*KIND_BY_ID, *DELETED_MOUNTS, *KINDS)).fetchall()
    if bad:
        raise Stop(f'mounts whose kind has no new value: {bad}')


def add_area(conn):
    have = {r[1] for r in conn.execute('PRAGMA table_info(camera_lens)')}
    if 'application_area' in have:
        return False
    conn.execute(f'ALTER TABLE camera_lens ADD COLUMN application_area {AREA_DDL}')
    return True


def set_areas(conn):
    if one(conn, "SELECT count(*) FROM camera_lens WHERE application_area IS NOT 'CAMERA'"):
        raise Stop('some lenses have an application area other than CAMERA already')
    conn.execute("UPDATE camera_lens SET application_area = 'CINE' WHERE mount_id = ?", (CINE,))
    conn.execute("UPDATE camera_lens SET application_area = 'PROJECTION' WHERE mount_id = ?", (PROJECTION,))
    conn.execute("UPDATE camera_lens SET application_area = 'ENLARGER' WHERE mount_id = ?", (ENLARGER,))
    conn.execute("""UPDATE camera_lens SET application_area = 'ENLARGER'
                    WHERE application_area = 'CAMERA'
                      AND (mount_id = ? OR model_id IN (SELECT id FROM camera_lens_model WHERE kind = 'ENLARGER'))""",
                 (M39_ENLARGER,))


def delete_duplicates(conn):
    ids_before = {r[0] for r in conn.execute('SELECT id FROM camera_lens')}
    matching = sorted(r[0] for r in conn.execute(
        """SELECT l.id FROM camera_lens l WHERE l.mount_id = ?
           AND EXISTS (SELECT 1 FROM camera_lens o WHERE o.model_id = l.model_id AND o.mount_id = ?)""",
        (FIXED, ROLLEI_SLX)))
    if matching != sorted(ROLLEI_DUPLICATES):
        raise Stop(f'Rollei duplicates on Fixed: expected {list(ROLLEI_DUPLICATES)}, found {matching}')
    certainties = {r[0] for r in conn.execute(
        f'SELECT DISTINCT mount_certainty FROM camera_lens WHERE id IN ({",".join("?" * len(matching))})', matching)}
    if certainties != {'CERTAIN'}:
        raise Stop(f'Rollei duplicates: expected all CERTAIN, found {certainties}')
    conn.execute(f'DELETE FROM camera_lens WHERE id IN ({",".join("?" * len(matching))})', matching)
    ids_after = {r[0] for r in conn.execute('SELECT id FROM camera_lens')}
    if len(ids_after) != 11296 or ids_after != ids_before - set(ROLLEI_DUPLICATES):
        raise Stop(f'after the delete: {len(ids_after)} lenses; '
                   f'missing besides the 15: {sorted(ids_before - set(ROLLEI_DUPLICATES) - ids_after)[:20]}')


def move_to_unknown(conn):
    conn.execute('DROP INDEX IF EXISTS uk_camera_lens_model_mount')
    conn.execute('UPDATE camera_lens SET mount_id = ? WHERE mount_id IS NULL OR mount_id IN (?, ?, ?)',
                 (UNKNOWN_MOUNT, CINE, ENLARGER, PROJECTION))
    conn.execute('UPDATE camera_lens SET mount_certainty = NULL WHERE mount_id = ?', (UNKNOWN_MOUNT,))
    dup = conn.execute("""SELECT model_id, mount_id, application_area, count(*) FROM camera_lens
                          GROUP BY 1, 2, 3 HAVING count(*) > 1""").fetchall()
    if dup:
        raise Stop(f'lenses sharing model, mount and area: {dup}')
    conn.execute('CREATE UNIQUE INDEX uk_camera_lens_model_mount_area '
                 'ON camera_lens (model_id, mount_id, application_area)')


def swap_kind(conn):
    conn.execute(f'ALTER TABLE camera_lens_mount ADD COLUMN kind_new {KIND_DDL}')
    conn.execute(f'UPDATE camera_lens_mount SET kind_new = kind WHERE kind IN ({",".join("?" * len(KINDS))})', KINDS)
    for mid, kind in KIND_BY_ID.items():
        conn.execute('UPDATE camera_lens_mount SET kind_new = ? WHERE id = ?', (kind, mid))
    conn.execute('ALTER TABLE camera_lens_mount DROP COLUMN kind')
    conn.execute('ALTER TABLE camera_lens_mount RENAME COLUMN kind_new TO kind')


def rename_unknown_and_delete(conn):
    conn.execute("UPDATE camera_lens_mount SET name = 'Unknown mount', source_key = 'mount:unknown' WHERE id = ?",
                 (UNKNOWN_MOUNT,))
    conn.execute(f'DELETE FROM camera_lens_mount_2_camera_producer WHERE id IN ({",".join("?" * len(X_MOUNT_MAPPINGS))})',
                 tuple(X_MOUNT_MAPPINGS))
    left = one(conn, f'SELECT count(*) FROM camera_lens WHERE mount_id IN ({",".join("?" * len(DELETED_MOUNTS))})',
               *DELETED_MOUNTS)
    if left:
        raise Stop(f'{left} lenses still on a mount to be deleted')
    conn.execute(f'DELETE FROM camera_lens_mount WHERE id IN ({",".join("?" * len(DELETED_MOUNTS))})', DELETED_MOUNTS)


def check_after(conn):
    got = counts(conn)
    got['lenses on Fixed'] = one(conn, 'SELECT count(*) FROM camera_lens WHERE mount_id = ?', FIXED)
    got['lenses on the Unknown mount'] = one(conn, 'SELECT count(*) FROM camera_lens WHERE mount_id = ?', UNKNOWN_MOUNT)
    got['Unknown mount lenses with a certainty'] = one(
        conn, 'SELECT count(*) FROM camera_lens WHERE mount_id = ? AND mount_certainty IS NOT NULL', UNKNOWN_MOUNT)
    if got != AFTER:
        raise Stop(f'counts after differ: expected {AFTER}, found {got}')
    areas = dict(conn.execute('SELECT application_area, count(*) FROM camera_lens GROUP BY 1').fetchall())
    if areas != AREAS_AFTER:
        raise Stop(f'areas: expected {AREAS_AFTER}, found {areas}')
    on_unknown = dict(conn.execute('SELECT application_area, count(*) FROM camera_lens WHERE mount_id = ? GROUP BY 1',
                                   (UNKNOWN_MOUNT,)).fetchall())
    if on_unknown != AREAS_ON_UNKNOWN:
        raise Stop(f'areas on the Unknown mount: expected {AREAS_ON_UNKNOWN}, found {on_unknown}')
    no_kind = sorted(r[0] for r in conn.execute('SELECT id FROM camera_lens_mount WHERE kind IS NULL'))
    if no_kind != [75, 108, 124]:
        raise Stop(f'mounts without a kind: expected [75, 108, 124], found {no_kind}')
    for mid, kind in KIND_BY_ID.items():
        if one(conn, 'SELECT kind FROM camera_lens_mount WHERE id = ?', mid) != kind:
            raise Stop(f'mount {mid}: kind is not {kind}')
    unknown = conn.execute('SELECT name, kind, source_key FROM camera_lens_mount WHERE id = ?', (UNKNOWN_MOUNT,)).fetchone()
    if unknown != ('Unknown mount', 'UNKNOWN', 'mount:unknown'):
        raise Stop(f'mount 53: {unknown}')
    return areas, dict(conn.execute('SELECT ifnull(kind, \'(none)\'), count(*) FROM camera_lens_mount GROUP BY 1'))


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    db, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(db, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {db}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0023'").fetchone():
        raise Stop('needs V0023')
    conn.execute('BEGIN')
    try:
        check_before(conn)
        added = add_area(conn)
        set_areas(conn)
        delete_duplicates(conn)
        move_to_unknown(conn)
        swap_kind(conn)
        rename_unknown_and_delete(conn)
        areas, kinds = check_after(conn)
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
    print(f'  application_area: {"added" if added else "present already"}; '
          + ', '.join(f'{a} {areas[a]:,}' for a in AREAS))
    print(f'  deleted the 15 Rollei duplicates on Fixed; lenses {AFTER["lenses"]:,}; 666 on the Unknown mount, '
          'certainty empty')
    print('  mount kinds: ' + ', '.join(f'{k} {v}' for k, v in sorted(kinds.items())))
    print('  mount 53 -> "Unknown mount" (mount:unknown); deleted mappings 6, 9 and mounts 3, 31, 41, 104; '
          f'mounts {AFTER["mounts"]}, mappings {AFTER["mappings"]}')
    print(f'{"DRY RUN (nothing written)" if dry else "applied"}: {db}')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv))
    except Stop as e:
        print(f'{VERSION}: {e}', file=sys.stderr)
        sys.exit(2)
