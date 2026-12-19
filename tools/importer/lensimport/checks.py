"""The import of one export, phase by phase (decisions UR, IA, XF; lenses.md
L18.18, L18.32).

For every phase the importer takes the records that carry at least one
field of that phase (fieldmap.FIELDS), matches them by source key against
the database and the other export files, and either stores them (writer of
the phase) or counts them as "would store" (plan: the phase's writer comes
with the phase itself), or skips them with a reason. Conflicts with
photracs' own data, hand edits since the end of track A, model-wide values
and keys that match nothing go on the review list.
"""
import re
from collections import defaultdict

from . import fieldmap
from .export import (APERTURE_MECHANISMS, APERTURE_SCALES, CONVERTER_FACTOR_MAX, FOCUS_DRIVES, filter_name,
                     parse_filter, version_dating)
from .export import LISTS, CERTAINTY, name_years, PRICES, YearError, parse_dating, parse_year, relation_target, relation_years
from .review import (Review, SKIPPED, UNMATCHED, CONFLICT, EXPORT_CONFLICT, MODEL_WIDE, HAND_EDIT, MISSING,
                     EXPORTER_SKIPPED, FIELD, INFO)
from .store import (COLUMN_DEFAULTS, FILTER_TABLE, FOCUS_DRIVE_TABLE, HOOD_TABLE, LENS_NOTE_TABLE, PRICE_NEW_TABLE,
                    VERSION_FACT_COLUMNS, VERSION_FILTER_TABLE, change_key, drop_lens_key_index, get_or_create,
                    insert_row, link_once, restore_lens_key_index, row_differs, update_row, BRAND_TABLE, BUILDER_TABLE, COMPANY_NOTE_LIMIT, COMPANY_RELATION_TABLE, OWNERSHIP_TABLE,
                    Db, DATING_COLUMNS, MODEL_TEXT_FIELDS, MOUNT_FIELDS, NAME_TABLE, NOTE_SEPARATOR, PHASE_COLUMNS,
                    RELATION_TABLE, camera_producer_of_company, create_generation, create_model, create_mount,
                    fill_mount, history_lookup, key_kind, lens_producer_of_company, set_model_columns,
                    write_image_format, write_market_price, write_model_dating, write_model_name,
                    write_model_relation, write_source, create_company, has_table, model_builder_exists,
                    short_company_name, write_brand, write_brand_ownership, write_company_relation,
                    write_model_builder, SHUTTER_OPTION_TABLE, SHUTTER_PRODUCER_TABLE, SHUTTER_SIZE_TABLE,
                    SHUTTER_TABLE, UNKNOWN_SHUTTER_SIZE, DIRECTED_RELATION_KINDS, place_company_relation,
                    CTYPE_TABLE, FEATURE_TABLE, CONSTRUCTION_TABLE, CONSTRUCTION_FEATURE_TABLE, PATENT_TABLE,
                    CONSTRUCTION_PATENT_TABLE, MODEL_CONSTRUCTION_TABLE, MODEL_COUNT_COLUMNS, BARE_PREFIX,
                    LIST_SEPARATOR, construction_name, design_text_kind, type_ancestors, append_note,
                    SETUP_TABLES, SETUP_PART, SURFACE_TABLE, ZOOM_POSITION_TABLE, connect, read_setup, write_setup,
                    LINE_TABLE, LINE_MEMBER_TABLE)

WRITERS = {'B0', 'B1', 'B2', 'B3', 'B4', 'B5', 'B6', 'B7', 'B8', 'B9', 'B10'}                    # phases whose writer is built (the others: plan only)
OLD_LENS_PSEUDO = ('@none', '@interchangeable', '@cine', '@enlarger', '@projection', '@unknown')
AREA_SUFFIX = {'CINE': '+cine', 'ENLARGER': '+enlarger', 'PROJECTION': '+projection'}
RANGE_KINDS = ('VARIOFOCAL', 'RANGE')  # focal kinds with a long end (lensHasFocalRange)
VERSION_RE = re.compile(r'^(lens:[^/@]+)/v(\d+)$')
NUMBER_FIELDS = ('weight_g', 'diameter_mm', 'length_mm', 'min_focus_m', 'max_magnification', 'aperture_blades',
                 'smallest_aperture', 'focal_min', 'focal_max', 'largest_aperture_wide', 'largest_aperture_tele',
                 'flange_mm', 'width_mm', 'height_mm', 'image_circle_mm', 'converter_factor', 'element_count',
                 'group_count')


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _same_dating(row, d):
    return all(_db_value(row[c]) == _db_value(d[c]) for c in DATING_COLUMNS)


def _db_value(v):
    return int(v) if isinstance(v, bool) else v


def _count_changes(changes, row, d):
    """What B1 changes on a photracs model (for the INFO line of the review)."""
    if any(row[c] != d[c] for c in ('from_earliest', 'from_latest', 'to_earliest', 'to_latest')):
        changes['years changed'] += 1
    if d['from_circa'] and not row['from_circa']:
        changes['circa set'] += 1
    if d['to_ongoing'] and not row['to_ongoing']:
        changes['ongoing set'] += 1
    if row['dating_certainty'] != d['dating_certainty']:
        changes[f'certainty {row["dating_certainty"]} -> {d["dating_certainty"]}'] += 1
    if row['dating_reason'] != d['dating_reason']:
        changes['reason set or changed'] += 1


class Importer:
    def __init__(self, files, conn, baseline=None, review=None, setup=None):
        self.files = files
        self.setup = setup  # B9: the path of lenses.sqlite (the setup data is in no export file)
        self.conn = conn
        self.db = Db(conn)
        self.baseline = baseline
        self.review = review or Review()
        self.makers = sorted({m for f in files.values() for m in (f.get('makers') or [])})
        self._index()

    # --- the export side --------------------------------------------------

    def records(self, file):
        return (self.files.get(file) or {}).get('records') or []

    def _index(self):
        ex = defaultdict(dict)
        for name, data in self.files.items():
            if name == PRICES:
                continue  # prices are keyed by model but are not export models
            for r in data.get('records') or []:
                k = r.get('key')
                kind = key_kind(k)
                if kind:
                    ex[kind].setdefault(k, r)
        for v in self.records('lens.yaml'):
            for lens in v.get('lenses') or []:
                ex['lens'].setdefault(lens.get('key'), lens)
        for m in self.records('mounts.yaml'):
            for g in m.get('generations') or []:
                ex['generation'].setdefault(g.get('key'), g)
        for s in self.records('shutters.yaml'):
            for z in s.get('sizes') or []:
                ex['shutter_size'].setdefault(z.get('key'), z)
        self.ex = ex
        self.versions_of = defaultdict(list)
        for v in self.records('lens.yaml'):
            self.versions_of[v.get('model')].append(v)
        self.new_models = {r['key'] for r in self.records('lens_model_dating.yaml') if r.get('new') or r.get('split_from')}

    def known(self, key):
        """In the export or in the database."""
        return key in self.ex.get(key_kind(key), {}) or self.db.has(key)

    # --- helpers ------------------------------------------------------------

    def _phase_records(self, phase, file, level='record'):
        """(part, record, parent) for the records of a file level that carry a field of the phase."""
        part = file if level == 'record' else f'{file} {level}'
        fields = set(fieldmap.fields_of_phase(file, level, phase)) - {'certainty'}
        if level == 'record':
            rows = [(r, None) for r in self.records(file)]
        else:
            rows = [(c, r) for r in self.records(file) for c in (r.get(level) or [])]
        for rec, parent in rows:
            if fields & set(rec):
                yield part, rec, parent

    def _each(self, phase, file, level, check, write=None):
        for part, rec, parent in self._phase_records(phase, file, level):
            key = rec.get('key') or (parent or {}).get('key') or '?'
            try:
                reason = check(rec, parent)
            except YearError as e:
                reason = f'dating: {e}'
            if reason:
                self.review.skip(phase, part, key, reason)
            elif write:
                write(phase, part, rec)
            else:
                self.review.stored(phase, part)

    def _value(self, phase, part, key, field, value, lst):
        if value is not None and value not in LISTS[lst]:
            self.review.note(phase, part, FIELD, key, f'{field} {value!r} is not in the list {lst}')
            return False
        return True

    def _ref(self, phase, part, key, field, ref):
        if ref is not None and not self.known(ref):
            self.review.note(phase, part, UNMATCHED, key, f'{field} {ref} matches nothing in photracs or the export')
            return False
        return True

    def _hand_edits(self, phase, part, key, kind, rid):
        """The phase's columns of the row changed since the baseline (listed); [] when none or no baseline."""
        if self.baseline is None or rid is None:
            return []
        cols = PHASE_COLUMNS.get(phase, {}).get(kind)
        if not cols:
            return []
        table = {'model': 'camera_lens_model', 'mount': 'camera_lens_mount', 'version': 'camera_lens_version',
                 'lens': 'camera_lens', 'company': 'photo_equipment_company'}[kind]
        changed = self.baseline.changed(table, rid, cols, COLUMN_DEFAULTS if phase == 'B3' else None)
        if changed:
            self.review.note(phase, part, HAND_EDIT, key,
                             f'{table} {rid}: {", ".join(changed)} changed since the end of track A: not overwritten')
        return changed

    def _numbers(self, phase, part, key, rec):
        for f in NUMBER_FIELDS:
            if f in rec and not _num(rec[f]):
                self.review.note(phase, part, FIELD, key, f'{f} {rec[f]!r} is not a number (G7)')

    # --- the passes ----------------------------------------------------------

    def run(self, phases, write=()):
        bad = [p for p in write if p not in WRITERS]
        if bad:
            raise ValueError(f'no writer for {", ".join(bad)} yet (built so far: {", ".join(sorted(WRITERS))})')
        self.field_pass()
        for p in phases:
            getattr(self, f'phase_{p}')(p in write)
        return self.review

    def field_pass(self):
        """Fields the map does not know, the exporter's `skipped` lists and
        `conflicts` entries (G6), on the review list of their phase."""
        for name, data in self.files.items():
            main = fieldmap.main_phase(name)
            for top in data:
                if top in ('export', 'format_version', 'generated', 'makers', 'records', 'skipped'):
                    continue
                if (name, top) not in fieldmap.TOP_LISTS:
                    self.review.note('map', name, FIELD, top, 'top-level list with no phase')
            for s in data.get('skipped') or []:
                self.review.note(main, name, EXPORTER_SKIPPED, s.get('source', '?'), s.get('reason', ''))
            levels = [('record', r, None) for r in data['records']]
            for (f, lvl) in fieldmap.NESTED:
                if f == name:
                    levels += [(lvl, c, r) for r in data['records'] for c in (r.get(lvl) or [])]
            unknown = defaultdict(int)
            for lvl, rec, parent in levels:
                for field in rec:
                    if fieldmap.phase_of(name, lvl, field) is None:
                        unknown[(lvl, field)] += 1
                for c in rec.get('conflicts') or []:
                    ph = (fieldmap.phase_of(name, lvl, c.get('field'))
                          or fieldmap.CONFLICT_FIELDS.get((name, c.get('field'))) or main)
                    if ph in (fieldmap.KEY, fieldmap.REVIEW, fieldmap.SNAPSHOT):
                        ph = main
                    self.review.note(ph, name, EXPORT_CONFLICT, rec.get('key') or (parent or {}).get('key'),
                                     f'{c.get("field")}: other value {c.get("value")!r} '
                                     f'({", ".join(c.get("sources") or []) or "no source"})'
                                     + (f'; {c["note"]}' if c.get('note') else ''))
            for (lvl, field), n in sorted(unknown.items()):
                self.review.note('map', name, FIELD, f'{lvl}.{field}', f'field with no phase in {n} records')

    # B0: sources ---------------------------------------------------------------

    def phase_B0(self, write):
        def check(r, _):
            if key_kind(r.get('key')) != 'source':
                return f'key {r.get("key")!r} is not source:/url:'
            if r.get('kind') is not None and r['kind'] not in LISTS['source_kind']:
                return f'kind {r["kind"]!r} is not a source kind (SK)'
            if r['key'].startswith('url:') and r.get('link') not in (None, r['key'][4:]):
                self.review.note('B0', 'sources.yaml', CONFLICT, r['key'], f'link {r.get("link")} differs from the key')
            for f in ('title', 'author', 'link', 'key'):
                if r.get(f) is not None and len(str(r[f])) > 1000:
                    return f'{f} longer than 1000 characters'
            return None

        def store(phase, part, r):
            state, info = write_source(self.conn, r)
            if state == 'conflict':
                self.review.skip(phase, part, r['key'], f'already in photracs with other {", ".join(info)}: '
                                                        f'not overwritten')
            elif state == 'same':
                self.review.skip(phase, part, r['key'], 'already in photracs, the same')
            else:
                self.review.stored(phase, part)

        self._each('B0', 'sources.yaml', 'record', check, store if write else None)

    # B1: model dating, new and split models --------------------------------------

    def phase_B1(self, write):
        """Model dating (MDT, YI, LN, IA) and the new models (`new: true`) and
        split models (`split_from`) of lens_model_dating.yaml. A photracs
        model gets the export's eight dating fields (the values of track A
        are replaced, IA) unless a hand edit since the end of track A is
        found (then listed, not overwritten); a new model is created with
        name, kind and producer (the company's lens-producer role, created
        when the company has none) and its version `<model key>/v1` with
        empty dating (VY; its lenses come in B3)."""
        f = 'lens_model_dating.yaml'
        seen = set()
        changes = defaultdict(int)

        def check(r, _):
            key = r.get('key')
            if key_kind(key) != 'model':
                return f'key {key!r} is not a model key'
            seen.add(key)
            d = parse_dating(r)
            rid = self.db.id(key)
            if rid is not None:
                if r.get('new') and not _same_dating(self.db.row('camera_lens_model', rid), d):
                    self.review.note('B1', f, CONFLICT, key, 'marked new: true, but photracs has the model')
                if self._hand_edits('B1', f, key, 'model', rid):
                    return 'hand edit since the end of track A: not overwritten (IA)'
                self._dating_conflict(f, key, rid, d)
                return None
            if r.get('split_from'):
                if not self.db.has(r['split_from']):
                    return f'split_from {r["split_from"]} is not a photracs model'
            elif not r.get('new'):
                return 'model not in photracs and not marked new: true / split_from'
            for need in ('name', 'producer', 'kind'):
                if not r.get(need):
                    return f'new model without {need}'
            if len(r['name']) > 255:
                return f'name longer than 255 characters ({len(r["name"])})'
            if key_kind(r['producer']) != 'company' or not self.db.has(r['producer']):
                return f'producer {r["producer"]} is not a photracs company (B6 brings new companies)'
            if r['kind'] not in LISTS['model_kind']:
                return f'kind {r["kind"]!r} not in the lens type list'
            return None

        def store(phase, part, r):
            key = r['key']
            d = parse_dating(r)
            rid = self.db.id(key)
            if rid is not None:
                row = self.db.row('camera_lens_model', rid)
                if _same_dating(row, d):
                    self.review.skip(phase, part, key, 'already in photracs, the same')
                    return
                _count_changes(changes, row, d)
                write_model_dating(self.conn, rid, d)
                self.review.stored(phase, part)
                return
            company = self.db.id(r['producer'])
            producer, created = lens_producer_of_company(self.conn, company)
            if created:
                self.review.note(phase, part, INFO, r['producer'],
                                 f'lens-producer role {producer} created for company {company} (new models need it)')
            mid, vid = create_model(self.conn, key, r['name'], r['kind'], producer, d)
            self.db.ids['model'][key] = mid
            self.db.ids['version'][f'{key}/v1'] = vid
            changes['new models'] += 1
            self.review.stored(phase, part)

        self._each('B1', f, 'record', check, store if write else None)
        db_models = self.db.models_of_makers(self.makers)
        for key in sorted(set(db_models) - seen):
            self.review.note('B1', f, MISSING, key, f'photracs model {db_models[key]["id"]} '
                                                    f'"{db_models[key]["name"]}" has no dating record')
        if changes:
            self.review.note('B1', f, INFO, 'changes', ', '.join(f'{k} {v}' for k, v in sorted(changes.items())))

    def _dating_conflict(self, part, key, rid, d):
        """photracs' own from range (A2b, from year_min / year_max) against the
        export's: replaced by B1 (IA), listed only when they do not overlap."""
        row = self.db.row('camera_lens_model', rid)
        pe, pl = row['from_earliest'], row['from_latest']
        ee, el = d['from_earliest'], d['from_latest']
        if pe is not None and pl is None and el is not None:
            self.review.note('B1', part, INFO, key, f'photracs knows only a lower bound {pe} (from earliest), the '
                                                    f'export gives from {ee}–{el}; reason: "{d["dating_reason"]}"')
        if None in (pe, pl, ee, el):
            return
        if el < pe or ee > pl:
            self.review.note('B1', part, CONFLICT, key, f'from {ee}–{el} in the export, {pe}–{pl} in photracs '
                                                        f'({row["dating_certainty"]}): ranges do not overlap')

    # B2: mounts, generations, formats -----------------------------------------------

    def phase_B2(self, write):
        """Image formats (OD), mounts with kind, flange, thread size, years,
        note, producer and default format (PM, SM, IK, MCK, XM, OD, SF) and
        their generations (VA, KN). A new record is created; on a photracs
        mount only empty columns are filled: a different value is listed as a
        conflict and never overwritten (photracs' own decisions, e.g. the
        ATTACHMENT kind of MK / FG, stay), as is a hand edit since the end of
        track A (IA). `to: ongoing` leaves the year empty (a mount has no
        ongoing flag). The record certainty, `sources` and `claims` are not
        stored (no field; sources and claims are B12)."""
        f = 'mounts.yaml'
        info = defaultdict(int)
        fmt_ids = {}

        def year(v, what):
            if v is None:
                return None
            if v == 'ongoing' and what == 'to':
                return None
            if isinstance(v, int) and not isinstance(v, bool):
                parse_year(v, what)
                return v
            raise YearError(f'{what} {v!r} is not a year')

        # image formats
        def fmt(r, _):
            if key_kind(r.get('key')) != 'format':
                return f'key {r.get("key")!r} is not format:'
            if not r.get('name'):
                return 'format without name'
            self._numbers('B2', 'image_formats.yaml', r['key'], r)
            if r.get('note') is not None and len(r['note']) > 1000:
                return 'note longer than 1000 characters'
            return None

        def store_fmt(phase, part, r):
            state, x = write_image_format(self.conn, r)
            if state == 'conflict':
                self.review.skip(phase, part, r['key'], f'already in photracs with other {", ".join(x)}: '
                                                        f'not overwritten')
                return
            fmt_ids[r['key']] = x
            if state == 'same':
                self.review.skip(phase, part, r['key'], 'already in photracs, the same')
            else:
                self.review.stored(phase, part)

        self._each('B2', 'image_formats.yaml', 'record', fmt, store_fmt if write else None)

        def format_id(key):
            if key is None:
                return None
            if key in fmt_ids:
                return fmt_ids[key]
            row = self.conn.execute('SELECT id FROM image_format WHERE source_key = ?', (key,)).fetchone()
            return row[0] if row else None

        # mounts
        def values(r):
            v = {}
            for field, col in MOUNT_FIELDS:
                if field in ('from', 'to'):
                    v[col] = year(r.get(field), field)
                else:
                    v[col] = r.get(field)
            return v

        def mount(r, _):
            key = r.get('key')
            if key_kind(key) != 'mount':
                return f'key {key!r} is not a mount key'
            if r.get('kind') not in LISTS['mount_kind']:
                return f'kind {r.get("kind")!r} not in the mount kind list'
            if not r.get('name'):
                return 'mount without name'
            self._numbers('B2', f, key, r)
            if not self._ref('B2', f, key, 'producer', r.get('producer')):
                return f'producer {r["producer"]} matches nothing'
            if r.get('producer') and (key_kind(r['producer']) != 'company' or not self.db.has(r['producer'])):
                return f'producer {r["producer"]} is not a photracs company (B6 brings new companies)'
            if not self._ref('B2', f, key, 'default_format', r.get('default_format')):
                return f'default format {r["default_format"]} matches nothing'
            if r.get('note') is not None and len(r['note']) > 1000:
                return 'note longer than 1000 characters'
            v = values(r)
            if v['from_year'] is not None and v['to_year'] is not None and v['from_year'] > v['to_year']:
                return f'from {v["from_year"]} after to {v["to_year"]}'
            mid = key[len('mount:'):]
            gens = [g.get('key') for g in r.get('generations') or []]
            if f'{mid}#unknown' not in gens:
                self.review.note('B2', f, FIELD, key, f'no generation {mid}#unknown')
            rid = self.db.id(key)
            if rid is not None:
                if self._hand_edits('B2', f, key, 'mount', rid):
                    return 'hand edit since the end of track A: not overwritten (IA)'
                row = self.db.row('camera_lens_mount', rid)
                for col, val in v.items():
                    if val is not None and col in row.keys() and row[col] is not None and row[col] != val:
                        self.review.note('B2', f, CONFLICT, key,
                                         f'{col}: {val!r} in the export, {row[col]!r} in photracs: not overwritten')
                if r.get('producer') and row['producer_id'] is not None:
                    have = self.conn.execute("""SELECT c.source_key FROM camera_producer p
                        JOIN photo_equipment_company c ON c.id = p.company_id WHERE p.id = ?""",
                                             (row['producer_id'],)).fetchone()
                    if have is None or have[0] != r['producer']:
                        self.review.note('B2', f, CONFLICT, key, f'producer: {r["producer"]} in the export, '
                                                                 f'{have[0] if have else None} in photracs: not overwritten')
            return None

        def producer_id(phase, part, company_key):
            company = self.db.id(company_key)
            pid, created = camera_producer_of_company(self.conn, company)
            if created:
                self.review.note(phase, part, INFO, company_key,
                                 f'camera-producer role {pid} created for company {company} (a mount producer is '
                                 f'a camera-producer role, SF)')
            return pid

        def store_mount(phase, part, r):
            key = r['key']
            v = values(r)
            if r.get('to') == 'ongoing':
                info['to: ongoing left empty'] += 1
            rid = self.db.id(key)
            if rid is None:
                v['producer_id'] = producer_id(phase, part, r['producer']) if r.get('producer') else None
                v['default_format_id'] = format_id(r.get('default_format'))
                rid = create_mount(self.conn, key, v)
                self.db.ids['mount'][key] = rid
                info['new mounts'] += 1
                self.review.stored(phase, part)
                return
            row = self.db.row('camera_lens_mount', rid)
            fill = {c: val for c, val in v.items() if val is not None and row[c] is None}
            if r.get('producer') and row['producer_id'] is None:
                fill['producer_id'] = producer_id(phase, part, r['producer'])
            if r.get('default_format') and row['default_format_id'] is None:
                fill['default_format_id'] = format_id(r['default_format'])
            if not fill:
                self.review.skip(phase, part, key, 'already in photracs, the same')
                return
            for c in fill:
                info[f'filled {c}'] += 1
            if 'kind' in fill:
                self.review.note(phase, part, INFO, key, f'kind {fill["kind"]} (photracs had none, SM)')
            fill_mount(self.conn, rid, fill)
            self.review.stored(phase, part)

        self._each('B2', f, 'record', mount, store_mount if write else None)

        # generations
        def generation(g, m):
            key, mkey = g.get('key'), m.get('key', '')
            if not isinstance(key, str) or not key.startswith(mkey[len('mount:'):] + '#'):
                return f'generation key {key!r} does not start with {mkey[len("mount:"):]}#'
            if not g.get('name'):
                return 'generation without name'
            fy, ty = year(g.get('from'), 'from'), year(g.get('to'), 'to')
            if fy is not None and ty is not None and fy > ty:
                return f'from {fy} after to {ty}'
            if g.get('note') is not None and len(g['note']) > 1000:
                return 'note longer than 1000 characters'
            rid = self.db.id(key)
            if rid is not None:
                row = self.db.row('camera_lens_mount_generation', rid)
                for col, val in (('name', g['name']), ('from_year', fy), ('to_year', ty)):
                    if val is not None and row[col] is not None and row[col] != val:
                        self.review.note('B2', f'{f} generations', CONFLICT, key,
                                         f'{col}: {val!r} in the export, {row[col]!r} in photracs: not overwritten')
            return None

        def store_generation(phase, part, g, m):
            key = g['key']
            fy, ty = year(g.get('from'), 'from'), year(g.get('to'), 'to')
            rid = self.db.id(key)
            if rid is None:
                mid = self.db.id(m['key'])
                if mid is None:
                    self.review.skip(phase, part, key, f'mount {m["key"]} not in photracs')
                    return
                gid = create_generation(self.conn, mid, key, g['name'], fy, ty, g.get('note'))
                self.db.ids['generation'][key] = gid
                info['new generations'] += 1
                self.review.stored(phase, part)
                return
            row = self.db.row('camera_lens_mount_generation', rid)
            fill = {c: val for c, val in (('from_year', fy), ('to_year', ty), ('note', g.get('note')))
                    if val is not None and row[c] is None}
            if not fill:
                self.review.skip(phase, part, key, 'already in photracs, the same')
                return
            self.conn.execute(f'UPDATE camera_lens_mount_generation SET {", ".join(c + " = ?" for c in fill)} '
                              f'WHERE id = ?', tuple(fill.values()) + (rid,))
            self.review.stored(phase, part)

        for part, rec, parent in self._phase_records('B2', f, 'generations'):
            key = rec.get('key') or '?'
            try:
                reason = generation(rec, parent)
            except YearError as e:
                reason = f'dating: {e}'
            if reason:
                self.review.skip('B2', part, key, reason)
            elif write:
                store_generation('B2', part, rec, parent)
            else:
                self.review.stored('B2', part)

        self._each('B2', 'adapters.yaml', 'record', lambda r, _: 'no adapter writer: adapters.yaml was not '
                                                                 'delivered when B2 was built')

        def model_format(r, _):
            if not (self.db.has(r['key']) or r['key'] in self.new_models):
                return 'model matches nothing'
            self._ref('B2', 'lens_model.yaml', r['key'], 'format', r.get('format'))
            self._numbers('B2', 'lens_model.yaml', r['key'], r)
            return 'no writer for the model format and image circle: the full export carries none'

        self._each('B2', 'lens_model.yaml', 'record', model_format)

        used = {lens.get('mount') for v in self.records('lens.yaml') for lens in v.get('lenses') or []}
        for key in sorted(k for k in used if k and not self.ex['mount'].get(k) and k.startswith('mount:')):
            if self.db.has(key):
                self.review.note('B2', f, MISSING, key, 'mount used by export lenses, in photracs, not in mounts.yaml')
        if self.records(f):
            for key, rid in sorted((self.db.ids.get('mount') or {}).items()):
                if key not in self.ex['mount']:
                    row = self.db.row('camera_lens_mount', rid)
                    n = self.conn.execute('SELECT COUNT(*) FROM camera_lens WHERE mount_id = ?', (rid,)).fetchone()[0]
                    self.review.note('B2', f, MISSING, key, f'photracs mount {rid} "{row["name"]}" ({n} lenses) '
                                                            f'is not in mounts.yaml: kept as it is')
        if info:
            self.review.note('B2', f, INFO, 'changes', ', '.join(f'{k} {v}' for k, v in sorted(info.items())))

    # B3: versions, lenses, lens facts, model-wide values ---------------------------------

    def phase_B3(self, write):
        """Versions, lenses and the lens facts of lens.yaml (VK, VF, LF, FK, MD,
        VT, AN, LN, VN, DS2, VNO, RL; lenses.md L18.5, L18.14, L18.33) and the
        converter factor and model-wide values of lens_model.yaml (LF, UF).

        A version `<model>/v1` photracs has gets the export's columns, the
        others are created. A lens whose `replaces` names a photracs lens is
        that row, updated in place with its new key (RP: id, shutter options
        and history kept); the other lenses are new rows. The facts: filter
        systems (a list per version, RL), lens hood, order codes (names of kind
        CODE on the version, VT), prices when new, smallest aperture and
        aperture scale (AN), aperture mechanism and focus drive (RL),
        stabilised, kit, the lens notes. Merges of models that are really
        versions (MV) and split models are refused: the full export has none
        (all 12 same-name groups stay models with SUCCESSOR). The model dating
        belongs to B1 (IA): a model whose dating is not the span of its
        versions (YL) is listed, not changed. Rows changed since the end of
        track A are listed and not overwritten (IA)."""
        f = 'lens.yaml'
        lp = f'{f} lenses'
        replaced, lens_keys, bad_versions = {}, {}, set()
        changes = defaultdict(int)
        index_sql = drop_lens_key_index(self.conn) if write else None

        def version_values(v):
            d, _ = version_dating(v)
            extra, filters = [], []
            for t in v.get('filters') or []:
                p = parse_filter(t)
                if p is None:
                    continue
                filters.append(p)
                if p[2]:
                    extra.append(f'{p[2]} ({t} read as screw-in)')
            scale = v.get('aperture_scale')
            if scale is not None and scale not in APERTURE_SCALES:
                extra.append(f'aperture scale: {scale}')
                scale = 'RELATIVE_EXPOSURE'
            note = ' · '.join(x for x in [v.get('note')] + extra if x) or None
            vals = {'name': v.get('name'), 'note': note}
            vals.update(d)
            for c in VERSION_FACT_COLUMNS:
                vals[c] = v.get(c)
            vals['aperture_scale'] = scale
            return vals, filters

        def prices(v):
            out = []
            for p in v.get('prices_new') or []:
                if _num(p.get('amount')) and isinstance(p.get('currency'), str):
                    out.append(p)
            return out

        def version(v, _):
            key = v.get('key')
            m = VERSION_RE.match(key or '')
            if not m:
                return f'key {key!r} is not <model key>/v<n>'
            if v.get('model') != m.group(1):
                return f'model {v.get("model")} is not the model of the key'
            if not (self.db.has(m.group(1)) or m.group(1) in self.new_models):
                return f'model {m.group(1)} is neither in photracs nor new in lens_model_dating.yaml'
            if v.get('replaces') or v.get('split_from'):
                return 'a merged or split model (MV, VK): not built, the full export has none'
            self._numbers('B3', f, key, v)
            for c in ('aperture_blades',):
                if c in v and not isinstance(v[c], int):
                    return f'{c} {v[c]!r} is not a whole number'
            if 'rounded_blades' in v and not isinstance(v['rounded_blades'], bool):
                return f'rounded_blades {v["rounded_blades"]!r} is not true/false'
            if v.get('aperture_scale') not in (None,) + APERTURE_SCALES:
                self.review.note('B3', f, INFO, key, f'aperture_scale {v["aperture_scale"]!r}: stored as '
                                                     f'RELATIVE_EXPOSURE, the text in the version note')
            for t in v.get('filters') or []:
                if parse_filter(t) is None:
                    self.review.note('B3', f, FIELD, key, f'filter {t!r} cannot be read (RL): not stored')
            for p in v.get('prices_new') or []:
                if not (_num(p.get('amount')) and isinstance(p.get('currency'), str)):
                    self.review.note('B3', f, FIELD, key, f'price when new {p!r} without amount or currency')
            hood = v.get('hood')
            if hood is not None and (not isinstance(hood, str) or len(hood) > 255):
                return f'hood {hood!r} is not a code'
            for c in v.get('order_codes') or []:
                if not isinstance(c, str) or len(c) > 255:
                    return f'order code {c!r} is not a text'
            vals, _ = version_values(v)
            if vals['name'] is not None and len(vals['name']) > 255:
                return 'name longer than 255 characters'
            if vals['note'] is not None and len(vals['note']) > 1000:
                return f'note longer than 1000 characters ({len(vals["note"])})'
            rid = self.db.id(key)
            if rid is not None and self._hand_edits('B3', f, key, 'version', rid):
                return 'hand edit since the end of track A: not overwritten (IA)'
            return None

        def store_version(phase, part, v):
            key = v['key']
            vals, filters = version_values(v)
            hood = v.get('hood')
            vals['hood_id'] = get_or_create(self.conn, HOOD_TABLE, {'code': hood})[0] if hood else None
            rid = self.db.id(key)
            model_id = self.db.id(v['model'])
            touched = False
            if rid is None:
                rid = insert_row(self.conn, 'camera_lens_version', dict(model_id=model_id, source_key=key, **vals))
                self.db.ids['version'][key] = rid
                changes['versions created'] += 1
                touched = True
            elif row_differs(self.conn, 'camera_lens_version', rid, vals):
                update_row(self.conn, 'camera_lens_version', rid, vals)
                changes['versions updated'] += 1
                touched = True
            for kind, size, _ in filters:
                fs, created = get_or_create(self.conn, FILTER_TABLE, {'kind': kind, 'size': size},
                                            {'name': filter_name(kind, size)})
                changes['filter systems created'] += created
                if link_once(self.conn, VERSION_FILTER_TABLE, {'version_id': rid, 'filter_system_id': fs}) == 'stored':
                    changes['version filters'] += 1
                    touched = True
            for code in v.get('order_codes') or []:
                if link_once(self.conn, NAME_TABLE, {'model_id': model_id, 'version_id': rid, 'name': code,
                                                     'kind': 'CODE'}) == 'stored':
                    changes['order codes'] += 1
                    touched = True
            for p in prices(v):
                if link_once(self.conn, PRICE_NEW_TABLE, {'version_id': rid, 'amount': p['amount'],
                                                          'currency': p['currency'], 'year': p.get('year'),
                                                          'market': p.get('country'), 'note': p.get('note')}) \
                        == 'stored':
                    changes['prices when new'] += 1
                    touched = True
            if touched:
                self.review.stored(phase, part)
            else:
                self.review.skip(phase, part, key, 'already in photracs, the same')

        def lens(le, v):
            key, vkey = le.get('key'), v.get('key')
            if vkey in bad_versions:
                return f'its version {vkey} is not imported'
            if not isinstance(key, str) or not key.startswith(f'{vkey}@'):
                return f'key does not start with its version {vkey}@'
            mount = le.get('mount')
            if key_kind(mount) != 'mount' or not self.known(mount):
                return f'mount {mount!r} matches nothing'
            mid = mount[len('mount:'):]
            gen = le.get('generation')
            if not isinstance(gen, str) or not gen.startswith(f'{mid}#'):
                return f'generation {gen!r} is not of {mount}'
            if not self.known(gen):
                return f'generation {gen} is in neither mounts.yaml nor photracs'
            area = le.get('application_area', 'CAMERA')
            if area not in LISTS['application_area']:
                return f'application_area {area!r} not in the list'
            if (mount == 'mount:fixed' and le.get('replaces') is None and not self.db.has(key)
                    and any(o.get('mount') == 'mount:rollei-slx' for o in v.get('lenses') or [])):
                # the source's parser artefact deleted in A1a (V0024, lenses.md L18.19): not made again
                return 'a Rollei SLX/6000 lens on Fixed, the duplicate V0024 deleted (A1a)'
            expect = f'{vkey}@{gen}' + AREA_SUFFIX.get(area, '')
            if not (key == expect or key.startswith(f'{vkey}@{gen}~')):
                self.review.note('B3', lp, FIELD, key, f'key does not follow the rule (expected {expect}[~focal])')
            if le.get('focal_kind') not in LISTS['focal_kind']:
                return f'focal_kind {le.get("focal_kind")!r} not in the list'
            if le.get('mount_certainty', 'UNKNOWN') not in CERTAINTY:
                return f'mount_certainty {le.get("mount_certainty")!r} not in the certainty list'
            self._numbers('B3', lp, key, le)
            if _num(le.get('focal_min')) and _num(le.get('focal_max')) and le['focal_min'] > le['focal_max']:
                return f'focal_min {le["focal_min"]} > focal_max {le["focal_max"]}'
            parse_dating(le)
            if le['focal_kind'] not in RANGE_KINDS:
                for lo, hi in (('focal_min', 'focal_max'), ('largest_aperture_wide', 'largest_aperture_tele')):
                    if le.get(hi) is not None and le.get(hi) != le.get(lo):
                        self.review.note('B3', lp, FIELD, key, f'{le["focal_kind"]} lens with {lo} {le.get(lo)} and '
                                                               f'{hi} {le[hi]}: only {lo} is stored')
            am = le.get('aperture_mechanism')
            if am is not None and am not in APERTURE_MECHANISMS:
                self.review.note('B3', lp, FIELD, key, f'aperture_mechanism {am!r} not in the list of RL: UNKNOWN')
            fd = le.get('focus_drive')
            if fd is not None and fd not in FOCUS_DRIVES:
                self.review.note('B3', lp, FIELD, key, f'focus_drive {fd!r} not in the list of RL: not stored')
            for c in ('stabilised', 'often_sold_as_kit'):
                if c in le and not isinstance(le[c], bool):
                    return f'{c} {le[c]!r} is not true/false'
            for n in le.get('notes') or []:
                if n.get('kind') not in LISTS['lens_note_kind']:
                    return f'note kind {n.get("kind")!r} not in the list'
                if not isinstance(n.get('text'), str) or len(n['text']) > 900:
                    return 'note without a text (or longer than 900 characters)'
                name_years(n)
            if le.get('name_addition') is not None and len(str(le['name_addition'])) > 255:
                return 'name_addition longer than 255 characters'
            tup = (vkey, mount, gen, float(le['focal_min']) if le.get('focal_min') is not None else -1.0, area)
            if tup in lens_keys:
                return f'same version, mount, generation, focal and area as {lens_keys[tup]} (uk_camera_lens_key)'
            lens_keys[tup] = key
            old = le.get('replaces')
            if old is not None:
                if old in replaced:
                    return f'replaces {old}, already replaced by {replaced[old]}'
                rid = self.db.id(old)
                if rid is None:
                    if not self.db.has(key):
                        self.review.note('B3', lp, UNMATCHED, key, f'replaces {old}: no such photracs lens (new row)')
                else:
                    row = self.db.lenses_of_models([old.split('@')[0]]).get(old)
                    if row is not None:
                        if row['model'] != vkey.split('/v')[0]:
                            return f'replaces {old} of the model {row["model"]}: a merge (MV), not built'
                        if row['mount'] not in (mount, 'mount:unknown') and not old.endswith(OLD_LENS_PSEUDO):
                            self.review.note('B3', lp, CONFLICT, key,
                                             f'replaces {old} on {row["mount"]}, the export puts it on {mount}')
                    if self._hand_edits('B3', lp, key, 'lens', rid):
                        return 'hand edit since the end of track A: not overwritten (IA)'
                replaced[old] = key
            rid = self.db.id(key)
            if rid is not None and self._hand_edits('B3', lp, key, 'lens', rid):
                return 'hand edit since the end of track A: not overwritten (IA)'
            return None

        def lens_values(le, vkey):
            d = parse_dating(le)
            vals = {'version_id': self.db.id(vkey), 'mount_id': self.db.id(le['mount']),
                    'generation_id': self.db.id(le['generation']),
                    'application_area': le.get('application_area', 'CAMERA'),
                    'mount_certainty': le.get('mount_certainty', 'UNKNOWN'), 'focal_kind': le['focal_kind']}
            for c in ('focal_min', 'focal_max', 'largest_aperture_wide', 'largest_aperture_tele'):
                vals[c] = le.get(c)
            if vals['focal_kind'] not in RANGE_KINDS:
                # one focal, one aperture: the long end stays empty, as on the lenses of A3b-1 (the form hides it)
                vals['focal_max'] = vals['largest_aperture_tele'] = None
            if le.get('name_addition') is not None:
                vals['name_addition'] = le['name_addition']
            vals.update(d)
            vals['aperture_mechanism'] = APERTURE_MECHANISMS.get(le.get('aperture_mechanism'), 'UNKNOWN')
            fd = FOCUS_DRIVES.get(le.get('focus_drive'))
            if fd is not None:
                vals['focus_drive_id'], created = get_or_create(self.conn, FOCUS_DRIVE_TABLE, {'name': fd})
                changes['focus drives created'] += created
            else:
                vals['focus_drive_id'] = None
            vals['stabilised'] = le.get('stabilised')
            vals['often_sold_as_kit'] = bool(le.get('often_sold_as_kit', False))
            return vals

        def store_lens(phase, part, le):
            key = le['key']
            vkey = key.split('@')[0]
            vals = lens_values(le, vkey)
            rid = self.db.id(key)
            old = le.get('replaces')
            touched = False
            if rid is None and old is not None and self.db.id(old) is not None:
                rid = self.db.id(old)
                before = self.db.row('camera_lens', rid)
                if before['focal_min'] is not None and vals['focal_min'] is None:
                    self.review.note(phase, part, INFO, key, f'photracs focal {before["focal_min"]:g}'
                                     + (f'–{before["focal_max"]:g}' if before['focal_max'] else '')
                                     + f' ({before["focal_kind"]}) of {old} not kept: the export gives focal kind '
                                       f'{vals["focal_kind"]} without a focal')
                    changes['focal dropped (export UNKNOWN)'] += 1
                if before['mount_id'] == self.db.id('mount:unknown'):
                    changes['Unknown-mount lenses ' + ('moved to a real mount'
                                                       if le['mount'] != 'mount:unknown' else
                                                       'kept on the Unknown mount')] += 1
                change_key(self.conn, 'lens', rid, key, 'B3')
                self.db.ids['lens'][key] = rid
                changes['lenses updated in place (replaces)'] += 1
                update_row(self.conn, 'camera_lens', rid, vals)
                touched = True
            elif rid is None:
                rid = insert_row(self.conn, 'camera_lens', dict(source_key=key, **vals))
                self.db.ids['lens'][key] = rid
                changes['lenses created'] += 1
                if le['mount'] in ('mount:fujica-x', 'mount:fujifilm-x', 'mount:fujifilm-gfx', 'mount:fuji-gx680',
                                   'mount:fujica-g690'):
                    changes['lenses created on the new Fuji mounts'] += 1
                touched = True
            elif row_differs(self.conn, 'camera_lens', rid, vals):
                update_row(self.conn, 'camera_lens', rid, vals)
                touched = True
            for n in le.get('notes') or []:
                fy, ty, extra = name_years(n)
                text = n['text'] + (f' ({extra})' if extra else '')
                if link_once(self.conn, LENS_NOTE_TABLE, {'lens_id': rid, 'kind': n['kind'], 'from_year': fy,
                                                          'to_year': ty, 'text': text}) == 'stored':
                    changes['lens notes'] += 1
                    touched = True
            if touched:
                self.review.stored(phase, part)
            else:
                self.review.skip(phase, part, key, 'already in photracs, the same')

        def version_checked(v, p):
            reason = version(v, p)
            if reason:
                bad_versions.add(v.get('key'))
            return reason

        self._each('B3', f, 'record', version_checked, store_version if write else None)
        self._each('B3', f, 'lenses', lens, store_lens if write else None)
        n_match = sum(1 for o in replaced if self.db.id(o) is not None or self.db.has(replaced[o]))
        self.review.note('B3', f, INFO, 'replaces', f'{len(replaced)} lenses carry replaces: {n_match} match a '
                                                    f'photracs lens (updated in place, RP), {len(replaced) - n_match} '
                                                    f'match none')
        # weakness (1) of the pilot: several versions with the same mount set
        for model, vs in self.versions_of.items():
            if len(vs) < 2:
                continue
            sets = [frozenset(le.get('mount') for le in v.get('lenses') or []) for v in vs]
            multi = {m for s_ in sets for m in s_}
            if len(multi) > 1 and len(set(sets)) == 1:
                self.review.note('B3', f, INFO, model, f'{len(vs)} versions all on the same {len(multi)} mounts '
                                                       f'({", ".join(sorted(multi))}): mounts not restricted per '
                                                       f'version?')
        # versions: every model that photracs has keeps /v1
        for model, vs in self.versions_of.items():
            if self.db.has(model) and f'{model}/v1' not in {v.get('key') for v in vs}:
                self.review.note('B3', f, MISSING, model, 'photracs version /v1 has no record in lens.yaml')
        # old lenses that nobody continues: they keep their key and version (the exporter's skipped list)
        exp_models = set(self.versions_of)
        skipped = {s.get('source') for s in (self.files.get(f) or {}).get('skipped') or []}
        for old, row in sorted(self.db.lenses_of_models(exp_models).items()):
            if old in replaced or old in skipped or self.db.has(old) is False:
                continue
            if '/v' in old:
                continue  # a key B3 itself wrote (second run)
            self.review.note('B3', f, MISSING, old, f'photracs lens {row["id"]} is replaced by no export lens')
        for old in sorted(skipped):
            row = self.db.lenses_of_models([old.split('@')[0]]).get(old)
            if row is None:
                continue
            full = self.db.row('camera_lens', row['id'])
            gen = self.conn.execute('SELECT source_key FROM camera_lens_mount_generation WHERE id = ?',
                                    (full['generation_id'],)).fetchone()[0]
            tup = (row['version'], row['mount'], gen,
                   float(full['focal_min']) if full['focal_min'] is not None else -1.0, full['application_area'])
            if tup in lens_keys:
                self.review.note('B3', f, CONFLICT, old, f'kept old lens collides with {lens_keys[tup]} '
                                                         f'(uk_camera_lens_key)')
            else:
                self.review.note('B3', f, INFO, old, f'photracs lens {row["id"]} kept with its old key and version '
                                                     f'(the exporter continues it nowhere)')
        if write:
            restore_lens_key_index(self.conn, index_sql)
        # YL: the model dating (B1's, IA) against the span of its versions
        n_span = 0
        for model, vs in self.versions_of.items():
            rid = self.db.id(model)
            if rid is None or any(v.get('key') in bad_versions for v in vs):
                continue
            try:
                ds = [version_dating(v)[0] for v in vs]
            except YearError:
                continue
            row = self.db.row('camera_lens_model', rid)
            span = {}
            fe = [x['from_earliest'] for x in ds]
            if all(x is not None for x in fe):
                span['from'] = (min(fe), min(x['from_latest'] for x in ds))
            if any(x['to_ongoing'] for x in ds):
                span['to'] = 'ongoing'
            elif all(x['to_latest'] is not None for x in ds):
                span['to'] = (max(x['to_earliest'] for x in ds), max(x['to_latest'] for x in ds))
            have_to = 'ongoing' if row['to_ongoing'] else (row['to_earliest'], row['to_latest'])
            diffs = []
            if 'from' in span and span['from'] != (row['from_earliest'], row['from_latest']):
                diffs.append(f'from {span["from"][0]}–{span["from"][1]} by its versions, '
                             f'{row["from_earliest"]}–{row["from_latest"]} on the model')
            if 'to' in span and span['to'] != have_to:
                diffs.append(f'to {span["to"]} by its versions, {have_to} on the model')
            if diffs:
                n_span += 1
                self.review.note('B3', f, INFO, model, 'model dating is not the span of its versions (YL; the '
                                                       'model dating stays B1\'s, IA): ' + '; '.join(diffs))
        if n_span:
            changes['models whose dating is not the span of their versions (listed)'] = n_span
        # UF: model-wide values and the converter factor (lens_model.yaml)
        for r in self.records('lens_model.yaml'):
            mw = r.get('model_wide')
            if mw:
                vs = self.versions_of.get(r['key'], [])
                facts = {k: v for k, v in mw.items() if k in VERSION_FACT_COLUMNS}
                if len(vs) == 1 and set(mw) - {'sources'} <= set(facts):
                    if write:
                        update_row(self.conn, 'camera_lens_version', self.db.id(vs[0]['key']), facts)
                    self.review.stored('B3', 'lens_model.yaml model_wide')
                else:
                    self.review.skip('B3', 'lens_model.yaml model_wide', r['key'],
                                     f'model-wide {", ".join(k for k in mw if k != "sources")} with {len(vs)} '
                                     f'versions (UF)')
                    self.review.note('B3', 'lens_model.yaml model_wide', MODEL_WIDE, r['key'],
                                     f'{ {k: v for k, v in mw.items() if k != "sources"} } fits no single version '
                                     f'of {len(vs)}')
            if 'converter_factor' in r:
                cf = r['converter_factor']
                part = 'lens_model.yaml converter_factor'
                rid = self.db.id(r['key'])
                if not _num(cf):
                    self.review.skip('B3', part, r['key'], f'converter_factor {cf!r} is not a number')
                elif cf > CONVERTER_FACTOR_MAX:
                    self.review.skip('B3', part, r['key'], f'converter_factor {cf:g} is the focal length the '
                                                           f'attachment gives, not a factor: not stored')
                elif rid is None:
                    self.review.skip('B3', part, r['key'], 'model not in photracs')
                elif write:
                    if self.db.row('camera_lens_model', rid)['converter_factor'] == cf:
                        self.review.skip('B3', part, r['key'], 'already in photracs, the same')
                    else:
                        update_row(self.conn, 'camera_lens_model', rid, {'converter_factor': cf})
                        self.review.stored('B3', part)
                else:
                    self.review.stored('B3', part)
        if changes:
            self.review.note('B3', f, INFO, 'changes', ', '.join(f'{k} {v}' for k, v in sorted(changes.items())))

    # B4: shutters and shutter options ----------------------------------------------

    def phase_B4(self, write):
        """Shutters, their sizes and the shutter options of the lenses (SH, US,
        SR, USP, SO; lenses.md L18.8, L18.33). shutters.yaml: a shutter new to
        photracs is created on the shutter-producer role of its producer (the
        role is made, without years, when the company has none) with its name
        and years; its sizes with size and cell thread (every shutter has a size
        "unknown": the collection names `shutter:<slug>:unknown`, B13). The
        record certainty and note are not stored (no field). lens.yaml: a lens
        whose options are still the one UNKNOWN option of A4a / B3 (decision SO)
        gets the export's options in their order, the first in place of that row;
        `size: unknown` is the shared size `shutter:unknown:unknown`. A lens whose
        options were changed in photracs is listed and not overwritten (IA)."""
        f, sp, lp = 'shutters.yaml', 'shutters.yaml sizes', 'lens.yaml lenses'
        changes = defaultdict(int)

        def size_key(s):
            return UNKNOWN_SHUTTER_SIZE if s == 'unknown' else s

        def shutter(r, _):
            key = r.get('key')
            if key_kind(key) != 'shutter':
                return f'key {key!r} is not shutter:<slug>'
            p = r.get('producer')
            if not p or key_kind(p) != 'company' or not self.known(p):
                self._ref('B4', f, key, 'producer', p)
                return f'producer {p!r}: not a company of photracs or of the export (USP: a shutter has a producer)'
            if not r.get('name') or len(r['name']) > 255:
                return 'shutter without a name, or a name longer than 255 characters'
            for fld in ('from', 'to'):
                if r.get(fld) is not None and (isinstance(r[fld], bool) or not isinstance(r[fld], int)):
                    return f'{fld} {r[fld]!r} is not a plain year'
                parse_year(r.get(fld), fld)
            if r.get('from') is not None and r.get('to') is not None and r['from'] > r['to']:
                return f'from {r["from"]} after to {r["to"]}'
            for z in r.get('sizes') or []:
                if not str(z.get('key', '')).startswith(f'{key}:'):
                    self.review.note('B4', f, FIELD, z.get('key'), f'size key not under {key}:')
            rid = self.db.id(key)
            if rid is not None:
                row = self.db.row(SHUTTER_TABLE, rid)
                pid = self._shutter_producer_id(p)
                if (row['name'], row['from_year'], row['to_year'], row['producer_id']) != (
                        r['name'], r.get('from'), r.get('to'), pid):
                    self.review.note('B4', f, CONFLICT, key, 'photracs has this shutter with another name, years or '
                                                             'producer: not overwritten')
                return 'already in photracs'
            return None

        def store_shutter(phase, part, r):
            cid = self.db.id(r['producer'])
            pid = self._shutter_producer_id(r['producer'])
            if pid is None:
                pid = insert_row(self.conn, SHUTTER_PRODUCER_TABLE, {'company_id': cid})
                changes['shutter-producer role created'] += 1
            rid = insert_row(self.conn, SHUTTER_TABLE, {'producer_id': pid, 'name': r['name'],
                                                        'from_year': r.get('from'), 'to_year': r.get('to'),
                                                        'source_key': r['key']})
            self.db.ids['shutter'][r['key']] = rid
            changes['shutter created'] += 1
            if r.get('certainty') or r.get('note'):
                changes['shutter certainty / note not stored (no field)'] += 1
            self.review.stored(phase, part)

        def size(z, s):
            key = z.get('key')
            if key_kind(key) != 'shutter_size' or not str(key).startswith(f'{s.get("key")}:'):
                return f'key {key!r} is not {s.get("key")}:<size>'
            if z.get('size') in (None, '') or len(str(z['size'])) > 255:
                return 'size empty or longer than 255 characters'
            if z.get('cell_thread') is not None and len(str(z['cell_thread'])) > 255:
                return 'cell thread longer than 255 characters'
            if self.db.has(key):
                row = self.db.row(SHUTTER_SIZE_TABLE, self.db.id(key))
                if (row['size'], row['cell_thread']) != (str(z['size']), z.get('cell_thread')):
                    self.review.note('B4', sp, CONFLICT, key, 'photracs has this size with another size or cell '
                                                              'thread: not overwritten')
                return 'already in photracs'
            return None

        def store_size(phase, part, z):
            parent = next(s for s in self.records(f) for x in (s.get('sizes') or []) if x is z)
            sid = self.db.id(parent['key'])
            if sid is None:
                self.review.skip(phase, part, z['key'], f'shutter {parent["key"]} not stored')
                return
            rid = insert_row(self.conn, SHUTTER_SIZE_TABLE, {'shutter_id': sid, 'size': str(z['size']),
                                                             'cell_thread': z.get('cell_thread'),
                                                             'source_key': z['key']})
            self.db.ids['shutter_size'][z['key']] = rid
            changes['shutter size created'] += 1
            if z.get('cell_thread'):
                changes['shutter size with cell thread'] += 1
            self.review.stored(phase, part)

        def target(le):
            out = []
            for o in le.get('shutter_options') or []:
                a = parse_year(o.get('from'), 'from')[0]
                b = parse_year(o.get('to'), 'to')[1]
                out.append((size_key(o.get('size')), a, b, o.get('certainty') or 'UNKNOWN'))
            return out

        def current(lid):
            return [(r[0], r[1], r[2], r[3], r[4]) for r in self.conn.execute(
                f"""SELECT o.id, z.source_key, o.from_year, o.to_year, o.certainty FROM {SHUTTER_OPTION_TABLE} o
                    JOIN {SHUTTER_SIZE_TABLE} z ON z.id = o.size_id WHERE o.lens_id = ? ORDER BY o.id""", (lid,))]

        def options(le, v):
            key = le['key']
            if le.get('mount') != 'mount:shutter':
                return f'shutter options on a lens on {le.get("mount")}, not on mount:shutter'
            for o in le.get('shutter_options') or []:
                s = o.get('size')
                if s != 'unknown' and (key_kind(s) != 'shutter_size' or not self.known(s)):
                    return f'shutter size {s!r} matches nothing'
                if o.get('certainty', 'UNKNOWN') not in CERTAINTY:
                    return f'certainty {o.get("certainty")!r} not in the certainty list'
                extra = set(o) - {'size', 'from', 'to', 'certainty'}
                if extra:
                    self.review.note('B4', lp, FIELD, key, f'shutter option with extra keys {sorted(extra)} (ignored)')
                parse_year(o.get('from'), 'from')
                parse_year(o.get('to'), 'to')
            want = target(le)
            if len(set(w[0] for w in want)) != len(want):
                return 'the same shutter size twice in the options'
            lid = self.db.id(key)
            if lid is None:
                return 'lens not in photracs (B3 stores the lenses first)'
            have = current(lid)
            if [h[1:] for h in have] == want:
                return 'already in photracs, the same'
            if [h[1:] for h in have] != [(UNKNOWN_SHUTTER_SIZE, None, None, 'UNKNOWN')]:
                self.review.note('B4', lp, HAND_EDIT, key,
                                 f'lens {lid}: shutter options changed in photracs ({len(have)} rows, not the one '
                                 f'UNKNOWN option of A4a / B3): not overwritten')
                return 'shutter options changed in photracs: not overwritten (IA)'
            return None

        def store_options(phase, part, le):
            lid = self.db.id(le['key'])
            have = current(lid)
            want = target(le)
            for i, (sk, a, b, cert) in enumerate(want):
                vals = {'size_id': self.db.id(sk), 'from_year': a, 'to_year': b, 'certainty': cert}
                if i == 0:
                    update_row(self.conn, SHUTTER_OPTION_TABLE, have[0][0], vals)
                else:
                    vals['lens_id'] = lid
                    insert_row(self.conn, SHUTTER_OPTION_TABLE, vals)
            named = [w for w in want if w[0] != UNKNOWN_SHUTTER_SIZE]
            changes['lenses with a named shutter' if named else 'lenses: unknown option, certainty changed'] += 1
            changes['options to a named shutter size'] += len(named)
            changes['options added beside the first'] += len(want) - 1
            self.review.stored(phase, part)

        if write:
            for t in (SHUTTER_PRODUCER_TABLE, SHUTTER_TABLE, SHUTTER_SIZE_TABLE, SHUTTER_OPTION_TABLE):
                if not has_table(self.conn, t):
                    raise ValueError(f'B4 cannot write: table {t} is missing (apply V0036 first)')
            if not self.db.has(UNKNOWN_SHUTTER_SIZE):
                raise ValueError(f'B4 cannot write: no size {UNKNOWN_SHUTTER_SIZE} (A4a, V0036)')
        self._each('B4', f, 'record', shutter, store_shutter if write else None)
        self._each('B4', f, 'sizes', size, store_size if write else None)
        self._each('B4', 'lens.yaml', 'lenses', options, store_options if write else None)
        # Shutter lenses the export gives no options for keep their unknown option
        with_options = {le.get('key') for v in self.records('lens.yaml') for le in (v.get('lenses') or [])
                        if 'shutter_options' in le}
        if self.records('lens.yaml') and has_table(self.conn, SHUTTER_OPTION_TABLE):
            for lid, key in self.conn.execute("""SELECT l.id, l.source_key FROM camera_lens l
                    JOIN camera_lens_mount m ON m.id = l.mount_id WHERE m.kind = 'SHUTTER' ORDER BY l.id"""):
                if key not in with_options:
                    self.review.note('B4', lp, INFO, key, f'lens {lid} on Shutter has no shutter options in the '
                                                          f'export: keeps its options')
        if changes:
            self.review.note('B4', f, INFO, 'changes', ', '.join(f'{k} {v}' for k, v in sorted(changes.items())))

    def _shutter_producer_id(self, company_key):
        cid = self.db.id(company_key)
        if cid is None:
            return None
        row = self.conn.execute(f'SELECT MIN(id) FROM {SHUTTER_PRODUCER_TABLE} WHERE company_id = ?', (cid,)).fetchone()
        return row[0]

    # B6: companies, brands, producers and builders -----------------------------------

    def phase_B6(self, write):
        """Companies, company relations, brands and builders (WM, MB, RK, PB, BR,
        NH; L18.9). companies.yaml: a company new to photracs (`new: true`) is
        created with its short name (L16), full name, years and name history;
        a photracs company keeps its name, full name and years (a different
        value is listed, never overwritten, IA / UR); `relations` become
        company relations (company = the record's company, other company =
        `to`; the direction of a kind is said by the note, the export is not
        consistent there); the rare kinds of `notes` (RK, NH) and the record
        `note` become the company's note, each rare relation also on the
        review list. brands.yaml: the brand with its owner and licensee
        periods (BrandOwnership); the 36 trade brands are the exporter's
        skipped list and stay companies (BR). lens_model.yaml: the producer is
        compared with photracs' (listed, never changed), `brand` fills the
        empty "sold under", `builders` become model builders (a company, or
        only a text; a text equal to the company's name is not repeated). The
        record certainty and `sources` are not stored (no field; B12)."""
        f, bf, mf = 'companies.yaml', 'brands.yaml', 'lens_model.yaml'
        changes = defaultdict(int)
        # export v2 (B6b): `relation_direction` says the record holding a relation is the acting party
        v2 = bool((self.files.get(f) or {}).get('relation_direction'))
        touched = set()
        export_new = {r['key']: r for r in self.records(f) if r.get('new') and key_kind(r.get('key')) == 'company'}
        export_brands = {r['key'] for r in self.records(bf) if key_kind(r.get('key')) == 'brand'}
        created = set()

        def company_ok(key):
            """A company key that is or will be in photracs."""
            return key_kind(key) == 'company' and (self.db.has(key) or key in export_new)

        def company_name_of(key):
            cid = self.db.id(key)
            if cid is not None:
                return self.conn.execute('SELECT name FROM photo_equipment_company WHERE id = ?', (cid,)).fetchone()[0]
            return short_company_name(export_new[key]['name'])

        def plain_year(v, what):
            if v is None:
                return None
            if isinstance(v, bool) or not isinstance(v, int):
                raise YearError(f'{what} {v!r} is not a plain year')
            parse_year(v, what)
            return v

        def note_text(r):
            """The company note: the record note, then one line per rare relation kind (RK, NH)."""
            lines = [r['note']] if r.get('note') else []
            for n in r.get('notes') or []:
                year = relation_years(n)[0]
                tail = ', '.join(str(x) for x in (n.get('kind'), company_name_of(n['to']) if n.get('to') else None,
                                                  year) if x is not None)
                lines.append(f'{n.get("text") or ""} ({tail})'.strip())
            return '\n'.join(lines) or None

        def ensure_company(key):
            cid = self.db.id(key)
            if cid is not None:
                return cid
            r = export_new[key]
            cid = create_company(self.conn, key, r['name'], r.get('from'), r.get('to'), r.get('names') or [])
            self.db.ids['company'][key] = cid
            created.add(key)
            changes['company created'] += 1
            changes['company name created'] += len(r.get('names') or [])
            return cid

        # companies -------------------------------------------------------------
        def company(r, _):
            key = r.get('key')
            if key_kind(key) != 'company':
                return f'key {key!r} is not maker:<id>'
            rid = self.db.id(key)
            if rid is None and not r.get('new'):
                return 'company not in photracs and not marked new: true'
            if rid is not None and key not in created:
                row = self.db.row('photo_equipment_company', rid)
                names = [tuple(n) for n in self.conn.execute(
                    'SELECT name, from_year, to_year FROM company_name WHERE company_id = ? ORDER BY id', (rid,))]
                if r.get('new'):
                    same = (r.get('name') in (row['name'], row['full_name']) and row['founded_year'] == r.get('from')
                            and row['closed_year'] == r.get('to')
                            and names == [(n['name'], n.get('from'), n.get('to')) for n in r.get('names') or []])
                    self.review.note('B6', f, INFO if same else CONFLICT, key,
                                     'marked new: true, but photracs has it'
                                     + (' with the same name, years and name history' if same else
                                        ' with another name, years or name history: not overwritten'))
                elif r.get('name') and r['name'] not in (row['name'], row['full_name']):
                    self.review.note('B6', f, CONFLICT, key,
                                     f'name "{r["name"]}" in the export, "{row["name"]}" / "{row["full_name"]}" in '
                                     f'photracs: not overwritten')
                for col, fld in (('founded_year', 'from'), ('closed_year', 'to')):
                    if not r.get('new') and r.get(fld) is not None and row[col] != r[fld]:
                        self.review.note('B6', f, CONFLICT, key,
                                         f'{fld} {r[fld]} in the export, {col} {row[col]} in photracs: not overwritten')
                self._hand_edits('B6', f, key, 'company', rid)
            elif r.get('new'):
                if not r.get('name') or len(r['name']) > 255:
                    return 'new company without a name, or a name longer than 255 characters'
                plain_year(r.get('from'), 'from')
                plain_year(r.get('to'), 'to')
                if r.get('from') is not None and r.get('to') is not None and r['from'] > r['to']:
                    return f'from {r["from"]} after to {r["to"]}'
                for n in r.get('names') or []:
                    if not n.get('name') or len(n['name']) > 255:
                        return f'name {n.get("name")!r} empty or longer than 255 characters'
                    a, b = plain_year(n.get('from'), 'name from'), plain_year(n.get('to'), 'name to')
                    if a is not None and b is not None and a > b:
                        return f'name {n["name"]!r}: from {a} after to {b}'
            for rel in r.get('relations') or []:
                target = relation_target(rel)
                if not target:
                    return f'relation without a target: {rel}'
                if not company_ok(target):
                    self._ref('B6', f, key, 'relation to', target)
                    return f'relation to {target}: not a company of photracs or of the export'
                if target == key:
                    return 'relation to the company itself'
                if not self._value('B6', f, key, 'relation kind', rel.get('kind'), 'company_relation') \
                        or not rel.get('kind'):
                    return f'relation without a valid kind: {rel}'
                start, end = relation_years(rel)
                plain_year(start, 'relation from_year')
                plain_year(end, 'relation to_year')
                if rel.get('certainty') is not None and rel['certainty'] not in CERTAINTY:
                    return f'relation certainty {rel["certainty"]!r} not in the list'
                if rel.get('note') and len(rel['note']) > 1000:
                    return 'relation note longer than 1000 characters'
            for n in r.get('notes') or []:
                if n.get('to') and not company_ok(n['to']):
                    self._ref('B6', f, key, 'note to', n['to'])
                    return f'note to {n["to"]}: not a company of photracs or of the export'
                plain_year(relation_years(n)[0], 'note from_year')
                self.review.note('B6', f, INFO, key, f'rare relation kind "{n.get("kind")}" to {n.get("to")}: '
                                                     f'a line of the company note (RK, NH)')
            text = note_text(r)
            if text and len(text) > COMPANY_NOTE_LIMIT:
                return f'company note longer than {COMPANY_NOTE_LIMIT} characters'
            return None

        def store_company(phase, part, r):
            key = r['key']
            was_new = self.db.id(key) is None or key in created
            cid = ensure_company(key)
            wrote = was_new
            for rel in r.get('relations') or []:
                start, end = relation_years(rel)
                other = ensure_company(relation_target(rel))
                if v2:
                    state, rid = place_company_relation(self.conn, cid, other, rel['kind'], start, end,
                                                        rel.get('certainty') or 'UNKNOWN', rel.get('note'),
                                                        rel['kind'] in DIRECTED_RELATION_KINDS)
                    touched.add(rid)
                    if state in ('direction set', 'turned round'):
                        wrote = True
                        changes[f'relation {state}' + ('' if rel['kind'] in DIRECTED_RELATION_KINDS
                                                       else ' (no direction)')] += 1
                else:
                    state = write_company_relation(self.conn, cid, other, rel['kind'], start, end,
                                                   rel.get('certainty') or 'UNKNOWN', rel.get('note'))
                if state == 'stored':
                    wrote = True
                    changes[f'relation {rel["kind"]}'] += 1
                    if rel.get('certainty') is None:
                        changes['relation certainty empty -> UNKNOWN'] += 1
                    if rel.get('sources'):
                        changes['relation sources left to B12'] += 1
            for n in r.get('notes') or []:
                if n.get('to'):
                    ensure_company(n['to'])
            text = note_text(r)
            if text:
                cur = self.conn.execute('SELECT note FROM photo_equipment_company WHERE id = ?', (cid,)).fetchone()[0]
                if cur in (None, ''):
                    self.conn.execute('UPDATE photo_equipment_company SET note = ? WHERE id = ?', (text, cid))
                    wrote = True
                    changes['company note set'] += 1
                    changes['company note lines (rare relation kinds)'] += len(r.get('notes') or [])
                    changes['company note lines (record note)'] += 1 if r.get('note') else 0
                elif cur != text:
                    self.review.note(phase, part, CONFLICT, key, 'photracs has another company note: not overwritten')
            if r.get('sources'):
                changes['company sources left to B12'] += 1
            if wrote:
                self.review.stored(phase, part)
            else:
                self.review.skip(phase, part, key, 'already in photracs, the same')

        # brands ------------------------------------------------------------------
        def brand(r, _):
            key = r.get('key')
            if key_kind(key) != 'brand':
                return f'key {key!r} is not brand:'
            if not r.get('name') or len(r['name']) > 255:
                return 'brand without a name, or a name longer than 255 characters'
            if r.get('note') and len(r['note']) > 1000:
                return 'brand note longer than 1000 characters'
            for o in r.get('ownerships') or []:
                if not company_ok(o.get('company')):
                    self._ref('B6', bf, key, 'ownership company', o.get('company'))
                    return f'ownership company {o.get("company")}: not a company of photracs or of the export'
                if not self._value('B6', bf, key, 'ownership kind', o.get('kind'), 'brand_ownership') \
                        or not o.get('kind'):
                    return f'ownership without a valid kind: {o}'
                a, b = plain_year(o.get('from'), 'ownership from'), plain_year(o.get('to'), 'ownership to')
                if a is not None and b is not None and a > b:
                    return f'ownership from {a} after to {b}'
                if o.get('certainty') is not None and o['certainty'] not in CERTAINTY:
                    return f'ownership certainty {o["certainty"]!r} not in the list'
                if o.get('note') and len(o['note']) > 1000:
                    return 'ownership note longer than 1000 characters'
            return None

        def store_brand(phase, part, r):
            bid, state = write_brand(self.conn, r['key'], r['name'], r.get('note'))
            if state == 'conflict':
                self.review.skip(phase, part, r['key'], 'already in photracs with another name: not overwritten')
                return
            self.db.ids['brand'][r['key']] = bid
            wrote = state == 'stored'
            if wrote:
                changes['brand'] += 1
            for o in r.get('ownerships') or []:
                if write_brand_ownership(self.conn, bid, ensure_company(o['company']), o['kind'], o.get('from'),
                                         o.get('to'), o.get('certainty') or 'UNKNOWN', o.get('note')) == 'stored':
                    wrote = True
                    changes[f'brand ownership {o["kind"]}'] += 1
            if wrote:
                self.review.stored(phase, part)
            else:
                self.review.skip(phase, part, r['key'], 'already in photracs, the same')

        # producers, brands and builders of the models --------------------------------
        def model_plan(r, rid):
            """(sold-under brand key or None, [(company key, text, builder)]) still to store."""
            brand_key = None
            if r.get('brand') and rid is not None:
                cur = self.db.row('camera_lens_model', rid)
                if cur is None or 'sold_under_id' not in cur.keys() or cur['sold_under_id'] is None:
                    brand_key = r['brand']
            elif r.get('brand'):
                brand_key = r['brand']
            builders = []
            for b in r.get('builders') or []:
                ck = b.get('company')
                text = b.get('text')
                if ck and text and text in (company_name_of(ck), self._full_name(ck)):
                    text = None
                elif not ck and text and self._company_by_name(text):
                    ck, text = self._company_by_name(text), None
                cid = self.db.id(ck) if ck else None
                if rid is not None and (ck is None or cid is not None) and has_table(self.conn, BUILDER_TABLE) \
                        and model_builder_exists(self.conn, rid, cid, text, b.get('from')):
                    continue
                builders.append((ck, text, b))
            return brand_key, builders

        def producer(r, _):
            key = r['key']
            if not (self.db.has(key) or key in self.new_models):
                return 'model matches nothing'
            p = r.get('producer')
            if p is not None:
                if not self._ref('B6', mf, key, 'producer', p):
                    return f'producer {p} matches nothing'
                row = self.db.models_of_makers([p[len('maker:'):]]).get(key) if self.db.has(key) else None
                if self.db.has(key) and row is None:
                    self.review.note('B6', mf, CONFLICT, key, f'producer {p} in the export, another company in '
                                                              f'photracs: not changed')
            if r.get('brand') is not None and not (self.db.has(r['brand']) or r['brand'] in export_brands):
                self._ref('B6', mf, key, 'brand', r['brand'])
                return f'brand {r["brand"]} is in neither brands.yaml nor photracs'
            for b in r.get('builders') or []:
                if b.get('company') and not company_ok(b['company']):
                    self._ref('B6', mf, key, 'builder', b['company'])
                    return f'builder {b["company"]}: not a company of photracs or of the export'
                if not b.get('company') and not b.get('text'):
                    return f'builder without company or text: {b}'
                if b.get('text') and len(b['text']) > 255:
                    return 'builder text longer than 255 characters'
                if b.get('note') and len(b['note']) > 1000:
                    return 'builder note longer than 1000 characters'
                if b.get('certainty') is not None and b['certainty'] not in CERTAINTY:
                    return f'builder certainty {b["certainty"]!r} not in the list'
                x, y = plain_year(b.get('from'), 'builder from'), plain_year(b.get('to'), 'builder to')
                if x is not None and y is not None and x > y:
                    return f'builder from {x} after to {y}'
                if b.get('company') and b['company'] == p:
                    self.review.note('B6', mf, INFO, key, 'builder = the producer (PB: a builder only when '
                                                          'someone else made it)')
                if not b.get('company') and b.get('text') and self._company_by_name(b['text']):
                    self.review.note('B6', mf, INFO, key, f'builder text "{b["text"]}" is exactly the name of one '
                                                          f'photracs company: linked to '
                                                          f'{self._company_by_name(b["text"])}')
            brand_key, builders = model_plan(r, self.db.id(key))
            if not brand_key and not builders:
                return 'already in photracs, the same'
            return None

        def store_model(phase, part, r):
            key = r['key']
            rid = self.db.id(key)
            if rid is None:
                self.review.skip(phase, part, key, 'model not in photracs (B1 creates the new models first)')
                return
            brand_key, builders = model_plan(r, rid)
            if brand_key:
                self.conn.execute('UPDATE camera_lens_model SET sold_under_id = ? WHERE id = ?',
                                  (self.db.id(brand_key), rid))
                changes['model sold under set'] += 1
            for ck, text, b in builders:
                write_model_builder(self.conn, rid, ensure_company(ck) if ck else None, text, b.get('from'),
                                    b.get('to'), b.get('certainty') or 'UNKNOWN', b.get('note'))
                changes['builder to a company' if ck else 'builder as text only'] += 1
                if not b.get('company') and ck:
                    changes['builder text linked to the company of exactly that name'] += 1
                elif ck and b.get('text') and text is None:
                    changes['builder text = the company\'s name, not repeated'] += 1
                if b.get('sources'):
                    changes['builder sources left to B12'] += 1
            self.review.stored(phase, part)

        if write:
            for table in (COMPANY_RELATION_TABLE, BRAND_TABLE, OWNERSHIP_TABLE, BUILDER_TABLE):
                if not has_table(self.conn, table):
                    raise ValueError(f'B6 cannot write: table {table} is missing (apply the B6 schema first)')
            if self.db.ids.get('brand') is None:
                self.db.ids['brand'] = {}
        if write and v2 and 'directed' not in [r[1] for r in self.conn.execute(
                f'PRAGMA table_info({COMPANY_RELATION_TABLE})')]:
            raise ValueError('B6 cannot write the export v2: company_relation has no column directed (B6b)')
        self._each('B6', f, 'record', company, store_company if write else None)
        if write and v2:
            self._relations_not_in_v2(f, touched, changes)
        self._each('B6', bf, 'record', brand, store_brand if write else None)
        self._each('B6', mf, 'record', producer, store_model if write else None)
        for sk in (self.files.get(f) or {}).get('skipped') or []:
            src, reason = str(sk.get('source', '')), str(sk.get('reason', ''))
            if 'in brands.yaml' in reason:
                pair = src.split(' (')[0].split(' -> ')
                if not any(f'brand:{x.strip()}' in export_brands for x in pair):
                    self.review.note('B6', f, MISSING, src, 'brand licence said to be in brands.yaml, but brands.yaml '
                                                            'has no such brand: not imported (to ask of knowhowAi or '
                                                            'enter by hand)')
        if changes:
            self.review.note('B6', f, INFO, 'changes', ', '.join(f'{k} {v}' for k, v in sorted(changes.items())))

    def _relations_not_in_v2(self, f, touched, changes):
        """B6b: a photracs relation the export v2 does not hold. When the v2 holds
        the same relation the other way round (kind and start year equal), the
        two were one relation stored from both sides in v1 ("identical
        duplicates were dropped"): the row is removed and its note, when it
        differs, appended to the note of the one kept. Any other is listed and
        kept (never deleted)."""
        for rid, cid, oid, kind, start, note in self.conn.execute(
                f"""SELECT id, company_id, other_company_id, kind, from_year, note FROM {COMPANY_RELATION_TABLE}
                    ORDER BY id""").fetchall():
            if rid in touched:
                continue
            twin = self.conn.execute(f"""SELECT id, note FROM {COMPANY_RELATION_TABLE} WHERE company_id = ?
                                         AND other_company_id = ? AND kind = ? AND from_year IS ?""",
                                     (oid, cid, kind, start)).fetchone()
            ck = self.conn.execute('SELECT source_key FROM photo_equipment_company WHERE id = ?', (cid,)).fetchone()[0]
            ok = self.conn.execute('SELECT source_key FROM photo_equipment_company WHERE id = ?', (oid,)).fetchone()[0]
            if twin is not None and twin[0] in touched:
                kept = twin[1] or ''
                if note and note not in kept:
                    merged = f'{kept} · {note}' if kept else note
                    if len(merged) > 1000:
                        self.review.note('B6', f, CONFLICT, f'{ck} -> {ok}',
                                         f'relation {rid} {kind} {start}: the other side {twin[0]} holds it, but the '
                                         f'two notes do not fit into one: kept')
                        continue
                    self.conn.execute(f'UPDATE {COMPANY_RELATION_TABLE} SET note = ? WHERE id = ?', (merged, twin[0]))
                    changes['relation note of a removed duplicate appended'] += 1
                self.conn.execute(f'DELETE FROM {COMPANY_RELATION_TABLE} WHERE id = ?', (rid,))
                changes['relation stored from both sides in v1: duplicate removed'] += 1
                self.review.note('B6', f, INFO, f'{ck} -> {ok}',
                                 f'relation {rid} {kind} {start} is relation {twin[0]} seen from the other side '
                                 f'(export v2 dropped the duplicate): removed, its note kept on {twin[0]}')
            else:
                self.review.note('B6', f, MISSING, f'{ck} -> {ok}',
                                 f'relation {rid} {kind} {start} is not in the export v2: kept, direction not set')

    def _full_name(self, key):
        cid = self.db.id(key)
        if cid is None:
            r = next((x for x in self.records('companies.yaml') if x.get('key') == key), None)
            return r.get('name') if r else None
        return self.conn.execute('SELECT full_name FROM photo_equipment_company WHERE id = ?', (cid,)).fetchone()[0]

    def _company_by_name(self, text):
        """The key of the one photracs company whose name or full name is exactly the text; None when there
        is none, more than one, or it has no key."""
        rows = self.conn.execute("""SELECT source_key FROM photo_equipment_company WHERE name = ? OR full_name = ?""",
                                 (text, text)).fetchall()
        return rows[0][0] if len(rows) == 1 and rows[0][0] else None

    # B7: names, texts, model relations ------------------------------------------------

    def phase_B7(self, write):
        """Names, model texts and model relations of lens_model.yaml (ND, SF,
        DS, DS2, MV, LN). On a photracs model (the new ones of B1 included):
        `summary`, `description` and `milestone_reason` fill empty columns;
        the export `note` (the rest of the source notes, LN) fills an empty
        note or is appended to photracs' own note after " · "; `milestone:
        true` sets the flag. The model's name and kind are never overwritten
        (ND): a differing one is listed. `names` go into the name list,
        `relations` become model relations (from = this model, to = the
        model, or only the company when the export names no model; a
        company equal to the model's producer is not repeated). A model
        whose B7 columns changed since the end of track A (or, for a new
        model of B1, since B1 made it) is listed and skipped (IA). Record
        `certainty` and the relation `sources` are not stored (no field; B12)."""
        f = 'lens_model.yaml'
        seen = set()
        db_models = self.db.models_of_makers(self.makers)
        dating = {r['key']: r for r in self.records('lens_model_dating.yaml')}
        changes = defaultdict(int)

        def col(row, c):
            return row[c] if row is not None and c in row.keys() else None

        def table_ready(table):
            return self.conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                                     (table,)).fetchone() is not None

        def plan(r, rid, note_review):
            """(model columns to set, names to add, relations to add) for a record."""
            row = self.db.row('camera_lens_model', rid) if rid is not None else None
            cols = {}
            for field, c in MODEL_TEXT_FIELDS:
                v = r.get(field)
                if not v:
                    continue
                cur = col(row, c)
                if cur in (None, ''):
                    cols[c] = v
                elif cur != v and note_review:
                    self.review.note('B7', f, CONFLICT, r['key'], f'{field} differs from photracs\' own: not overwritten')
            v = r.get('note')
            if v:
                cur = col(row, 'note')
                if cur in (None, ''):
                    cols['note'] = v
                elif v not in cur:
                    joined = cur + NOTE_SEPARATOR + v
                    if len(joined) > 1000:
                        if note_review:
                            self.review.note('B7', f, CONFLICT, r['key'], 'note: photracs\' note and the export note '
                                                                          'together exceed 1000 characters: not added')
                    else:
                        cols['note'] = joined
            if r.get('milestone') is True and not col(row, 'milestone'):
                cols['milestone'] = 1
            names = []
            for n in r.get('names') or []:
                if rid is not None and table_ready(NAME_TABLE) and self.conn.execute(
                        f'SELECT 1 FROM {NAME_TABLE} WHERE model_id = ? AND name = ? AND kind = ?',
                        (rid, n['name'], n['kind'])).fetchone():
                    continue
                names.append(n)
            rels = []
            for rel in r.get('relations') or []:
                to_model = self.db.id(rel['to_model']) if rel.get('to_model') else None
                to_company = self.db.id(rel['to_maker']) if rel.get('to_maker') else None
                if to_model is not None and to_company is not None:
                    producer = self.conn.execute("""SELECT p.company_id FROM camera_lens_model m
                        JOIN camera_lens_producer p ON p.id = m.producer_id WHERE m.id = ?""", (to_model,)).fetchone()
                    if producer is not None and producer[0] == to_company:
                        to_company = None
                if rid is not None and table_ready(RELATION_TABLE) and self.conn.execute(
                        f"""SELECT 1 FROM {RELATION_TABLE} WHERE from_model_id = ? AND kind = ?
                            AND to_model_id IS ? AND to_company_id IS ?""",
                        (rid, rel['kind'], to_model, to_company)).fetchone():
                    continue
                rels.append((rel, to_model, to_company))
            return cols, names, rels

        def hand_edited(key, rid):
            """IA: an old model against the baseline; a new model of B1 against what B1 wrote."""
            if rid is None:
                return False
            if key in self.new_models and key in dating:
                row = self.db.row('camera_lens_model', rid)
                d = dating[key]
                diff = [c for c, want in (('name', d.get('name')), ('kind', d.get('kind')), ('note', None),
                                          ('milestone', 0)) if row[c] != want]
                if diff:
                    self.review.note('B7', f, HAND_EDIT, key, f'camera_lens_model {rid}: {", ".join(diff)} changed '
                                                              f'since B1 created it: not overwritten')
                return bool(diff)
            return bool(self._hand_edits('B7', f, key, 'model', rid))

        def model(r, _):
            key = r.get('key')
            if key_kind(key) != 'model':
                return f'key {key!r} is not a model key'
            seen.add(key)
            rid = self.db.id(key)
            if rid is None and key not in self.new_models:
                return 'model neither in photracs nor new in lens_model_dating.yaml'
            if r.get('kind') is not None and r['kind'] not in LISTS['model_kind']:
                return f'kind {r["kind"]!r} not in the lens type list'
            if rid is not None:
                row = self.db.row('camera_lens_model', rid)
                if r.get('name') and r['name'] != row['name']:
                    self.review.note('B7', f, CONFLICT, key, f'name "{r["name"]}" in the export, "{row["name"]}" in '
                                                             f'photracs: not overwritten (ND)')
                if r.get('kind') and row['kind'] and r['kind'] != row['kind']:
                    self.review.note('B7', f, CONFLICT, key, f'kind {r["kind"]} in the export, {row["kind"]} in '
                                                             f'photracs: not overwritten')
            for field, limit in (('summary', 255), ('description', 4000), ('milestone_reason', 1000), ('note', 1000)):
                if r.get(field) and len(r[field]) > limit:
                    return f'{field} longer than {limit} characters ({len(r[field])})'
            for n in r.get('names') or []:
                if not self._value('B7', f, key, 'names.kind', n.get('kind'), 'name_kind') or not n.get('kind'):
                    return f'name {n.get("name")!r} without a valid kind'
                if not n.get('name') or len(n['name']) > 255:
                    return f'name {n.get("name")!r} empty or longer than 255 characters'
                try:
                    name_years(n)
                except YearError as e:
                    return f'name {n["name"]!r}: {e}'
            for rel in r.get('relations') or []:
                if not self._value('B7', f, key, 'relation kind', rel.get('kind'), 'model_relation') \
                        or not rel.get('kind'):
                    return f'relation without a valid kind: {rel}'
                if not (rel.get('to_model') or rel.get('to_maker')):
                    return f'relation without to_model / to_maker: {rel}'
                if not self._ref('B7', f, key, 'relation to_model', rel.get('to_model')):
                    return f'relation to_model {rel["to_model"]} matches nothing'
                if not self._ref('B7', f, key, 'relation to_maker', rel.get('to_maker')):
                    return f'relation to_maker {rel["to_maker"]} matches nothing'
                if rel.get('to_maker') and not self.db.has(rel['to_maker']):
                    return f'relation to_maker {rel["to_maker"]} is not a photracs company (B6 brings new companies)'
                if rel.get('to_model') == key:
                    return 'relation to the model itself'
                if rel.get('certainty') is not None and rel['certainty'] not in CERTAINTY:
                    return f'relation certainty {rel["certainty"]!r} not in the list'
                if rel.get('note') and len(rel['note']) > 1000:
                    return 'relation note longer than 1000 characters'
            if r.get('summary') and len(r['summary']) > 160:
                self.review.note('B7', f, INFO, key, f'summary of {len(r["summary"])} characters (about 120 asked)')
            cols, names, rels = plan(r, rid, True)
            if not (cols or names or rels):
                return 'already in photracs, the same'
            if hand_edited(key, rid):
                return 'hand edit: not overwritten (IA)'
            return None

        def store(phase, part, r):
            key = r['key']
            rid = self.db.id(key)
            if rid is None:
                self.review.skip(phase, part, key, 'model not in photracs (B1 creates the new models first)')
                return
            cols, names, rels = plan(r, rid, False)
            missing = [rel['to_model'] for rel, tm, _ in rels if rel.get('to_model') and tm is None]
            if missing:
                self.review.skip(phase, part, key, f'relation to_model {missing[0]} not in photracs yet')
                return
            row = self.db.row('camera_lens_model', rid)
            if 'note' in cols:
                changes['note appended to photracs\' note' if row['note'] else 'note set'] += 1
            for c in cols:
                if c != 'note':
                    changes[f'{c} set'] += 1
            set_model_columns(self.conn, rid, cols)
            for n in names:
                write_model_name(self.conn, rid, n)
                changes[f'name {n["kind"]}'] += 1
            for rel, to_model, to_company in rels:
                write_model_relation(self.conn, rid, rel['kind'], to_model, to_company,
                                     rel.get('certainty') or 'UNKNOWN', rel.get('note'))
                changes[f'relation {rel["kind"]}'] += 1
                changes['relation to a model' if to_model is not None else 'relation to only a company'] += 1
                if rel.get('to_maker') and to_model is not None and to_company is None:
                    changes['relation company = the model\'s producer, not repeated'] += 1
                if rel.get('certainty') is None:
                    changes['relation certainty empty -> UNKNOWN'] += 1
                if rel.get('sources'):
                    changes['relation sources left to B12'] += 1
            self.review.stored(phase, part)

        self._each('B7', f, 'record', model, store if write else None)
        for key in sorted(set(db_models) - seen):
            self.review.note('B7', f, MISSING, key, f'photracs model "{db_models[key]["name"]}" has no record')
        if changes:
            self.review.note('B7', f, INFO, 'changes', ', '.join(f'{k} {v}' for k, v in sorted(changes.items())))

    # B8: constructions, types, features, patents ----------------------------------------

    def phase_B8(self, write):
        """Construction types, patents and constructions (LS, SG, CT, PC, MP, NM,
        EG, XF P5, NH; L18.10, L18.18).

        construction_types.yaml -> the type tree (`from` -> from_year; the record
        certainty is not stored); patents.yaml -> patents (key country + number
        without leading zeros, XF P5; `raw_number`, `assignee`, `inventor` lists
        joined with "; "); constructions.yaml -> constructions (name = the design
        id, CN), their features, their patents with the example number and their
        models (kind, certainty; `evidence`, `sources` and `claims` are B12's);
        lens_model.yaml `construction_type` -> the type of the model's own
        construction where it has none (GUESSED; a different type is listed);
        `refuted_links` -> a note on the model (PC). Then the photracs side (only
        while the model still has its count columns, NH): a model with element /
        group counts, a type or a real old design text but no own construction
        gets a bare one `construction:bare:<id>` (EG); the 93 real design texts go
        into the note of the model's own constructions, "n/?" and "unknown" go;
        every model whose counts differ from its own constructions is listed
        (the construction's counts stay). A key photracs has is never
        overwritten (one import per area, UR)."""
        conn = self.conn
        tables = (CTYPE_TABLE, FEATURE_TABLE, CONSTRUCTION_TABLE, CONSTRUCTION_FEATURE_TABLE, PATENT_TABLE,
                  CONSTRUCTION_PATENT_TABLE, MODEL_CONSTRUCTION_TABLE)
        ready = all(has_table(conn, t) for t in tables)
        if write and not ready:
            raise RuntimeError('the construction tables are missing: apply V0056 first')
        F_TYPES, F_PATENTS, F_CONS, F_MODELS = ('construction_types.yaml', 'patents.yaml', 'constructions.yaml',
                                                'lens_model.yaml')
        changes = defaultdict(int)
        types = {r.get('key'): r for r in self.records(F_TYPES)}
        patents = {r.get('key'): r for r in self.records(F_PATENTS)}
        cons = {r.get('key'): r for r in self.records(F_CONS)}
        type_ids, patent_ids, con_ids = {}, {}, {}

        def existing(table, key):
            if not ready:
                return None
            row = conn.execute(f'SELECT id FROM {table} WHERE source_key = ?', (key,)).fetchone()
            return row[0] if row else None

        def model_id(key):
            return self.db.id(key)

        # ── construction types ──
        def ctype(r, _):
            key = r.get('key')
            if key_kind(key) != 'ctype':
                return f'key {key!r} is not ctype:'
            if not r.get('name') or len(r['name']) > 255:
                return 'name empty or longer than 255 characters'
            if r.get('parent') and r['parent'] not in types and existing(CTYPE_TABLE, r['parent']) is None:
                self._ref('B8', F_TYPES, key, 'parent', r['parent'])
                return f'parent {r["parent"]} matches nothing'
            if r.get('from') is not None and not isinstance(r['from'], int):
                return f'from {r["from"]!r} is not a year'
            rid = existing(CTYPE_TABLE, key)
            if rid is not None:
                row = conn.execute(f'SELECT name, from_year FROM {CTYPE_TABLE} WHERE id = ?', (rid,)).fetchone()
                if (row[0], row[1]) != (r['name'], r.get('from')):
                    self.review.note('B8', F_TYPES, CONFLICT, key, 'differs from photracs\' own: not overwritten')
                return 'already in photracs'
            return None

        def store_ctype(phase, part, r):
            type_ids[r['key']] = insert_row(conn, CTYPE_TABLE, {'source_key': r['key'], 'name': r['name'],
                                                                'from_year': r.get('from')})
            self.review.stored(phase, part)

        self._each('B8', F_TYPES, 'record', ctype, store_ctype if write else None)
        for key, rid in type_ids.items():
            parent = types[key].get('parent')
            if parent:
                update_row(conn, CTYPE_TABLE, rid, {'parent_id': type_ids.get(parent) or existing(CTYPE_TABLE,
                                                                                                   parent)})
                changes['type with a parent'] += 1
        bauart = (self.files.get(F_TYPES) or {}).get('bauart_lines') or []
        if bauart:
            self.review.note('B8', f'{F_TYPES} bauart_lines', INFO, 'bauart lines',
                             f'{len(bauart)} lines ({sum(1 for b in bauart if b.get("type"))} with a type): the lines '
                             f'are B10\'s; the export put their types on the constructions already (correction 11)')

        def type_id(key):
            return type_ids.get(key) or existing(CTYPE_TABLE, key)

        # ── patents ──
        def patent(r, _):
            key = r.get('key')
            if key != f'patent:{r.get("country")}{r.get("number")}':
                return f'key {key!r} is not patent:<country><number> of its fields (XF P5)'
            if not r.get('country') or not r.get('number'):
                return 'country or number empty'
            if str(r['number']).startswith('0'):
                return 'number with a leading zero (XF P5)'
            if r.get('kind_code') is not None and len(str(r['kind_code'])) > 255:
                return 'kind code longer than 255 characters'
            for f in ('raw_number', 'assignee', 'inventor'):
                v = r.get(f)
                if v is not None and not isinstance(v, list):
                    return f'{f} is not a list'
                if v and len(LIST_SEPARATOR.join(v)) > 255:
                    return f'{f} longer than 255 characters'
            if r.get('note') and len(r['note']) > 1000:
                return 'note longer than 1000 characters'
            if existing(PATENT_TABLE, key) is not None:
                return 'already in photracs'
            return None

        def store_patent(phase, part, r):
            def joined(f):
                return LIST_SEPARATOR.join(r[f]) if r.get(f) else None
            patent_ids[r['key']] = insert_row(conn, PATENT_TABLE, {
                'source_key': r['key'], 'country': r['country'], 'number': str(r['number']),
                'kind_code': r.get('kind_code'), 'raw_number': joined('raw_number'), 'assignee': joined('assignee'),
                'inventor': joined('inventor'), 'filed_date': r.get('filed'), 'granted_date': r.get('granted'),
                'link': r.get('link'), 'note': r.get('note')})
            if r.get('kind_code'):
                changes['patent with a kind code'] += 1
            if len(r.get('raw_number') or []) > 1:
                changes['patent written twice in the source, merged (XF P5)'] += 1
            self.review.stored(phase, part)

        self._each('B8', F_PATENTS, 'record', patent, store_patent if write else None)

        # ── constructions ──
        def construction(r, _):
            key = r.get('key')
            if key_kind(key) != 'construction':
                return f'key {key!r} is not construction:'
            for f in ('element_count', 'group_count'):
                v = r.get(f)
                if v is not None and (not isinstance(v, int) or isinstance(v, bool) or v < 1):
                    return f'{f} {v!r} is not a positive number'
            if r.get('type') is not None:
                if r['type'] not in types and existing(CTYPE_TABLE, r['type']) is None:
                    return f'type {r["type"]} matches nothing'
                if r.get('type_certainty') not in CERTAINTY:
                    return f'type certainty {r.get("type_certainty")!r} not in the list'
            for feat in r.get('features') or []:
                if feat not in LISTS['construction_feature']:
                    return f'feature {feat!r} not in the list'
            for p in r.get('patents') or []:
                if p.get('patent') not in patents and existing(PATENT_TABLE, p.get('patent')) is None:
                    return f'patent {p.get("patent")} matches nothing'
                if p.get('example') is not None and len(str(p['example'])) > 255:
                    return 'example number longer than 255 characters'
            for m in r.get('models') or []:
                if m.get('kind') not in LISTS['construction_link']:
                    return f'link kind {m.get("kind")!r} not in the list'
                if m.get('certainty') not in CERTAINTY:
                    return f'link certainty {m.get("certainty")!r} not in the list'
                if model_id(m.get('model')) is None:
                    return f'model {m.get("model")} is not in photracs'
            d = r.get('designer')
            if d is not None and (not isinstance(d, dict) or set(d) != {'person'} or len(d['person']) > 255):
                return f'designer {d!r} is not a person text of up to 255 characters'
            if r.get('note') and len(r['note']) > 1000:
                return 'note longer than 1000 characters'
            if existing(CONSTRUCTION_TABLE, key) is not None:
                return 'already in photracs'
            return None

        def store_construction(phase, part, r):
            key = r['key']
            cid = insert_row(conn, CONSTRUCTION_TABLE, {
                'source_key': key, 'name': construction_name(key), 'element_count': r.get('element_count'),
                'group_count': r.get('group_count'), 'type_id': type_id(r['type']) if r.get('type') else None,
                'type_certainty': r.get('type_certainty') or 'UNKNOWN',
                'designer': (r.get('designer') or {}).get('person'), 'note': r.get('note')})
            con_ids[key] = cid
            changes['construction bare (counts only)' if key.startswith(BARE_PREFIX) else 'construction of a design'] += 1
            if r.get('type'):
                changes[f'construction type {r["type_certainty"]}'] += 1
            if r.get('designer'):
                changes['construction with a designer'] += 1
            for feat in r.get('features') or []:
                fid = conn.execute(f'SELECT id FROM {FEATURE_TABLE} WHERE code = ?', (feat,)).fetchone()[0]
                insert_row(conn, CONSTRUCTION_FEATURE_TABLE, {'construction_id': cid, 'feature_id': fid})
                changes[f'feature {feat}'] += 1
            for p in r.get('patents') or []:
                pid = patent_ids.get(p['patent']) or existing(PATENT_TABLE, p['patent'])
                insert_row(conn, CONSTRUCTION_PATENT_TABLE, {
                    'construction_id': cid, 'patent_id': pid,
                    'example_number': None if p.get('example') is None else str(p['example'])})
                changes['patent link'] += 1
                if p.get('example') is not None:
                    changes['patent link with an example number'] += 1
            for m in r.get('models') or []:
                insert_row(conn, MODEL_CONSTRUCTION_TABLE, {
                    'model_id': model_id(m['model']), 'construction_id': cid, 'kind': m['kind'],
                    'certainty': m['certainty']})
                changes[f'model link {m["kind"]}'] += 1
                if m.get('evidence'):
                    changes['model link evidence left to B12'] += 1
            if not r.get('models'):
                changes['construction without a model (target of a refuted link)'] += 1
            self.review.stored(phase, part)

        self._each('B8', F_CONS, 'record', construction, store_construction if write else None)

        # the model's own constructions: from the database (after the writer) or the export (plan)
        def own_constructions(mkey):
            mid = model_id(mkey)
            if write and mid is not None:
                return [tuple(x) for x in conn.execute(f"""SELECT c.id, c.element_count, c.group_count, c.type_id,
                    c.note, c.source_key FROM {MODEL_CONSTRUCTION_TABLE} l
                    JOIN {CONSTRUCTION_TABLE} c ON c.id = l.construction_id
                    WHERE l.model_id = ? AND l.kind = 'OWN_DESIGN' ORDER BY c.id""", (mid,))]
            return [(None, c.get('element_count'), c.get('group_count'), c.get('type'), c.get('note'), c['key'])
                    for c in own_of.get(mkey, [])]

        own_of = defaultdict(list)
        for c in self.records(F_CONS):
            for m in c.get('models') or []:
                if m.get('kind') == 'OWN_DESIGN':
                    own_of[m.get('model')].append(c)

        # ── lens_model.yaml: the model's construction type ──
        model_types = {}

        def model_type(r, _):
            key = r.get('key')
            t = r.get('construction_type')
            if t is None:
                return 'no construction type'
            if t not in types and existing(CTYPE_TABLE, t) is None:
                return f'construction_type {t} matches nothing'
            if model_id(key) is None:
                return 'model not in photracs'
            if r.get('refuted_constructions'):
                self.review.note('B8', F_MODELS, FIELD, key, 'refuted_constructions on the model: the export gives '
                                                             'them as constructions.yaml refuted_links')
            return None

        def store_model_type(phase, part, r):
            key, t = r['key'], r['construction_type']
            model_types[key] = t
            owns = own_constructions(key)
            if not owns:
                changes['model type: the model has no own construction, a bare one carries it'] += 1
                self.review.stored(phase, part)
                return
            tid = type_id(t)
            for cid, _, _, have, _, ckey in owns:
                if have is None:
                    update_row(conn, CONSTRUCTION_TABLE, cid, {'type_id': tid, 'type_certainty': 'GUESSED'})
                    changes['model type set on its construction (GUESSED)'] += 1
                elif tid in type_ancestors(conn, have):
                    changes['model type the same as or a parent of its construction\'s type'] += 1
                else:
                    name = conn.execute(f'SELECT name FROM {CTYPE_TABLE} WHERE id = ?', (have,)).fetchone()[0]
                    self.review.note('B8', F_MODELS, CONFLICT, key, f'construction_type {t}, its construction {ckey} '
                                                                    f'has the type "{name}": not overwritten')
            self.review.stored(phase, part)

        def plan_model_type(phase, part, r):
            model_types[r['key']] = r['construction_type']
            self.review.stored(phase, part)

        self._each('B8', F_MODELS, 'record', model_type, store_model_type if write else plan_model_type)

        # ── refuted links (PC): a note on the model with its evidence ──
        part = f'{F_CONS} refuted_links'
        for lk in (self.files.get(F_CONS) or {}).get('refuted_links') or []:
            mkey, design = lk.get('model'), lk.get('design')
            mid = model_id(mkey)
            if mid is None:
                self.review.skip('B8', part, mkey, 'model not in photracs')
                continue
            if design not in cons and existing(CONSTRUCTION_TABLE, design) is None:
                self.review.skip('B8', part, mkey, f'design {design} matches nothing')
                continue
            text = f'Refuted construction {construction_name(design)}' + (
                f' ({lk["evidence"]})' if lk.get('evidence') else '')
            old = conn.execute('SELECT note FROM camera_lens_model WHERE id = ?', (mid,)).fetchone()[0]
            new = append_note(old, text, 1000)
            if new is None:
                self.review.skip('B8', part, mkey, f'model note and "{text}" exceed 1000 characters')
                continue
            if new == old:
                self.review.skip('B8', part, mkey, 'already in the model note')
                continue
            if write:
                update_row(conn, 'camera_lens_model', mid, {'note': new})
            changes['refuted link as a model note'] += 1
            self.review.stored('B8', part)

        # ── the photracs side: bare constructions (EG), design texts and the count comparison (NH) ──
        cols = [r[1] for r in conn.execute('PRAGMA table_info(camera_lens_model)')]
        if not all(c in cols for c in MODEL_COUNT_COLUMNS):
            self.review.note('B8', 'photracs models', INFO, 'counts', 'the model has no count columns any more '
                                                                     '(V0058): no bare constructions, no comparison')
        else:
            self._photracs_models(write, own_constructions, model_types, type_id, changes)
        if changes:
            self.review.note('B8', F_CONS, INFO, 'changes', ', '.join(f'{k} {v}' for k, v in sorted(changes.items())))

    def _photracs_models(self, write, own_constructions, model_types, type_id, changes):
        """EG and NH on the models that photracs has (part 'photracs models')."""
        conn = self.conn
        part = 'photracs models'
        rows = conn.execute("""SELECT id, source_key, name, element_count, group_count, elements_groups
                               FROM camera_lens_model ORDER BY id""").fetchall()
        for r in rows:
            key, e, g, text = r['source_key'], r['element_count'], r['group_count'], r['elements_groups']
            kind = design_text_kind(text) if text is not None else None
            if kind in ('n/?', 'unknown'):
                changes[f'design text {kind} dropped'] += 1
            real = f'Old photracs design text: {text.strip()}' if kind == 'real' else None
            t = model_types.get(key)
            if e is None and g is None and real is None and t is None:
                continue
            owns = own_constructions(key)
            if not owns:
                # EG: a bare construction for the model
                bare = BARE_PREFIX + key[len('lens:'):] if key and key.startswith('lens:') else None
                if bare is None:
                    self.review.skip('B8', part, f'model {r["id"]}', 'model without a source key: no bare key')
                    continue
                if self.conn.execute(f'SELECT 1 FROM {CONSTRUCTION_TABLE} WHERE source_key = ?',
                                     (bare,)).fetchone() if write else False:
                    self.review.skip('B8', part, key, f'{bare} exists already')
                    continue
                if write:
                    cid = insert_row(conn, CONSTRUCTION_TABLE, {
                        'source_key': bare, 'name': construction_name(bare), 'element_count': e, 'group_count': g,
                        'type_id': type_id(t) if t else None, 'type_certainty': 'GUESSED' if t else 'UNKNOWN',
                        'note': real})
                    insert_row(conn, MODEL_CONSTRUCTION_TABLE, {'model_id': r['id'], 'construction_id': cid,
                                                                'kind': 'OWN_DESIGN', 'certainty': 'UNKNOWN'})
                what = ', '.join(w for w, v in (('counts', e is not None or g is not None), ('type', t),
                                                ('design text', real)) if v)
                changes[f'bare construction for a photracs model ({what})'] += 1
                self.review.stored('B8', part)
                continue
            if real is not None:
                for cid, *_rest in owns:
                    if not write:
                        continue
                    old = conn.execute(f'SELECT note FROM {CONSTRUCTION_TABLE} WHERE id = ?', (cid,)).fetchone()[0]
                    new = append_note(old, real, 1000)
                    if new is None:
                        self.review.note('B8', part, CONFLICT, key, f'design text "{text}" does not fit into the note '
                                                                    f'of construction {cid}: not moved')
                    else:
                        update_row(conn, CONSTRUCTION_TABLE, cid, {'note': new})
                changes['design text into the note of its own construction(s)'] += 1
            if e is not None or g is not None:
                counts = [(c[1], c[2]) for c in owns]
                if (e, g) in counts:
                    changes['model counts = its own construction'] += 1
                else:
                    self.review.note('B8', part, CONFLICT, key, f'"{r["name"]}": model {e}/{g}, own construction'
                                     f'{"s" if len(owns) > 1 else ""} '
                                     + ', '.join(f'{c[5]} {c[1]}/{c[2]}' for c in owns)
                                     + ': the construction\'s counts stay (NH); the model\'s go into the link note (NHD)')
                    changes['model counts differ from its own construction(s), listed'] += 1
                    # NHD (L18.33): nothing is lost, the old numbers go into the note of the model's links
                    if write:
                        text_ = f'Old photracs counts of the model: {"?" if e is None else e}/{"?" if g is None else g}'
                        for c in owns:
                            lid, lnote = conn.execute(f"""SELECT id, note FROM {MODEL_CONSTRUCTION_TABLE}
                                WHERE model_id = ? AND construction_id = ?""", (r['id'], c[0])).fetchone()
                            update_row(conn, MODEL_CONSTRUCTION_TABLE, lid, {'note': append_note(lnote, text_, 1000)})
            self.review.stored('B8', part)

    def phase_B9(self, write):
        """The lens setup of a construction (LS; L18.10, L18.19 B9; decision SUD
        of L18.33): surfaces, aspheric coefficients, zoom positions and gaps,
        copied 1:1 from the knowhowAi patents DB `lenses.sqlite` by design id.
        No export file carries them (the full export of 2026-12-18 has no
        setup field), so B9 reads the sha-pinned copy V0009 already reads.

        Every design of the source is counted: stored when photracs has the
        construction `construction:<design id>` (B8) and it has no setup yet;
        skipped when the export merged it into another design
        (`merged_design_ids`: that design's setup is the one copied), when
        the export left it out (no model link, so no construction), or when
        the construction already has setup rows (one import per area, UR:
        never overwritten). The design-level values (focal length, aperture,
        field, conventions, notes) are not stored: no field (LS)."""
        conn = self.conn
        part = SETUP_PART
        if self.setup is None:
            self.review.note('B9', part, INFO, 'setup', 'no lenses.sqlite given (--setup): B9 not run')
            return
        ready = all(has_table(conn, t) for t in SETUP_TABLES)
        if write and not ready:
            raise RuntimeError('the setup tables are missing: apply V0059 first')
        src = connect(self.setup, readonly=True)
        cons = {r.get('key'): r for r in self.records('constructions.yaml')}
        merged_into = {}
        for key, r in cons.items():
            for d in r.get('merged_design_ids') or []:
                if f'construction:{d}' != key:
                    merged_into[d] = key
        changes = defaultdict(int)
        rows = defaultdict(int)
        for (did,) in src.execute('SELECT id FROM design ORDER BY id'):
            key = f'construction:{did}'
            setup = read_setup(src, did)
            if did in merged_into:
                other = merged_into[did]
                same = setup[0] == read_setup(src, construction_name(other))[0]
                self.review.skip('B9', part, did, f'merged by the export into {other}, whose setup is copied'
                                                  + (' (the same surfaces)' if same else ' (other surfaces)'))
                changes['design merged into another (its setup not copied)'] += 1
                if not same:
                    changes['design merged into another with other surfaces (listed)'] += 1
                continue
            cid = self.db.id(key)
            if cid is None:
                self.review.skip('B9', part, did, 'construction listed in the export but not in photracs'
                                 if key in cons else 'not in the export (no model link): no construction in photracs')
                continue
            if ready and conn.execute(f"""SELECT (SELECT COUNT(*) FROM {SURFACE_TABLE} WHERE construction_id = ?)
                    + (SELECT COUNT(*) FROM {ZOOM_POSITION_TABLE} WHERE construction_id = ?)""", (cid, cid)).fetchone()[0]:
                self.review.skip('B9', part, did, 'the construction has setup rows already: not overwritten')
                continue
            if not setup[0]:
                self.review.skip('B9', part, did, 'no surfaces in the source')
                continue
            if write:
                for t, n in write_setup(conn, cid, setup).items():
                    rows[t] += n
            else:
                for t, n in zip(SETUP_TABLES, (len(x) for x in setup)):
                    rows[t] += n
            if setup[1]:
                changes['construction with aspheric coefficients'] += 1
            if setup[2]:
                changes['construction with zoom positions'] += 1
            changes['construction with surfaces'] += 1
            self.review.stored('B9', part)
        src.close()
        for t, n in rows.items():
            changes[f'rows {t}'] = n
        if changes:
            self.review.note('B9', part, INFO, 'changes', ', '.join(f'{k} {v}' for k, v in sorted(changes.items())))

    # B10: lines ------------------------------------------------------------------------

    def phase_B10(self, write):
        """Lens lines (LM, ML, LKD, XF P3; L18.11, L18.19 B10; Q2 and LNP, LNS,
        LNB of L18.33): lines.yaml -> lines of kind SERIES / SYSTEM / GROUP with
        their producer (the company's lens-producer role), parent (a GROUP
        line), years and note, and their members (models). The record
        certainty is not stored (as B8). `system_lines` (XF P3) is the
        export's sorting of the source's 143 `system` lines: a line among the
        records (34), a mount (104) or a mount generation (5); a mount or a
        generation needs no row (its lenses are on it since B2 / B3), so each
        is counted as placed when its target exists. The bauart lines of
        construction_types.yaml are not lines (ML): their types are on the
        constructions since B8, the ones without a single type give nothing
        (one INFO entry). The 46 line rules of the source (tele, enlarger ...)
        are not in the export and give nothing (LKD). A key photracs has is
        never overwritten (one import per area, UR)."""
        conn = self.conn
        F = 'lines.yaml'
        ready = all(has_table(conn, t) for t in (LINE_TABLE, LINE_MEMBER_TABLE))
        if write and not ready:
            raise RuntimeError('the line tables are missing: apply V0061 first')
        changes = defaultdict(int)
        lines = {r.get('key'): r for r in self.records(F)}
        line_ids = {}

        def existing(key):
            if not ready:
                return None
            row = conn.execute(f'SELECT id FROM {LINE_TABLE} WHERE source_key = ?', (key,)).fetchone()
            return row[0] if row else None

        def line(r, _):
            key = r.get('key')
            if key_kind(key) != 'line':
                return f'key {key!r} is not line:'
            if r.get('kind') not in LISTS['line_kind']:
                return f'kind {r.get("kind")!r} is not a line kind (ML)'
            if not r.get('name') or len(r['name']) > 255:
                return 'name empty or longer than 255 characters'
            if self.db.id(r.get('producer')) is None:
                self._ref('B10', F, key, 'producer', r.get('producer'))
                return f'producer {r.get("producer")} is not in photracs'
            p = r.get('parent')
            if p is not None and p not in lines and existing(p) is None:
                return f'parent {p} matches nothing'
            if p is not None and p in lines and lines[p].get('kind') != 'GROUP':
                return f'parent {p} is not a GROUP line (ML)'
            for f in ('from', 'to'):
                if r.get(f) is not None and (not isinstance(r[f], int) or isinstance(r[f], bool)):
                    return f'{f} {r[f]!r} is not a year'
            if r.get('note') and len(r['note']) > 1000:
                return 'note longer than 1000 characters'
            missing = [m for m in r.get('members') or [] if self.db.id(m) is None]
            if missing:
                return f'members not in photracs: {", ".join(missing[:3])}'
            if existing(key) is not None:
                return 'already in photracs'
            return None

        def store(phase, part, r):
            cid = self.db.id(r['producer'])
            pid, created = lens_producer_of_company(conn, cid)
            if created:
                changes['lens-producer role created for a line producer'] += 1
            line_ids[r['key']] = lid = insert_row(conn, LINE_TABLE, {
                'source_key': r['key'], 'name': r['name'], 'producer_id': pid, 'kind': r['kind'],
                'from_year': r.get('from'), 'to_year': r.get('to'), 'note': r.get('note')})
            changes[f'line {r["kind"]}'] += 1
            for m in r.get('members') or []:
                mid = self.db.id(m)
                insert_row(conn, LINE_MEMBER_TABLE, {'line_id': lid, 'model_id': mid})
                changes['member'] += 1
                producer = conn.execute("""SELECT c.source_key FROM camera_lens_model m
                    JOIN camera_lens_producer p ON p.id = m.producer_id
                    JOIN photo_equipment_company c ON c.id = p.company_id WHERE m.id = ?""", (mid,)).fetchone()
                if producer is None or producer[0] != r['producer']:
                    self.review.note('B10', part, CONFLICT, r['key'],
                                     f'member {m} has the producer {producer[0] if producer else None}, the line '
                                     f'{r["producer"]}: stored (LNP)')
                    changes['member of another producer (stored, listed)'] += 1
            self.review.stored(phase, part)

        def plan(phase, part, r):
            changes[f'line {r["kind"]}'] += 1
            changes['member'] += len(r.get('members') or [])
            self.review.stored(phase, part)

        self._each('B10', F, 'record', line, store if write else plan)
        for key, lid in line_ids.items():
            p = lines[key].get('parent')
            if p:
                update_row(conn, LINE_TABLE, lid, {'parent_id': line_ids.get(p) or existing(p)})
                changes['line with a parent'] += 1

        # system_lines (XF P3): the export's sorting of the source's `system` lines
        part = f'{F} system_lines'
        for s in (self.files.get(F) or {}).get('system_lines') or []:
            t = s.get('target')
            kind = key_kind(t)
            if kind == 'line':
                ok = t in lines
            elif kind in ('mount', 'generation'):
                ok = self.db.has(t)
            else:
                ok = False
            if not ok:
                self.review.skip('B10', part, s.get('line'), f'target {t} matches nothing')
                continue
            changes[f'system line placed as {kind}'] += 1
            self.review.stored('B10', part)

        bauart = (self.files.get('construction_types.yaml') or {}).get('bauart_lines') or []
        if bauart:
            typed = sum(1 for b in bauart if b.get('type'))
            self.review.note('B10', 'construction_types.yaml bauart_lines', INFO, 'bauart lines',
                             f'{len(bauart)} construction-type lines are no lines (ML): {typed} gave their type to '
                             f'the constructions (B8, correction 11), {len(bauart) - typed} mix several types and '
                             f'give nothing (LNB)')
        if changes:
            self.review.note('B10', F, INFO, 'changes', ', '.join(f'{k} {v}' for k, v in sorted(changes.items())))

    # B12: sources of the facts (claims later; here: every cited source exists) ---------

    def phase_B12(self, write):
        for name, data in self.files.items():
            if name == 'sources.yaml':
                continue
            levels = [('record', r) for r in data['records']]
            for (f, lvl) in fieldmap.NESTED:
                if f == name:
                    levels += [(lvl, c) for r in data['records'] for c in (r.get(lvl) or [])]
            for lvl, rec in levels:
                cited = list(rec.get('sources') or [])
                for c in rec.get('claims') or []:
                    cited += list(c.get('sources') or [])
                if not ('sources' in rec or 'claims' in rec):
                    continue
                part = name if lvl == 'record' else f'{name} {lvl}'
                # a patent may be cited as a source (request 5.1): it needs a
                # record in patents.yaml, else it is listed (B8 / B12 decide)
                for s in cited:
                    if key_kind(s) == 'patent' and not self.known(s):
                        self.review.note('B12', part, UNMATCHED, rec.get('key', '?'),
                                         f'cites {s}, which is not in patents.yaml')
                missing = [s for s in cited if key_kind(s) != 'patent' and not self.known(s)]
                if missing:
                    self.review.skip('B12', part, rec.get('key', '?'), f'cites sources not in sources.yaml: '
                                                                       f'{", ".join(missing[:3])}')
                else:
                    self.review.stored('B12', part)

    # B13: collection --------------------------------------------------------------------

    def phase_B13(self, write):
        def item(r, _):
            key = r.get('key')
            if key_kind(key) != 'item':
                return f'key {key!r} is not item:'
            what = [f for f in ('lens', 'camera', 'model') if r.get(f)]
            if len(what) != 1:
                return f'needs exactly one of lens / camera / model, has {what or "none"}'
            if r.get('status') not in LISTS['item_status']:
                return f'status {r.get("status")!r} not in the list'
            if r.get('lens') and not self.known(r['lens']):
                return f'lens {r["lens"]} matches no lens of lens.yaml'
            if r.get('model') and not self.known(r['model']):
                return f'model {r["model"]} matches nothing'
            if r.get('camera'):
                self.review.note('B13', 'collection.yaml', INFO, key,
                                 f'camera {r["camera"]}: photracs cameras have no source key yet (camera-key step)')
            if r.get('shutter') and not self.known(r['shutter']):
                self.review.note('B13', 'collection.yaml', UNMATCHED, key, f'shutter {r["shutter"]} matches nothing')
            elif r.get('shutter') and key_kind(r['shutter']) == 'shutter':
                self.review.note('B13', 'collection.yaml', FIELD, key,
                                 f'shutter {r["shutter"]} is a shutter, not a size shutter:<slug>:<size>')
            if isinstance(r.get('fitted_with'), str) and key_kind(r['fitted_with']):
                self.review.note('B13', 'collection.yaml', INFO, key,
                                 f'fitted_with is a key ({r["fitted_with"]}); photracs keeps it as text')
            parse_year(r.get('built'), 'built')
            return None

        self._each('B13', 'collection.yaml', 'record', item)
        for t in (self.files.get('collection.yaml') or {}).get('serial_tables') or []:
            part = 'collection.yaml serial_tables'
            if not self.known(t.get('company')) or t.get('method') not in LISTS['serial_method']:
                self.review.skip('B13', part, t.get('company'), 'company unknown or method not TABLE / LINEAR')
            else:
                self.review.stored('B13', part)

    def phase_B11(self, write):
        """B11 waits for the cameras topic: no export file yet."""

    def phase_B5(self, write):
        """Used-market prices (MU, L18.16): knowhowAi lens-prices/*.yaml, read
        directly (XF P6, export.load_prices), one CameraLensMarketPrice on the
        model per entry with its own Source per thelensdb page (L18.13); a
        model photracs does not have (also not by an old key, RP) is skipped;
        an entry with `variant: true` keeps its name as version text."""
        f = PRICES
        followed = {}

        def model_id(key):
            rid = self.db.id(key)
            if rid is None and key_kind(key) == 'model':
                new = history_lookup(self.conn, key)
                if new is not None:
                    rid = self.db.id(new)
                    if rid is not None:
                        followed[key] = new
            return rid

        def check(r, _):
            key = r.get('key')
            if key_kind(key) != 'model':
                return f'key {key!r} is not a model key'
            if r.get('price_source') != 'thelensdb':
                return f'price source {r.get("price_source")!r} is not thelensdb'
            if model_id(key) is None:
                return 'model not in photracs'
            try:
                price(r)
            except ValueError as e:
                return str(e)
            return None

        def store(phase, part, r):
            state, _, source_state = write_market_price(self.conn, model_id(r['key']), price(r))
            if isinstance(source_state, list):
                self.review.note(phase, part, CONFLICT, f'url:{r["url"]}',
                                 f'source already in photracs with other {", ".join(source_state)}: '
                                 f'not overwritten, the price of {r["key"]} links to it')
            if state == 'same':
                self.review.skip(phase, part, r['key'], 'the model has a price from this page already')
            else:
                self.review.stored(phase, part)

        self._each('B5', f, 'record', check, store if write else None)
        for old, new in sorted(followed.items()):
            self.review.note('B5', f, INFO, old, f'old model key, the price goes to {new} (source key history)')


USED_USD = re.compile(r'^\$(\d{1,3}(?:,\d{3})*|\d+)(?:–\$(\d{1,3}(?:,\d{3})*|\d+))?$')
DATE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


def parse_used_usd(text):
    """'$352–$429' -> (352, 429); a single '$999' -> (999, 999) (XF P6: one
    price format). Raises ValueError."""
    m = USED_USD.match(str(text or '').strip())
    if not m:
        raise ValueError(f'used_usd {text!r} is not "$low–$high" or "$price"')
    low = int(m.group(1).replace(',', ''))
    high = int((m.group(2) or m.group(1)).replace(',', ''))
    if high < low:
        raise ValueError(f'used_usd {text!r}: high below low')
    return low, high


def price(r):
    """The values of one price entry for write_market_price; raises ValueError."""
    low, high = parse_used_usd(r.get('used_usd'))
    url, name, date = r.get('url'), r.get('name'), r.get('date')
    if not isinstance(url, str) or not url.startswith('https://'):
        raise ValueError(f'url {url!r} is not a web address')
    if len(url) > 1000 - len('url:'):
        raise ValueError('url longer than 996 characters')
    if not isinstance(name, str) or not name.strip() or len(name) > 1000:
        raise ValueError('name empty or longer than 1000 characters')
    if not isinstance(date, str) or not DATE.match(date):
        raise ValueError(f'date {date!r} is not YYYY-MM-DD')
    if not isinstance(r.get('variant'), bool):
        raise ValueError(f'variant {r.get("variant")!r} is not true / false')
    return {'low': low, 'high': high, 'currency': 'USD', 'date': date,
            'version_text': name if r['variant'] else None,
            'title': name, 'link': url, 'kind': 'DATABASE'}
