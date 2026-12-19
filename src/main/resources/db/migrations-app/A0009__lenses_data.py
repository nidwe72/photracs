#!/usr/bin/env python3
"""V0009 Lens data (lens phase L2, 2026-12-14; lenses.md L4, L5, L16).

Reads the lens sources in cyrodracs/tools/migrations/lenses/ (read-only)
and fills the lens tables of V0007 in one app database:

  python3 V0009__lenses_data.py <db> [--dry-run]

- Companies (lens makers + the camera producers), their name history,
  lens-producer roles; the existing camera producers get their company and
  camera years; mounts (3 matched to existing rows, the rest new, 19 German
  names translated); lens models and one lens per mapped mount. Fuji lens
  data waits (L5.6).
- Rows are matched by source key and only missing ones are added, so
  --dry-run on a migrated database reports 0 to add. A real run is refused
  when the ledger already holds V0009 (L16: no second run on a database in
  use; a re-run only on a restored backup).
- Refuses to run when a source file does not match sources.sha256, or
  sources.sha256 itself changed (its checksum is pinned below, so the
  ledger checksum of this script covers the sources too).
- Writes its ledger row in the same transaction as the data
  (tools/apply-migrations.sh runs it).
"""
import hashlib
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCES = os.path.normpath(os.path.join(HERE, '../../../../../tools/migrations/lenses'))
SOURCES_SHA256 = 'ebcb564e72fb0b81e86f1b3493453475304b1b3de4047cb29693b8b4a1167414'  # sha256 of sources.sha256
VERSION, _, NAME = os.path.basename(__file__).partition('__')
NAME = NAME.rsplit('.', 1)[0]
YAMLS = ['gantt-modern.yaml', 'gantt-historic.yaml', 'gantt-extra.yaml']

# L5.6: Fuji lens data waits until X-Mount is decided.
FUJI_MAKER = 'fujifilm'
FUJI_MOUNTS = {'fujica-x', 'fujifilm-x', 'fujifilm-gfx', 'fuji-gx680', 'fujica-g690'}
# L16: Waldstein is a company without the lens-producer role.
NO_LENS_ROLE = {'waldstein'}

# L4: the existing camera producers (found by name) and their maker.
PRODUCER_MAKER = {
    'Mamiya': 'mamiya', 'Ernemann': 'ernemann', 'Nikon': 'nikon', 'Minolta': 'minolta',
    'Fuji': 'fujifilm', 'ZeissIkon': 'zeiss-ikon', 'Pentax': 'pentax', 'Praktica': 'kw-praktica',
    'Chinon': 'chinon', 'Hasselblad': 'hasselblad', 'Polaroid': 'polaroid', 'Leica': 'leitz',
}
# L4: existing mounts (found by name) and their source mount; X-Mount stays unmatched.
MOUNT_MATCH = {'m42': 'M42', 'nikon-f': 'F-Mount', 'pentax-k': 'K-mount'}

# L3.5: source mount kind -> CameraLensMountKind
MOUNT_KIND = {
    'fassung': 'BARREL', 'verschluss': 'SHUTTER', 'fest': 'FIXED', 'gewinde': 'THREAD',
    'bajonett': 'BAYONET', 'adaptersystem': 'ADAPTER_SYSTEM', 'vergroesserer': 'ENLARGER',
    'kino': 'CINE', 'sonstige': 'OTHER',
}
# L16 (round 22, P2): the 19 German mount names, by source key.
MOUNT_NAME = {
    'fixed': 'Fixed (built in)', 'barrel': 'Barrel', 'shutter': 'Shutter (leaf shutter)',
    'interchangeable': 'Interchangeable (general)', 'enlarger': 'Enlarger',
    'm39-enlarger': 'M39 enlarger', 'cine': 'Cine (small gauge)', 'projection': 'Projection/lantern',
    'attachment': 'Attachment/front element', 'leica-ltm': 'Leica screw mount M39 (LTM)',
    'contax-rf': 'Contax/Kiev rangefinder', 'nikon-s': 'Nikon S (rangefinder)',
    'dkl': 'Deckel bayonet (DKL)', 'contaflex-front': 'Contaflex interchangeable front element',
    'retina-front': 'Kodak Retina interchangeable front element',
    'sigma-ys': 'Sigma YS (adapter system)', 'canon-ex': 'Canon EX (interchangeable front element)',
    'zenit-ts': 'Zenit TS bayonet (Ц)', 'rollei-tlr': 'Rollei bayonet (twin-lens reflex)',
}
# L16 / review 3: name segments the YAML writer split at a comma
# (maker id, segment start year) -> full name. Any other split stops the script.
SPLIT_NAMES = {
    ('kw-praktica', 1990): 'Pentacon GmbH (Marke Praktica; ab 2015 Praktica Ltd, GB)',
    ('foto-quelle', 1957): 'Foto-Quelle (Quelle, Versandhaus)',
    ('chinon', 1997): 'Chinon Industries (Kodak Mehrheitseigner 50,1 %)',
    ('nicca', 1951): 'Nicca Camera Co., Ltd.',
    ('nicca', 1958): 'Daihō Kōgaku (Taiho Optical, Yashica-Tochter)',
    ('vivitar', 1938): 'Ponder & Best, Inc. (Marke Vivitar ab 1964)',
    ('samsung', 2010): 'Samsung Electronics (Kameras, ungefähr)',
}
SEGMENT_KEYS = {'from', 'to', 'name', 'nonphoto'}
CERTAINTY = {'ok': 'CERTAIN', 'teilweise': 'PARTLY', 'unklar': 'UNCLEAR'}
CERTAINTY_RANK = {'CERTAIN': 0, 'PARTLY': 1, 'UNCLEAR': 2}


class Stop(Exception):
    pass


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def check_sources():
    listing = os.path.join(SOURCES, 'sources.sha256')
    if sha256_file(listing) != SOURCES_SHA256:
        raise Stop(f'{listing} changed (pinned {SOURCES_SHA256}); write a new migration')
    for line in open(listing, encoding='utf-8'):
        if not line.strip():
            continue
        want, name = line.split()
        if sha256_file(os.path.join(SOURCES, name)) != want:
            raise Stop(f'source {name} does not match sources.sha256')


def year(v):
    """A year or None ('ongoing', None, anything else)."""
    return v if isinstance(v, int) else None


def short_name(full):
    """L16: the maker-list name without the part in brackets."""
    s = re.sub(r'\s*\([^)]*\)', '', full).strip()
    return s or full


def text(v):
    return v if v not in ('', None) else None


def segment_names(maker):
    out = []
    for s in maker.get('segments') or []:
        extra = [k for k in s if k not in SEGMENT_KEYS]
        key = (maker['id'], s.get('from'))
        if extra:
            if key not in SPLIT_NAMES:
                raise Stop(f'unknown split segment name {key}: {s.get("name")!r} + {extra}')
            name, repaired = SPLIT_NAMES[key], True
        else:
            name, repaired = s['name'], False
        out.append((name, year(s.get('from')), year(s.get('to')), repaired))
    return out


def load_makers():
    makers = {}
    for f in YAMLS:
        with open(os.path.join(SOURCES, f), encoding='utf-8') as fh:
            for m in yaml.safe_load(fh)['makers']:
                if m['id'] in makers:
                    raise Stop(f'maker {m["id"]} twice in the maker lists')
                makers[m['id']] = m
    return makers


class Migration:
    def __init__(self, conn, src, makers):
        self.c, self.src, self.makers = conn, src, makers
        self.added = {}
        self.report = []

    def note(self, section, line):
        self.report.append((section, line))

    def count(self, table, n=1):
        self.added[table] = self.added.get(table, 0) + n

    def one(self, sql, *args):
        r = self.c.execute(sql, args).fetchone()
        return r[0] if r else None

    def insert(self, table, **cols):
        names = ', '.join(cols)
        marks = ', '.join('?' for _ in cols)
        cur = self.c.execute(f'INSERT INTO {table} ({names}) VALUES ({marks})', list(cols.values()))
        self.count(table)
        return cur.lastrowid

    # -- companies, names, roles (L5.2, L4)
    def company(self, maker_id):
        """The company of a maker; created with its name history when missing."""
        key = f'maker:{maker_id}'
        cid = self.one('SELECT id FROM photo_equipment_company WHERE source_key = ?', key)
        if cid is not None:
            return cid
        m = self.makers[maker_id]
        segs = segment_names(m)
        full = m['name']
        name = short_name(full)
        if name != full:
            self.note('Shortened company names', f'{full} → {name}')
        froms = [s[1] for s in segs if s[1] is not None]
        last = segs[-1] if segs else None
        cid = self.insert('photo_equipment_company', name=name, full_name=full,
                          founded_year=min(froms) if froms else None,
                          closed_year=last[2] if last else None, source_key=key)
        for seg_name, f, t, repaired in segs:
            self.insert('company_name', company_id=cid, name=seg_name, from_year=f, to_year=t)
            if repaired:
                self.note('Repaired split name segments', f'{maker_id} {f}: {seg_name}')
        return cid

    def companies(self):
        lens_makers = [r[0] for r in self.c_src('SELECT id FROM maker ORDER BY id')]
        for mid in lens_makers:
            cid = self.company(mid)
            if mid == FUJI_MAKER or mid in NO_LENS_ROLE:
                continue
            if self.one('SELECT id FROM camera_lens_producer WHERE company_id = ?', cid) is None:
                m = self.makers[mid]
                self.insert('camera_lens_producer', company_id=cid,
                            from_year=year(m.get('lens_from')), to_year=year(m.get('lens_to')))
        # the existing camera producers (L4), found by name
        for pid, pname, found, shut, has in self.c.execute(
                'SELECT id, name, foundation_year, shutdown_year, company_id FROM camera_producer ORDER BY id').fetchall():
            if has is not None:
                continue
            mid = PRODUCER_MAKER.get(pname)
            if mid:
                cid = self.company(mid)
                m = self.makers[mid]
                f, t = year(m.get('camera_from')), year(m.get('camera_to'))
                self.note('Camera producers', f'{pname} → company {self.one("SELECT name FROM photo_equipment_company WHERE id = ?", cid)} '
                                              f'(maker {mid}), camera years {f}–{t if t else ""}')
            else:
                yr = lambda ym: int(ym[:4]) if ym else None
                cid = self.insert('photo_equipment_company', name=pname, full_name=pname,
                                  founded_year=yr(found), closed_year=yr(shut), source_key=None)
                f = t = None
                self.note('Camera producers', f'{pname} → own company without source key')
            self.c.execute('UPDATE camera_producer SET company_id = ?, from_year = ?, to_year = ? WHERE id = ?',
                           (cid, f, t, pid))
            self.count('camera_producer (company set)')

    def c_src(self, sql, *args):
        return self.src.execute(sql, args).fetchall()

    # -- mounts (L5.3)
    def mounts(self):
        ids = {}
        for sid, sname, kind, flange, yf, yt in self.c_src(
                'SELECT id, name, kind, flange_mm, year_from, year_to FROM mount ORDER BY id'):
            if sid in FUJI_MOUNTS:
                continue
            key = f'mount:{sid}'
            mid = self.one('SELECT id FROM camera_lens_mount WHERE source_key = ?', key)
            if mid is None and sid in MOUNT_MATCH:
                mid = self.one('SELECT id FROM camera_lens_mount WHERE name = ? AND source_key IS NULL',
                               MOUNT_MATCH[sid])
                if mid is None:
                    raise Stop(f'existing mount {MOUNT_MATCH[sid]!r} not found')
                self.c.execute('UPDATE camera_lens_mount SET kind = ?, flange_mm = ?, from_year = ?, '
                               'to_year = ?, source_key = ? WHERE id = ?',
                               (MOUNT_KIND[kind], flange, yf, yt, key, mid))
                self.count('camera_lens_mount (matched)')
                self.note('Matched mounts', f'{MOUNT_MATCH[sid]} ← {sid} ({sname})')
            elif mid is None:
                name = MOUNT_NAME.get(sid, sname)
                if sid in MOUNT_NAME:
                    self.note('Translated mount names', f'{sname} → {name}')
                mid = self.insert('camera_lens_mount', name=name, kind=MOUNT_KIND[kind],
                                  flange_mm=flange, from_year=yf, to_year=yt, source_key=key)
            ids[sid] = mid
        missing = set(MOUNT_NAME) - set(ids)
        if missing:
            raise Stop(f'mount name table keys not in the source: {sorted(missing)}')
        return ids

    # -- models and lenses (L5.4)
    def lenses(self, mount_ids):
        links = {}
        for lens_id, mount_id, status in self.c_src('SELECT lens_id, mount_id, status FROM lens_mount'):
            links.setdefault(lens_id, []).append((mount_id, CERTAINTY[status]))
        producers = {}
        skipped_fuji_only = 0
        cols = ('id, maker_id, name, focal, f_min, f_max, aperture, n_min, n_max, kind, '
                'year, year_to, design, milestone, doubt')
        for (lid, maker, name, focal, fmin, fmax, ap, nmin, nmax, kind,
             yr, yto, design, milestone, doubt) in self.c_src(f'SELECT {cols} FROM lens ORDER BY id'):
            if maker == FUJI_MAKER:
                continue
            rows = links.get(lid, [])
            mapped = {}
            for mount_id, cert in rows:
                if mount_id is None or cert == 'UNCLEAR':
                    continue
                if mount_id not in mapped or CERTAINTY_RANK[cert] < CERTAINTY_RANK[mapped[mount_id]]:
                    mapped[mount_id] = cert
            if mapped and all(m in FUJI_MOUNTS for m in mapped):
                skipped_fuji_only += 1
                continue
            mapped = {m: c for m, c in mapped.items() if m not in FUJI_MOUNTS}
            if maker not in producers:
                cid = self.one('SELECT id FROM photo_equipment_company WHERE source_key = ?', f'maker:{maker}')
                producers[maker] = self.one('SELECT id FROM camera_lens_producer WHERE company_id = ?', cid)
                if producers[maker] is None:
                    raise Stop(f'lens maker {maker} has no lens-producer role')
            key = f'lens:{lid}'
            model = self.one('SELECT id FROM camera_lens_model WHERE source_key = ?', key)
            if model is None:
                model = self.insert('camera_lens_model', producer_id=producers[maker], name=name,
                                    focal=text(focal), focal_min=fmin, focal_max=fmax,
                                    aperture=text(ap), aperture_min=nmin, aperture_max=nmax,
                                    kind=kind.upper() if kind else None, year=yr, year_to=yto,
                                    elements_groups=text(design), milestone=bool(milestone),
                                    doubtful=bool(doubt), source_key=key)
            if mapped:
                wanted = [(f'{key}@{m}', mount_ids[m], c) for m, c in sorted(mapped.items())]
            else:
                unclear = 'UNCLEAR' if rows else None
                wanted = [(f'{key}@none', None, unclear)]
            for skey, mount, cert in wanted:
                if self.one('SELECT id FROM camera_lens WHERE source_key = ?', skey) is None:
                    self.insert('camera_lens', model_id=model, mount_id=mount,
                                mount_certainty=cert, source_key=skey)
                    if mount is None:
                        self.count('camera_lens (without mount)')
        self.note('Skipped', f'{skipped_fuji_only} lenses whose only mounts are Fuji mounts; '
                             f'the lenses of {FUJI_MAKER} (L5.6)')

    def run(self):
        self.companies()
        self.lenses(self.mounts())


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    db, dry = argv[1], '--dry-run' in argv[2:]
    check_sources()
    conn = sqlite3.connect(db, isolation_level=None)
    conn.execute('PRAGMA foreign_keys = ON')
    in_ledger = conn.execute("SELECT count(*) FROM sqlite_master WHERE name = 'db_migration'").fetchone()[0] \
        and conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone()
    if in_ledger and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {db}: no second run (restore a backup instead)')
    src = sqlite3.connect(f'file:{os.path.join(SOURCES, "lenses.sqlite")}?mode=ro', uri=True)
    mig = Migration(conn, src, load_makers())
    conn.execute('BEGIN')
    try:
        mig.run()
        if dry:
            conn.execute('ROLLBACK')
        else:
            conn.execute('INSERT INTO db_migration(version, name, sha256, applied_at) VALUES (?, ?, ?, ?)',
                         (VERSION, NAME, sha256_file(os.path.abspath(__file__)),
                          datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')))
            conn.execute('COMMIT')
    except BaseException:
        conn.execute('ROLLBACK')
        raise
    print(f'{"DRY RUN (nothing written)" if dry else "applied"}: {db}')
    for t, n in sorted(mig.added.items()):
        print(f'  {t}: {n}')
    if not mig.added:
        print('  nothing to add')
    if dry:
        sections = {}
        for s, line in mig.report:
            sections.setdefault(s, []).append(line)
        for s, lines in sections.items():
            print(f'\n## {s} ({len(lines)})')
            for line in lines:
                print(f'- {line}')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv))
    except Stop as e:
        print(f'{os.path.basename(__file__)}: {e}', file=sys.stderr)
        sys.exit(2)
