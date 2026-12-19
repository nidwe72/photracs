"""The photracs side of the import: the source keys in the database, the
end-of-track-A baseline for hand edits (IA), the source key history (RP)
and the writers of the phases built so far (B0: sources).
"""
import re
import sqlite3
from datetime import datetime, timezone

from .export import name_years

# key kind -> (table, key column)
KEY_TABLES = {
    'company': ('photo_equipment_company', 'source_key'),
    'mount': ('camera_lens_mount', 'source_key'),
    'generation': ('camera_lens_mount_generation', 'source_key'),
    'model': ('camera_lens_model', 'source_key'),
    'version': ('camera_lens_version', 'source_key'),
    'lens': ('camera_lens', 'source_key'),
    'shutter': ('camera_lens_shutter', 'source_key'),
    'shutter_size': ('camera_lens_shutter_size', 'source_key'),
    'source': ('source', 'source_key'),
    'format': ('image_format', 'source_key'),
    'brand': ('brand', 'source_key'),
    'construction': ('camera_lens_construction', 'source_key'),
    'patent': ('patent', 'source_key'),
    'ctype': ('camera_lens_construction_type', 'source_key'),
}
RECORD_TYPES = {'lens': ('LENS', 'camera_lens'), 'version': ('VERSION', 'camera_lens_version'),
                'model': ('MODEL', 'camera_lens_model')}

# The eight dating fields of decision MDT (L18.12), the same on model, version and lens.
DATING_COLUMNS = ('from_earliest', 'from_latest', 'from_circa', 'to_earliest', 'to_latest', 'to_ongoing',
                  'dating_certainty', 'dating_reason')

# Columns a phase writes on rows photracs already has: compared with the
# baseline before they are written (IA: a hand edit is listed, never
# overwritten).
PHASE_COLUMNS = {
    'B1': {'model': list(DATING_COLUMNS)},
    'B2': {'mount': ['name', 'kind', 'flange_mm', 'from_year', 'to_year', 'producer_id']},
    'B3': {'version': ['name', 'note', 'from_earliest', 'from_latest', 'from_circa', 'to_earliest', 'to_latest',
                       'to_ongoing', 'dating_certainty', 'dating_reason'],
           'lens': ['mount_id', 'generation_id', 'version_id', 'application_area', 'mount_certainty', 'focal_kind',
                    'focal_min', 'focal_max', 'largest_aperture_wide', 'largest_aperture_tele', 'name_addition']
                   + list(DATING_COLUMNS)},
    'B6': {'company': ['name', 'full_name', 'founded_year', 'closed_year']},  # compared and listed, never overwritten
    'B7': {'model': ['name', 'kind', 'note', 'milestone']},
}


def key_kind(key):
    """The kind of a source key (L18.18, KS), or None."""
    if not isinstance(key, str):
        return None
    if key.startswith('maker:'):
        return 'company'
    if key.startswith('mount:'):
        return 'mount'
    if key.startswith('lens:'):
        if '@' in key:
            return 'lens'
        if '/v' in key:
            return 'version'
        return 'model'
    if key.startswith('shutter:'):
        return 'shutter_size' if key.count(':') >= 2 else 'shutter'
    if key.startswith(('source:', 'url:')):
        return 'source'
    for p, k in (('construction:', 'construction'), ('patent:', 'patent'), ('ctype:', 'ctype'), ('line:', 'line'),
                 ('brand:', 'brand'), ('format:', 'format'), ('item:', 'item'), ('camera:', 'camera')):
        if key.startswith(p):
            return k
    if ':' not in key and '#' in key:
        return 'generation'
    return None


def connect(path, readonly=False):
    uri = f'file:{path}?mode=ro' if readonly else f'file:{path}'
    conn = sqlite3.connect(uri, uri=True, isolation_level=None)
    conn.row_factory = sqlite3.Row
    return conn


def has_table(conn, table, schema='main'):
    return conn.execute(f"SELECT 1 FROM {schema}.sqlite_master WHERE type = 'table' AND name = ?",
                        (table,)).fetchone() is not None


class Db:
    """The source keys of the database: key -> row id, per key kind."""

    def __init__(self, conn):
        self.conn = conn
        self.ids = {}
        for kind, (table, col) in KEY_TABLES.items():
            if has_table(conn, table):
                self.ids[kind] = {r[0]: r[1] for r in conn.execute(
                    f'SELECT {col}, id FROM {table} WHERE {col} IS NOT NULL')}
            else:
                self.ids[kind] = None  # table not built yet

    def has(self, key):
        kind = key_kind(key)
        ids = self.ids.get(kind)
        return bool(ids) and key in ids

    def id(self, key):
        ids = self.ids.get(key_kind(key)) or {}
        return ids.get(key)

    def row(self, table, rid):
        return self.conn.execute(f'SELECT * FROM {table} WHERE id = ?', (rid,)).fetchone()

    def models_of_makers(self, makers):
        """{model key: (id, name, kind, producer key)} of the models whose producer is one of the makers."""
        q = ','.join('?' * len(makers))
        return {r['source_key']: r for r in self.conn.execute(f"""
            SELECT m.source_key, m.id, m.name, m.kind, c.source_key AS producer
            FROM camera_lens_model m
            JOIN camera_lens_producer p ON p.id = m.producer_id
            JOIN photo_equipment_company c ON c.id = p.company_id
            WHERE c.source_key IN ({q})""", [f'maker:{m}' for m in makers])}

    def lenses_of_models(self, model_keys):
        """{lens key: row} of the lenses of these models (through their version)."""
        out = {}
        keys = list(model_keys)
        for i in range(0, len(keys), 500):
            part = keys[i:i + 500]
            q = ','.join('?' * len(part))
            for r in self.conn.execute(f"""
                SELECT l.source_key, l.id, l.application_area, mt.source_key AS mount, m.source_key AS model,
                       v.source_key AS version
                FROM camera_lens l JOIN camera_lens_version v ON v.id = l.version_id
                JOIN camera_lens_model m ON m.id = v.model_id JOIN camera_lens_mount mt ON mt.id = l.mount_id
                WHERE m.source_key IN ({q})""", part):
                out[r['source_key']] = r
        return out


class Baseline:
    """The database as it was at the end of track A (IA): a value that differs
    from it was edited by hand since and is not overwritten."""

    def __init__(self, conn, path):
        self.conn = conn
        self.path = path
        # read-only (the connection is opened with uri=True by connect())
        conn.execute('ATTACH DATABASE ? AS base', (f'file:{path}?mode=ro',))

    def changed(self, table, rid, columns, defaults=None):
        """Columns of the row that differ from the baseline; ['(new row)'] when
        the row was added after the baseline. With `defaults` (a dict: column
        -> untouched value, missing = NULL), a row added after the baseline and
        a column added after it (e.g. the lens dating of V0043) are compared
        with the untouched value instead: only a value someone set is listed
        (B3: the versions B1 created, the new columns)."""
        if not has_table(self.conn, table, 'base'):
            return ['(new table)']
        base = self.conn.execute(f'SELECT * FROM base.{table} WHERE id = ?', (rid,)).fetchone()
        now = self.conn.execute(f'SELECT * FROM main.{table} WHERE id = ?', (rid,)).fetchone()
        if base is None and defaults is None:
            return ['(new row)']
        out = []
        for c in columns:
            if c not in now.keys():
                continue  # the column comes with this phase
            if base is not None and c in base.keys():
                if now[c] != base[c]:
                    out.append(c)
            elif defaults is not None and now[c] != defaults.get(c):
                out.append(c)
        return out

    def detach(self):
        self.conn.execute('DETACH DATABASE base')


def now_utc():
    return datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')


def change_key(conn, kind, rid, new_key, phase):
    """Give the lens, version or model row a new source key (or retire its key
    with new_key None) and write the old key into source_key_history (RP).
    The row keeps its id. Returns the old key."""
    record_type, table = RECORD_TYPES[kind]
    old = conn.execute(f'SELECT source_key FROM {table} WHERE id = ?', (rid,)).fetchone()
    if old is None:
        raise KeyError(f'{table} {rid} does not exist')
    old = old[0]
    if old is None:
        raise ValueError(f'{table} {rid} has no source key to change')
    if old == new_key:
        return old
    conn.execute(f'UPDATE {table} SET source_key = ? WHERE id = ?', (new_key, rid))
    conn.execute("""INSERT INTO source_key_history (record_type, record_id, old_key, new_key, phase, changed_at)
                    VALUES (?, ?, ?, ?, ?, ?)""", (record_type, rid, old, new_key, phase, now_utc()))
    return old


def history_lookup(conn, old_key):
    """The current key of a record by one of its old keys, following the chain."""
    seen = set()
    key = old_key
    while key not in seen:
        seen.add(key)
        r = conn.execute('SELECT new_key FROM source_key_history WHERE old_key = ? ORDER BY id DESC LIMIT 1',
                         (key,)).fetchone()
        if r is None:
            return key if key != old_key else None
        if r[0] is None:
            return None
        key = r[0]
    raise ValueError(f'loop in source_key_history at {old_key}')


# --- B0 writer: sources.yaml -> source -----------------------------------

SOURCE_COLUMNS = ('title', 'author', 'link', 'kind')


def write_source(conn, rec):
    """Insert one source; an existing key is not overwritten. Returns
    ('stored', id) | ('same', id) | ('conflict', [columns])."""
    key = rec['key']
    row = conn.execute('SELECT id, title, author, link, kind FROM source WHERE source_key = ?', (key,)).fetchone()
    vals = tuple(rec.get(c) for c in SOURCE_COLUMNS)
    if row is None:
        rid = conn.execute('INSERT INTO source (title, author, link, kind, source_key) VALUES (?, ?, ?, ?, ?)',
                           vals + (key,)).lastrowid
        return 'stored', rid
    diff = [c for c, v in zip(SOURCE_COLUMNS, vals) if row[c] != v]
    return ('same', row['id']) if not diff else ('conflict', diff)


# --- B1 writer: lens_model_dating.yaml -> model dating, new models ---------

def write_model_dating(conn, rid, d):
    """The eight dating fields of MDT on a photracs model (phase B1)."""
    conn.execute(f'UPDATE camera_lens_model SET {", ".join(c + " = ?" for c in DATING_COLUMNS)} WHERE id = ?',
                 tuple(d[c] for c in DATING_COLUMNS) + (rid,))


def lens_producer_of_company(conn, company_id):
    """(lens-producer role id, created): the company's role, the oldest when it
    has several; a role with empty years is created when it has none (B1: a
    new model needs one; B6 brings the companies themselves)."""
    row = conn.execute('SELECT id FROM camera_lens_producer WHERE company_id = ? ORDER BY id LIMIT 1',
                       (company_id,)).fetchone()
    if row is not None:
        return row[0], False
    rid = conn.execute('INSERT INTO camera_lens_producer (company_id) VALUES (?)', (company_id,)).lastrowid
    return rid, True


def create_model(conn, key, name, kind, producer_id, d):
    """A new model with its dating and its one version `<key>/v1` (empty dating,
    VY; the export's versions and lenses come in B3). Returns (model id,
    version id)."""
    mid = conn.execute(f"""INSERT INTO camera_lens_model (name, kind, producer_id, source_key, milestone,
                               {", ".join(DATING_COLUMNS)}) VALUES (?, ?, ?, ?, 0, {", ".join("?" * len(DATING_COLUMNS))})""",
                       (name, kind, producer_id, key) + tuple(d[c] for c in DATING_COLUMNS)).lastrowid
    vid = conn.execute('INSERT INTO camera_lens_version (model_id, source_key) VALUES (?, ?)',
                       (mid, f'{key}/v1')).lastrowid
    return mid, vid


# --- B5 writer: knowhowAi lens-prices -> camera_lens_market_price ---------

PRICE_TABLE = 'camera_lens_market_price'


def write_market_price(conn, model_id, price):
    """Store one used-market price on the model (phase B5; L18.16, MU) with
    its own Source per page URL (L18.13, key `url:<URL>`). `price` holds
    low, high, currency, date, version_text and the source fields title,
    link, kind. An existing source is reused, never overwritten; a source
    whose stored title, link or kind differ is reported. Returns
    ('stored', price id, source state) | ('same', price id, source state),
    'same' when the model already has a price from that source (an import
    runs once, UR); source state is 'stored', 'same' or the list of
    differing source columns."""
    src = {'key': f'url:{price["link"]}', 'title': price['title'], 'author': None, 'link': price['link'],
           'kind': price['kind']}
    state, info = write_source(conn, src)
    if state == 'conflict':
        source_state = info
        sid = conn.execute('SELECT id FROM source WHERE source_key = ?', (src['key'],)).fetchone()[0]
    else:
        source_state, sid = state, info
    row = conn.execute(f'SELECT id FROM {PRICE_TABLE} WHERE model_id = ? AND source_id = ?',
                       (model_id, sid)).fetchone()
    if row is not None:
        return 'same', row[0], source_state
    pid = conn.execute(f"""INSERT INTO {PRICE_TABLE} (model_id, low, high, currency, price_date, version_text, source_id)
                           VALUES (?, ?, ?, ?, ?, ?, ?)""",
                       (model_id, price['low'], price['high'], price['currency'], price['date'],
                        price['version_text'], sid)).lastrowid
    return 'stored', pid, source_state


# --- B2 writer: image_formats.yaml, mounts.yaml -> image_format, mounts, generations

FORMAT_COLUMNS = ('name', 'width_mm', 'height_mm', 'note')
# mount columns B2 fills (export field -> column); `producer` and `default_format` are references
MOUNT_FIELDS = (('name', 'name'), ('kind', 'kind'), ('flange_mm', 'flange_mm'), ('thread_size', 'thread_size'),
                ('from', 'from_year'), ('to', 'to_year'), ('note', 'note'))


def write_image_format(conn, rec):
    """Insert one image format (phase B2, decision OD); an existing key is not
    overwritten. Returns ('stored', id) | ('same', id) | ('conflict', [columns])."""
    key = rec['key']
    row = conn.execute('SELECT id, name, width_mm, height_mm, note FROM image_format WHERE source_key = ?',
                       (key,)).fetchone()
    vals = tuple(rec.get(c) for c in FORMAT_COLUMNS)
    if row is None:
        rid = conn.execute('INSERT INTO image_format (name, width_mm, height_mm, note, source_key) VALUES (?, ?, ?, ?, ?)',
                           vals + (key,)).lastrowid
        return 'stored', rid
    diff = [c for c, v in zip(FORMAT_COLUMNS, vals) if row[c] != v]
    return ('same', row['id']) if not diff else ('conflict', diff)


def camera_producer_of_company(conn, company_id):
    """(camera-producer role id, created): the company's role, the oldest when
    it has several; a role with empty years is created when it has none (B2: a
    mount's producer is a camera-producer role, SF)."""
    row = conn.execute('SELECT id FROM camera_producer WHERE company_id = ? ORDER BY id LIMIT 1',
                       (company_id,)).fetchone()
    if row is not None:
        return row[0], False
    rid = conn.execute('INSERT INTO camera_producer (company_id) VALUES (?)', (company_id,)).lastrowid
    return rid, True


def create_mount(conn, key, values):
    """A new mount (phase B2) with the given columns (name, kind, flange_mm,
    thread_size, from_year, to_year, note, producer_id, default_format_id)."""
    cols = list(values)
    return conn.execute(f'INSERT INTO camera_lens_mount ({", ".join(cols)}, source_key) '
                        f'VALUES ({", ".join("?" * len(cols))}, ?)',
                        tuple(values[c] for c in cols) + (key,)).lastrowid


def fill_mount(conn, rid, values):
    """Set columns of an existing mount (only the empty ones are passed in)."""
    if values:
        conn.execute(f'UPDATE camera_lens_mount SET {", ".join(c + " = ?" for c in values)} WHERE id = ?',
                     tuple(values.values()) + (rid,))


def create_generation(conn, mount_id, key, name, from_year, to_year, note):
    return conn.execute("""INSERT INTO camera_lens_mount_generation (mount_id, name, from_year, to_year, note, source_key)
                           VALUES (?, ?, ?, ?, ?, ?)""", (mount_id, name, from_year, to_year, note, key)).lastrowid


# --- B7 writer: lens_model.yaml -> model texts, names, model relations ------

# model columns B7 fills (export field -> column)
MODEL_TEXT_FIELDS = (('summary', 'summary'), ('description', 'description'), ('milestone_reason', 'milestone_reason'))
NOTE_SEPARATOR = ' · '
NAME_TABLE, RELATION_TABLE = 'camera_lens_model_name', 'camera_lens_model_relation'


def set_model_columns(conn, rid, values):
    """Set columns of an existing model (B7: only the ones passed in)."""
    if values:
        conn.execute(f'UPDATE camera_lens_model SET {", ".join(c + " = ?" for c in values)} WHERE id = ?',
                     tuple(values.values()) + (rid,))


def write_model_name(conn, model_id, n):
    """One entry of the model's name list (ND): stored unless the model has
    the same name with the same kind. Returns 'stored' | 'same'."""
    row = conn.execute(f'SELECT id FROM {NAME_TABLE} WHERE model_id = ? AND name = ? AND kind = ?',
                       (model_id, n['name'], n['kind'])).fetchone()
    if row is not None:
        return 'same'
    from_year, to_year, note = name_years(n)
    conn.execute(f'INSERT INTO {NAME_TABLE} (model_id, name, kind, from_year, to_year, note) VALUES (?, ?, ?, ?, ?, ?)',
                 (model_id, n['name'], n['kind'], from_year, to_year, note))
    return 'stored'


def write_model_relation(conn, from_id, kind, to_model_id, to_company_id, certainty, note):
    """One model relation (SG, WM, MV; L18.11): "from" is the copy, licensee,
    rebadge or successor, "to" the original model or only its company.
    Stored unless the same kind to the same target exists. Returns 'stored' | 'same'."""
    row = conn.execute(f"""SELECT id FROM {RELATION_TABLE} WHERE from_model_id = ? AND kind = ?
                           AND to_model_id IS ? AND to_company_id IS ?""",
                       (from_id, kind, to_model_id, to_company_id)).fetchone()
    if row is not None:
        return 'same'
    conn.execute(f"""INSERT INTO {RELATION_TABLE} (from_model_id, kind, to_model_id, to_company_id, certainty, note)
                     VALUES (?, ?, ?, ?, ?, ?)""", (from_id, kind, to_model_id, to_company_id, certainty, note))
    return 'stored'


# --- B6 writer: companies.yaml, brands.yaml, lens_model.yaml -> companies, relations, brands, builders

COMPANY_RELATION_TABLE, BRAND_TABLE, OWNERSHIP_TABLE, BUILDER_TABLE = (
    'company_relation', 'brand', 'brand_ownership', 'camera_lens_model_builder')
COMPANY_NOTE_LIMIT = 4000


def short_company_name(full):
    """The list name of a company: the export name without the parts in
    brackets (L16, as V0009 made the 323 makers' names)."""
    s = re.sub(r'\s*\([^)]*\)', '', full).strip()
    return s or full


def create_company(conn, key, full, founded, closed, names):
    """A new company (B6) with its name history (CompanyName rows); name = the
    short name, full_name = the export name. Returns its id."""
    cid = conn.execute("""INSERT INTO photo_equipment_company (name, full_name, founded_year, closed_year, source_key)
                          VALUES (?, ?, ?, ?, ?)""", (short_company_name(full), full, founded, closed, key)).lastrowid
    for n in names:
        conn.execute('INSERT INTO company_name (company_id, name, from_year, to_year) VALUES (?, ?, ?, ?)',
                     (cid, n['name'], n.get('from'), n.get('to')))
    return cid


def company_relation_exists(conn, company_id, other_id, kind, from_year):
    return conn.execute(f"""SELECT 1 FROM {COMPANY_RELATION_TABLE} WHERE company_id = ? AND other_company_id = ?
                            AND kind = ? AND from_year IS ?""", (company_id, other_id, kind, from_year)).fetchone() \
        is not None


def write_company_relation(conn, company_id, other_id, kind, from_year, to_year, certainty, note):
    """One company relation (MB, RK; L18.9): stored unless the same kind
    between the same two companies with the same start year exists.
    Returns 'stored' | 'same'."""
    if company_relation_exists(conn, company_id, other_id, kind, from_year):
        return 'same'
    conn.execute(f"""INSERT INTO {COMPANY_RELATION_TABLE} (company_id, other_company_id, kind, from_year, to_year,
                     certainty, note) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                 (company_id, other_id, kind, from_year, to_year, certainty, note))
    return 'stored'


# B6b: the direction of a company relation (export v2, `relation_direction`): the record holding a
# relation is the acting party; these kinds are directed, MERGER and PARTNER are not (L18.33, RD2).
DIRECTED_RELATION_KINDS = ('TAKEOVER', 'SPIN_OFF', 'CONTRACT', 'DISTRIBUTION', 'RENAME')


def place_company_relation(conn, company_id, other_id, kind, from_year, to_year, certainty, note, directed):
    """B6b: one relation of the export v2 with its direction. The same relation
    stored the same way round gets `directed`; stored the other way round
    (B6 kept the v1 holder, decision of the B6 note) it is turned round
    (company and other company swapped, id kept) and gets `directed`; else it
    is added. Returns (state, id): 'same' | 'direction set' | 'turned round' |
    'stored'."""
    row = conn.execute(f"""SELECT id, directed FROM {COMPANY_RELATION_TABLE} WHERE company_id = ?
                           AND other_company_id = ? AND kind = ? AND from_year IS ?""",
                       (company_id, other_id, kind, from_year)).fetchone()
    if row is not None:
        if bool(row[1]) == bool(directed):
            return 'same', row[0]
        conn.execute(f'UPDATE {COMPANY_RELATION_TABLE} SET directed = ? WHERE id = ?', (int(bool(directed)), row[0]))
        return 'direction set', row[0]
    row = conn.execute(f"""SELECT id FROM {COMPANY_RELATION_TABLE} WHERE company_id = ? AND other_company_id = ?
                           AND kind = ? AND from_year IS ?""", (other_id, company_id, kind, from_year)).fetchone()
    if row is not None:
        conn.execute(f"""UPDATE {COMPANY_RELATION_TABLE} SET company_id = ?, other_company_id = ?, directed = ?
                         WHERE id = ?""", (company_id, other_id, int(bool(directed)), row[0]))
        return 'turned round', row[0]
    rid = conn.execute(f"""INSERT INTO {COMPANY_RELATION_TABLE} (company_id, other_company_id, kind, from_year,
                           to_year, certainty, note, directed) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                       (company_id, other_id, kind, from_year, to_year, certainty, note,
                        int(bool(directed)))).lastrowid
    return 'stored', rid


def write_brand(conn, key, name, note=None):
    """(brand id, 'stored' | 'same' | 'conflict'); the note (export v2) only on a new brand."""
    row = conn.execute(f'SELECT id, name FROM {BRAND_TABLE} WHERE source_key = ?', (key,)).fetchone()
    if row is not None:
        return row[0], 'same' if row[1] == name else 'conflict'
    return conn.execute(f'INSERT INTO {BRAND_TABLE} (name, note, source_key) VALUES (?, ?, ?)',
                        (name, note, key)).lastrowid, 'stored'


def write_brand_ownership(conn, brand_id, company_id, kind, from_year, to_year, certainty, note):
    """One owner or licensee period of a brand (MB, PB). Returns 'stored' | 'same'."""
    if conn.execute(f"""SELECT 1 FROM {OWNERSHIP_TABLE} WHERE brand_id = ? AND company_id = ? AND kind = ?
                        AND from_year IS ?""", (brand_id, company_id, kind, from_year)).fetchone():
        return 'same'
    conn.execute(f"""INSERT INTO {OWNERSHIP_TABLE} (brand_id, company_id, kind, from_year, to_year, certainty, note)
                     VALUES (?, ?, ?, ?, ?, ?, ?)""", (brand_id, company_id, kind, from_year, to_year, certainty, note))
    return 'stored'


def model_builder_exists(conn, model_id, company_id, text, from_year):
    return conn.execute(f"""SELECT 1 FROM {BUILDER_TABLE} WHERE model_id = ? AND company_id IS ? AND text IS ?
                            AND from_year IS ?""", (model_id, company_id, text, from_year)).fetchone() is not None


def write_model_builder(conn, model_id, company_id, text, from_year, to_year, certainty, note):
    """Who really built a model when it is not its producer (PB, WM):
    a company, or only a text. Returns 'stored' | 'same'."""
    if model_builder_exists(conn, model_id, company_id, text, from_year):
        return 'same'
    conn.execute(f"""INSERT INTO {BUILDER_TABLE} (model_id, company_id, text, from_year, to_year, certainty, note)
                     VALUES (?, ?, ?, ?, ?, ?, ?)""", (model_id, company_id, text, from_year, to_year, certainty, note))
    return 'stored'


# --- B3 writer: lens.yaml -> versions, lenses, lens facts --------------------

VERSION_FACT_COLUMNS = ('weight_g', 'diameter_mm', 'length_mm', 'min_focus_m', 'max_magnification',
                        'aperture_blades', 'rounded_blades', 'smallest_aperture')
VERSION_COLUMNS = ('name', 'note') + DATING_COLUMNS + VERSION_FACT_COLUMNS + ('aperture_scale', 'hood_id')
LENS_COLUMNS = ('version_id', 'mount_id', 'generation_id', 'application_area', 'mount_certainty', 'focal_kind',
                'focal_min', 'focal_max', 'largest_aperture_wide', 'largest_aperture_tele', 'name_addition') \
    + DATING_COLUMNS + ('aperture_mechanism', 'focus_drive_id', 'stabilised', 'often_sold_as_kit')
# the value of a column on a row nobody has touched (the defaults of V0030 / V0043 / V0051)
COLUMN_DEFAULTS = {'from_circa': 0, 'to_ongoing': 0, 'dating_certainty': 'UNKNOWN',
                   'aperture_mechanism': 'UNKNOWN', 'often_sold_as_kit': 0}
LENS_KEY_INDEX = 'uk_camera_lens_key'

# B4: shutters (A4a, V0036; decisions SH, US, USP, SO)
SHUTTER_PRODUCER_TABLE, SHUTTER_TABLE, SHUTTER_SIZE_TABLE, SHUTTER_OPTION_TABLE = (
    'camera_lens_shutter_producer', 'camera_lens_shutter', 'camera_lens_shutter_size', 'camera_lens_shutter_option')
UNKNOWN_SHUTTER_SIZE = 'shutter:unknown:unknown'  # the shared size "unknown" of the shutter "unknown" (US)
FILTER_TABLE, VERSION_FILTER_TABLE, HOOD_TABLE, FOCUS_DRIVE_TABLE, LENS_NOTE_TABLE, PRICE_NEW_TABLE = (
    'filter_system', 'camera_lens_version_filter_system', 'lens_hood', 'focus_drive', 'camera_lens_note',
    'camera_lens_price')

PHASE_COLUMNS['B3'] = {'version': list(VERSION_COLUMNS),
                       'lens': [c for c in LENS_COLUMNS if c != 'version_id'] + ['version_id']}


def db_values(values):
    """Python values as SQLite stores them (booleans as 0 / 1)."""
    return {k: (int(v) if isinstance(v, bool) else v) for k, v in values.items()}


def row_differs(conn, table, rid, values):
    """The columns of the row whose stored value differs from `values`."""
    row = conn.execute(f'SELECT {", ".join(values)} FROM {table} WHERE id = ?', (rid,)).fetchone()
    vals = db_values(values)
    return [c for c in values if row[c] != vals[c]]


def update_row(conn, table, rid, values):
    if values:
        vals = db_values(values)
        conn.execute(f'UPDATE {table} SET {", ".join(c + " = ?" for c in vals)} WHERE id = ?',
                     tuple(vals.values()) + (rid,))


def insert_row(conn, table, values):
    vals = db_values(values)
    return conn.execute(f'INSERT INTO {table} ({", ".join(vals)}) VALUES ({", ".join("?" * len(vals))})',
                        tuple(vals.values())).lastrowid


def drop_lens_key_index(conn):
    """The unique lens key (version, mount, generation, focal, area; V0038) is
    dropped while B3 moves the lenses (a move can collide for a moment with a
    lens not moved yet) and created again by restore_lens_key_index, which
    fails on a real collision. Returns its stored SQL."""
    sql = conn.execute("SELECT sql FROM sqlite_master WHERE type = 'index' AND name = ?",
                       (LENS_KEY_INDEX,)).fetchone()
    if sql is None:
        raise RuntimeError(f'index {LENS_KEY_INDEX} not found')
    conn.execute(f'DROP INDEX {LENS_KEY_INDEX}')
    return sql[0]


def restore_lens_key_index(conn, sql):
    conn.execute(sql)


def get_or_create(conn, table, where, values=None):
    """The id of the row with the `where` columns (created with `values` when
    missing). Returns (id, created)."""
    cond = ' AND '.join(f'{c} IS ?' for c in where)
    row = conn.execute(f'SELECT id FROM {table} WHERE {cond}', tuple(where.values())).fetchone()
    if row is not None:
        return row[0], False
    v = dict(where)
    v.update(values or {})
    return insert_row(conn, table, v), True


def link_once(conn, table, values):
    """Insert the row unless one with the same values exists: 'stored' | 'same'."""
    _, created = get_or_create(conn, table, values)
    return 'stored' if created else 'same'


# --- B8 writer: construction_types.yaml, patents.yaml, constructions.yaml, lens_model.yaml -> construction
# types, patents, constructions with their features, patents and models (LS, SG, CT, PC, MP, NM, EG, XF P5, NH)

CTYPE_TABLE, FEATURE_TABLE, CONSTRUCTION_TABLE = (
    'camera_lens_construction_type', 'camera_lens_feature', 'camera_lens_construction')
CONSTRUCTION_FEATURE_TABLE, PATENT_TABLE, CONSTRUCTION_PATENT_TABLE, MODEL_CONSTRUCTION_TABLE = (
    'camera_lens_construction_feature', 'patent', 'camera_lens_construction_patent',
    'camera_lens_model_construction')
# the model columns NH moves onto the construction (dropped by V0058)
MODEL_COUNT_COLUMNS = ('element_count', 'group_count', 'elements_groups')
BARE_PREFIX = 'construction:bare:'
LIST_SEPARATOR = '; '


def construction_name(key):
    """The name of an imported construction: its design id, the key without
    `construction:` (decision CN, L18.33), e.g. `us4908639a`, `bare:summar-1930`."""
    return key[len('construction:'):] if key.startswith('construction:') else key


def design_text_kind(text):
    """NH: the old model design text is 'n/?' (65: "5/?" ...), 'unknown' (69:
    "unbekannt", "?", "None") or 'real' (93)."""
    t = (text or '').strip()
    if re.fullmatch(r'\d+/\?', t):
        return 'n/?'
    if t in ('unbekannt', '?', 'None', ''):
        return 'unknown'
    return 'real'


def type_ancestors(conn, type_id):
    """The ids of the type and of all its parents."""
    out = []
    while type_id is not None and type_id not in out:
        out.append(type_id)
        row = conn.execute(f'SELECT parent_id FROM {CTYPE_TABLE} WHERE id = ?', (type_id,)).fetchone()
        type_id = row[0] if row else None
    return out


def append_note(old, text, limit):
    """old + " · " + text, None when it would exceed the limit; old when text is in it already."""
    if not old:
        return text if len(text) <= limit else None
    if text in old:
        return old
    joined = old + NOTE_SEPARATOR + text
    return joined if len(joined) <= limit else None


# --- B9 writer: lenses.sqlite (knowhowAi patents DB) -> the lens setup of a construction: surfaces,
# aspheric coefficients, zoom positions and gaps, copied 1:1 by design id (LS; L18.10, L18.19 B9)

SURFACE_TABLE, ASPHERIC_TABLE, ZOOM_POSITION_TABLE, ZOOM_GAP_TABLE = (
    'camera_lens_surface', 'camera_lens_aspheric_coefficient', 'camera_lens_zoom_position', 'camera_lens_zoom_gap')
SETUP_TABLES = (SURFACE_TABLE, ASPHERIC_TABLE, ZOOM_POSITION_TABLE, ZOOM_GAP_TABLE)
# the setup source: the sha-pinned copy of knowhowAi _tools/patents/db/lenses.sqlite (as V0009 reads it)
SETUP_SHA256 = '876ece5ec3eb30e711231bc5b351361f5dec6587024988dbfd01220608660402'
SETUP_PART = 'lenses.sqlite design'


def read_setup(path, design_id):
    """The setup rows of one design in the source DB: (surfaces, coefficients, positions, gaps), each a
    list of tuples in the source order."""
    src = path if isinstance(path, sqlite3.Connection) else connect(path, readonly=True)
    q = lambda sql: [tuple(r) for r in src.execute(sql, (design_id,))]  # noqa: E731
    return (q('SELECT idx, r, d, nd, vd, sd, stop, mirror, k, extra FROM surface WHERE design_id = ? ORDER BY idx'),
            q('SELECT idx, power, value FROM asph_coef WHERE design_id = ? ORDER BY idx, power'),
            q('SELECT pos, f, bf, fno FROM zoom_position WHERE design_id = ? ORDER BY pos'),
            q('SELECT pos, surface_idx, d FROM zoom_gap WHERE design_id = ? ORDER BY pos, surface_idx'))


def write_setup(conn, construction_id, setup):
    """Insert the setup of one construction (1:1, LS). Returns the row counts per table."""
    surfaces, coefficients, positions, gaps = setup
    sid, pid = {}, {}
    for idx, r, d, nd, vd, sd, stop, mirror, k, extra in surfaces:
        sid[idx] = insert_row(conn, SURFACE_TABLE, {
            'construction_id': construction_id, 'surface_index': idx, 'radius': r, 'thickness': d, 'nd': nd,
            'vd': vd, 'semi_diameter': sd, 'stop': bool(stop), 'mirror': bool(mirror), 'conic': k, 'extra': extra})
    for idx, power, value in coefficients:
        insert_row(conn, ASPHERIC_TABLE, {'surface_id': sid[idx], 'power': power, 'coefficient': value})
    for pos, f, bf, fno in positions:
        pid[pos] = insert_row(conn, ZOOM_POSITION_TABLE, {
            'construction_id': construction_id, 'position': pos, 'focal': f, 'back_focus': bf, 'f_number': fno})
    for pos, sidx, d in gaps:
        insert_row(conn, ZOOM_GAP_TABLE, {'zoom_position_id': pid[pos], 'surface_index': sidx, 'distance': d})
    return {SURFACE_TABLE: len(surfaces), ASPHERIC_TABLE: len(coefficients), ZOOM_POSITION_TABLE: len(positions),
            ZOOM_GAP_TABLE: len(gaps)}


# --- B10 writer: lines.yaml -> lens lines with their members (LM, ML, LKD, XF P3; L18.11, L18.19 B10)

LINE_TABLE, LINE_MEMBER_TABLE = 'camera_lens_line', 'camera_lens_line_member'
