#!/usr/bin/env python3
"""V0018 Lens models: focal kind, numbers, note, elements/groups (topic
CW51A, phase W8, app use AU4; 2026-12-15; lenses.md L17.8).

  python3 V0018__lens_focal_kind_data.py <db> [--dry-run]

Schema (each column only if it is missing, PRAGMA guard; Hibernate's
ddl-auto=update may have added it already):

- camera_lens_model.focal_kind with the CHECK constraint Hibernate writes
  for an enum column (values UNIFOCAL, VARIOFOCAL, RANGE, UNKNOWN);
- note (text), element_count, group_count (integers).

Data, per lens model (review 4 R4-1, R4-8; review 5 R5-3, R5-4, R5-9;
review 6 R6-6; decisions N7, N8, N9):

1. Focal kind: the 17 rows whose numbers were misread from sizes, inches
   or catalogue numbers (MISREAD, each checked against its focal text)
   become UNKNOWN and lose their focal numbers; otherwise no focal number
   -> UNKNOWN; "to" > "from" -> VARIOFOCAL if kind = ZOOM, else RANGE;
   one value -> UNIFOCAL.
2. "To" (focal and aperture) is emptied for UNIFOCAL and UNKNOWN.
3. Note: an old focal or aperture text that says more than the numbers
   left after steps 1-2 goes into the note, as
   "Focal: <text> · Aperture: <text>" (only the parts that say more).
   The rule: trim, comma -> point, no spaces, every dash -> "–", no
   trailing "mm" (focal), no leading "f/" or "1:" (aperture), "50.0" ->
   "50"; the result is compared with the numbers written the same way
   ("24–70", "2.8"; "to" only when it differs from "from"). A text that
   is only a placeholder ("–", "—", "-", "?") says nothing and is not
   copied.
4. Design: a clean "n/m" sets elements = n, groups = m and is cleared;
   "n/?" sets elements only and keeps its text; every other text stays.

The old text columns focal and aperture are neither read by the app nor
changed here; they stay in the table until the topic "Lens model update"
(N8), so nothing can be lost.

The run stops without writing anything if the focal kind counts differ
from the frozen ones (R6-6): VARIOFOCAL 1,615, RANGE 570, UNIFOCAL 4,877,
UNKNOWN 727 (+1 where the dev test row 7790 "TestLens001" exists), if a
misread row's text differs, or if any row already has a focal kind. A
real run is refused when the ledger already holds V0018; the ledger row
is written in the same transaction.
"""
import hashlib
import os
import re
import sqlite3
import sys
from collections import Counter
from datetime import datetime, timezone

VERSION = 'V0018'
NAME = 'lens_focal_kind_data'

KINDS = ('UNIFOCAL', 'VARIOFOCAL', 'RANGE', 'UNKNOWN')

# Review 6 R6-6 / decision N9: id -> its focal text (the same in dev and snapshot)
MISREAD = {
    305: '3×–1×',
    872: 'wie Einzelglieder 1 : 12,5',
    886: '4 Brennweiten',
    892: '5 Größen (u. a. 97, 118)',
    898: '142–208 (Satz von 1897)',
    1125: '127 (5 Zoll)',
    1131: 'Nr. 1–3',
    1138: '2 Größen',
    1145: 'Nr. 1–5',
    1146: 'bis 432 mm (17 Zoll)',
    2123: '8½–14 inch',
    2793: 'unbekannt (Größen A2, A3, 2B, No. 1–3; Öffnungen 2¼ bis 5 Zoll)',
    2851: 'unbekannt (Öffnungen 2½ Zoll und mehr)',
    3385: '5½–12 inch',
    5701: '152 (6 Zoll)',
    5704: '184–432 (7¼, 12, 17 Zoll)',
    7434: 'unbekannt (Platten 4¼ × 3¼ bis 22 × 18 Zoll)',
}

EXPECTED = {'VARIOFOCAL': 1615, 'RANGE': 570, 'UNIFOCAL': 4877, 'UNKNOWN': 727}
DEV_TEST_ROW = (7790, 'TestLens001')  # dev only, deleted in W9; UNKNOWN (no focal numbers)

PLACEHOLDERS = {'–', '?', ''}
CLEAN_DESIGN = re.compile(r'\s*(\d+)\s*/\s*(\d+)\s*')
ELEMENTS_ONLY = re.compile(r'\s*(\d+)\s*/\s*\?\s*')

COLUMNS = [
    ('focal_kind', "varchar(255) check ((focal_kind in ('UNIFOCAL','VARIOFOCAL','RANGE','UNKNOWN')))"),
    ('note', 'varchar(1000)'),
    ('element_count', 'integer'),
    ('group_count', 'integer'),
]


class Stop(Exception):
    pass


def number(x):
    """A number as the note rule writes it: at most 2 decimals, no trailing zeros."""
    return ('%.2f' % x).rstrip('0').rstrip('.')


def numbers(lo, hi):
    if lo is None:
        return None
    if hi is None or hi == lo:
        return number(lo)
    return number(lo) + '–' + number(hi)


def normalised(text, aperture):
    t = text.strip().replace(',', '.')
    t = re.sub(r'\s+', '', t)
    t = re.sub(r'[-‐‑‒—−]', '–', t)
    if aperture:
        t = re.sub(r'^(f/|1:)', '', t)
    else:
        t = re.sub(r'mm$', '', t)
    return re.sub(r'(\d+)\.0(?!\d)', r'\1', t)


def says_more(text, lo, hi, aperture):
    """'more' (numbers left, text differs), 'only' (no numbers left) or None."""
    if text is None or normalised(text, aperture) in PLACEHOLDERS:
        return None
    shown = numbers(lo, hi)
    if shown is None:
        return 'only'
    return 'more' if normalised(text, aperture) != shown else None


def add_columns(conn):
    have = {r[1] for r in conn.execute('PRAGMA table_info(camera_lens_model)')}
    added = []
    for name, ddl in COLUMNS:
        if name not in have:
            conn.execute(f'ALTER TABLE camera_lens_model ADD COLUMN {name} {ddl}')
            added.append(name)
    return added


def migrate(conn):
    rows = conn.execute("""SELECT id, name, kind, focal, focal_min, focal_max, aperture, aperture_min,
                                  aperture_max, elements_groups, focal_kind
                           FROM camera_lens_model ORDER BY id""").fetchall()
    if any(r[10] is not None for r in rows):
        raise Stop('some lens models have a focal kind already')
    by_id = {r[0]: r for r in rows}
    for mid, text in MISREAD.items():
        if mid not in by_id or by_id[mid][3] != text:
            raise Stop(f'misread row {mid}: expected focal text {text!r}, found '
                       f'{by_id[mid][3] if mid in by_id else "no row"!r}')

    kinds = Counter()
    notes = Counter()
    design = Counter()
    updates = []
    for mid, name, kind, focal, fmin, fmax, ap, amin, amax, eg, _ in rows:
        if mid in MISREAD:
            fk, fmin, fmax = 'UNKNOWN', None, None
        elif fmin is None:
            fk = 'UNKNOWN'
        elif fmax is not None and fmax > fmin:
            fk = 'VARIOFOCAL' if kind == 'ZOOM' else 'RANGE'
        else:
            fk = 'UNIFOCAL'
        if fk in ('UNIFOCAL', 'UNKNOWN'):
            fmax, amax = None, None
        kinds[fk] += 1

        parts = []
        f_more = says_more(focal, fmin, fmax, False)
        a_more = says_more(ap, amin, amax, True)
        if f_more:
            parts.append('Focal: ' + focal.strip())
            notes['focal ' + f_more] += 1
        if a_more:
            parts.append('Aperture: ' + ap.strip())
            notes['aperture ' + a_more] += 1
        note = ' · '.join(parts) or None
        if note:
            notes['notes'] += 1

        elements = groups = None
        new_design = eg
        if eg is not None and eg.strip():
            m = CLEAN_DESIGN.fullmatch(eg)
            if m:
                elements, groups, new_design = int(m[1]), int(m[2]), None
                design['clean n/m (cleared)'] += 1
            elif ELEMENTS_ONLY.fullmatch(eg):
                elements = int(ELEMENTS_ONLY.fullmatch(eg)[1])
                design['n/? (elements, text kept)'] += 1
            else:
                design['other (text kept)'] += 1
        updates.append((fk, fmin, fmax, amax, note, elements, groups, new_design, mid))

    expected = dict(EXPECTED)
    if DEV_TEST_ROW[0] in by_id and by_id[DEV_TEST_ROW[0]][1] == DEV_TEST_ROW[1]:
        expected['UNKNOWN'] += 1
    got = {k: kinds[k] for k in KINDS}
    if got != {k: expected[k] for k in KINDS}:
        raise Stop(f'focal kind counts differ: expected {expected}, found {got}')

    conn.executemany("""UPDATE camera_lens_model SET focal_kind = ?, focal_min = ?, focal_max = ?,
                               aperture_max = ?, note = ?, element_count = ?, group_count = ?,
                               elements_groups = ? WHERE id = ?""", updates)
    return len(rows), got, notes, design


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    db, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(db, isolation_level=None)
    if conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone() and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {db}')
    if not conn.execute("SELECT 1 FROM db_migration WHERE version = 'V0017'").fetchone():
        raise Stop('needs V0017')
    conn.execute('BEGIN')
    try:
        added = add_columns(conn)
        total, kinds, notes, design = migrate(conn)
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
    print(f'  columns added: {", ".join(added) or "none (present already)"}')
    print(f'  {total} lens models; focal kind: ' + ', '.join(f'{k} {kinds[k]:,}' for k in KINDS))
    print(f'  misread rows -> UNKNOWN: {len(MISREAD)} ({", ".join(map(str, MISREAD))})')
    print('  note: ' + ', '.join(f'{k} {v:,}' for k, v in sorted(notes.items())))
    print('  design: ' + ', '.join(f'{k} {v:,}' for k, v in sorted(design.items())))
    print(f'{"DRY RUN (nothing written)" if dry else "applied"}: {db}')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv))
    except Stop as e:
        print(f'{VERSION}: {e}', file=sys.stderr)
        sys.exit(2)
