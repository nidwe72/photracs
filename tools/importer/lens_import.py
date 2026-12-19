#!/usr/bin/env python3
"""Export importer of the lens model update (phase B0; lenses.md L18.18,
L18.19 track B, L18.32; decisions UR, UF, IA, RP, XF, PL).

  tools/importer/lens_import.py <db> [<export folder>] [--prices <folder>] [options]

    --phase B1 B3 ...   phases to run (default: all with export fields)
    --write B0 ...      phases to store; the others only plan ("would store")
    --baseline <db>     the end-of-track-A backup for the hand-edit check (IA)
    --review <file.md>  write the counts and the review list (Markdown)
    --tsv <file.tsv>    the full review list as TSV
    --prices <folder>   knowhowAi lens-prices/*.yaml for B5 (read directly, no
                        export file, decision XF P6); the snapshot in git is
                        exports/lens-prices-<date>/
    --setup <file>      knowhowAi lenses.sqlite for B9 (surfaces, aspherics, zoom
                        data: in no export file, read by design id); the copy in
                        git is tools/migrations/lenses/lenses.sqlite (sha-pinned)
    --dry-run           run the writers, then roll back

The export folder holds the knowhowAi files (one per area); each delivered
export is kept as a snapshot in git under tools/importer/exports/ (UR), and
the importer warns when it reads files from elsewhere. Every phase prints
"in = stored + listed as skipped" per file (XF); a phase whose counts do not
balance stops the run with nothing written. Matching is by source key
(KS); an area is a phase (IA): each phase takes only its own fields
(lensimport/fieldmap.py). Rows photracs changed since the baseline are not
overwritten but listed (IA). Writers so far: B0 (sources.yaml -> source),
B1 (lens_model_dating.yaml -> model dating, new models with their version /v1),
B2 (image_formats.yaml, mounts.yaml -> formats, mounts, generations),
B3 (lens.yaml, lens_model.yaml -> versions with their facts, filters, hoods,
order codes and prices when new; the lenses, updated in place by replaces or
new, with mechanism, focus drive and notes; converter factors),
B4 (shutters.yaml, lens.yaml -> shutters, sizes, shutter-producer roles; the
shutter options replace the one UNKNOWN option of A4a / B3),
B5 (lens prices -> camera_lens_market_price with one source per page),
B6 (companies.yaml, brands.yaml, lens_model.yaml -> companies, relations, brands,
builders; with the export v2's `relation_direction` the relations get their
direction and are turned round where photracs held them the other way, B6b),
B7 (lens_model.yaml -> model summary, description, note, milestone, name
list and model relations),
B8 (construction_types.yaml, patents.yaml, constructions.yaml, lens_model.yaml
-> construction types, patents, constructions with features, patent and model
links; bare constructions for photracs models with counts, a type or a design
text and no construction; refuted links as model notes; the model counts
compared with the construction, NH),
B9 (lenses.sqlite with --setup, constructions.yaml -> surfaces, aspheric
coefficients, zoom positions and gaps of the constructions, 1:1 by design id),
B10 (lines.yaml -> lens lines with producer, group parent, years, note and
members; the system lines placed as the export sorted them).
The pilot import runs only on a copy of the database (PL).
"""
import argparse
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from lensimport import fieldmap  # noqa: E402
from lensimport.checks import Importer, WRITERS  # noqa: E402
from lensimport.export import PRICES, ExportError, load_dir, load_prices, sha256  # noqa: E402
from lensimport.store import SETUP_SHA256, Baseline, connect, has_table  # noqa: E402

SNAPSHOTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'exports')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('db')
    ap.add_argument('export', nargs='?')
    ap.add_argument('--prices')
    ap.add_argument('--setup')
    ap.add_argument('--phase', nargs='*')
    ap.add_argument('--write', nargs='*', default=[])
    ap.add_argument('--baseline')
    ap.add_argument('--review')
    ap.add_argument('--tsv')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args(argv)

    if not os.path.isfile(a.db):
        print(f'lens_import: no database file {a.db}', file=sys.stderr)
        return 1
    if not a.export and not a.prices:
        print('lens_import: give an export folder, --prices <folder> or both', file=sys.stderr)
        return 1
    files, unknown, sums = {}, [], None
    try:
        if a.export:
            files, unknown = load_dir(a.export)
        if a.prices:
            files[PRICES], sums = load_prices(a.prices)
    except ExportError as e:
        print(f'lens_import: {e}', file=sys.stderr)
        return 2
    for folder in (a.export, a.prices):
        if folder and not os.path.abspath(folder).startswith(SNAPSHOTS + os.sep):
            print(f'warning: {folder} is not a snapshot under {SNAPSHOTS} (UR: keep every imported export in git)')
    for name in files:
        if name == PRICES:
            digest = hashlib.sha256(sums.encode('utf-8')).hexdigest()
            print(f'read     {name:26} {len(files[name]["records"]):6} records  '
                  f'{sums.count(chr(10))} files, sha256 of their SHA256SUMS {digest[:16]}')
            continue
        print(f'read     {name:26} {len(files[name]["records"]):6} records  sha256 {sha256(os.path.join(a.export, name))[:16]}')
    if a.setup:
        if not os.path.isfile(a.setup):
            print(f'lens_import: no setup file {a.setup}', file=sys.stderr)
            return 1
        digest = sha256(a.setup)
        print(f'read     {os.path.basename(a.setup):26}        setup DB  sha256 {digest[:16]}')
        if digest != SETUP_SHA256:
            print(f'warning: {a.setup} is not the pinned lenses.sqlite ({SETUP_SHA256[:16]})')
    for name in unknown:
        print(f'unknown  {name} (not an export file of the request: not read)')

    bad = fieldmap.check_map()
    if bad:
        print('lens_import: field map broken: ' + '; '.join(bad), file=sys.stderr)
        return 2
    phases = a.phase or [p for p in fieldmap.PHASES
                         if any(p in fieldmap.phases_of_file(f) for f in files) or p == 'B12'
                         or (p == 'B9' and a.setup)]
    phases = [p for p in fieldmap.PHASES if p in phases]
    write = list(a.write or [])
    if any(p not in phases for p in write):
        print('lens_import: --write names a phase not in --phase', file=sys.stderr)
        return 1
    missing = [p for p in write if p not in WRITERS]
    if missing:
        print(f'lens_import: no writer for {", ".join(missing)} yet (built: {", ".join(sorted(WRITERS))})',
              file=sys.stderr)
        return 1

    if a.baseline and os.path.realpath(a.baseline) == os.path.realpath(a.db):
        print('lens_import: the baseline must be another file (the end-of-track-A backup)', file=sys.stderr)
        return 1
    conn = connect(a.db)
    if ('B0' in write or 'B5' in write) and not has_table(conn, 'source'):
        print('lens_import: the database has no table source: apply V0039 first', file=sys.stderr)
        return 1
    if 'B5' in write and not has_table(conn, 'camera_lens_market_price'):
        print('lens_import: the database has no table camera_lens_market_price: apply V0040 first', file=sys.stderr)
        return 1
    if 'B3' in write and not has_table(conn, 'filter_system'):
        print('lens_import: the database has no table filter_system: apply V0051 first', file=sys.stderr)
        return 1
    if 'B7' in write and not has_table(conn, 'camera_lens_model_relation'):
        print('lens_import: the database has no table camera_lens_model_relation: apply V0047 first', file=sys.stderr)
        return 1
    if 'B8' in write and not has_table(conn, 'camera_lens_construction'):
        print('lens_import: the database has no table camera_lens_construction: apply V0056 first', file=sys.stderr)
        return 1
    if 'B10' in write and not has_table(conn, 'camera_lens_line'):
        print('lens_import: the database has no table camera_lens_line: apply V0061 first', file=sys.stderr)
        return 1
    if 'B9' in write and not has_table(conn, 'camera_lens_surface'):
        print('lens_import: the database has no table camera_lens_surface: apply V0059 first', file=sys.stderr)
        return 1
    baseline = Baseline(conn, a.baseline) if a.baseline else None
    conn.execute('BEGIN')
    try:
        imp = Importer(files, conn, baseline, setup=a.setup)
        review = imp.run(phases, write)
        unbalanced = review.balanced()
        if unbalanced:
            raise RuntimeError(f'counts do not balance: {unbalanced}')
        if write and not a.dry_run:
            conn.execute('COMMIT')
        else:
            conn.execute('ROLLBACK')
    except BaseException:
        conn.execute('ROLLBACK')
        raise
    finally:
        if baseline:
            baseline.detach()
    for line in review.count_lines('stored/would store'):
        print(line)
    kinds = {}
    for it in review.items:
        kinds[(it[0], it[2])] = kinds.get((it[0], it[2]), 0) + 1
    for (p, k), n in sorted(kinds.items()):
        print(f'review   {p:4} {k:17} {n:5}')
    what = ' + '.join(os.path.basename(os.path.normpath(x)) for x in (a.export, a.prices) if x)
    title = f'Import review: {what} into {os.path.basename(a.db)}'
    if a.review:
        with open(a.review, 'w', encoding='utf-8') as f:
            f.write(review.markdown(title, 'stored / would store', limit=40))
    if a.tsv:
        with open(a.tsv, 'w', encoding='utf-8') as f:
            f.write(review.tsv())
    state = ('written: ' + ', '.join(write)) if write and not a.dry_run else 'nothing written'
    print(f'{state} ({", ".join(p for p in phases if p not in write)} planned only): {a.db}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
