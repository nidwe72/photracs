"""Reading the knowhowAi export files (lenses.md L18.18; request R1, rule G1).

Each file is YAML with the header `export: <file name>`, `format_version: 1`,
`generated`, `makers` and the list `records`; a few files carry extra
top-level lists (`skipped`, `serial_tables`, `system_lines`, ...).
"""
import hashlib
import os
import re

import yaml

try:
    _Loader = yaml.CSafeLoader
except AttributeError:  # pragma: no cover - libyaml missing
    _Loader = yaml.SafeLoader

# The export files in the delivery order of the request (L18.18, KS).
FILES = [
    'mounts.yaml', 'image_formats.yaml', 'adapters.yaml',
    'lens_model_dating.yaml', 'lens.yaml', 'lens_model.yaml',
    'companies.yaml', 'brands.yaml',
    'constructions.yaml', 'construction_types.yaml', 'patents.yaml',
    'shutters.yaml', 'lines.yaml', 'sources.yaml', 'collection.yaml',
]
HEADER = ('export', 'format_version', 'generated', 'makers')
FORMAT_VERSION = 1

# Value lists of the request, section 5.1 (= photracs' enums where one exists).
CERTAINTY = ('SURE', 'PROBABLE', 'GUESSED', 'UNKNOWN')
LISTS = {
    'certainty': CERTAINTY,
    'model_kind': ('NORMAL', 'WIDE', 'TELE', 'ZOOM', 'MACRO', 'FISHEYE', 'MIRROR', 'CONVERTER', 'ENLARGER',
                   'SPECIAL', 'OTHER'),
    'application_area': ('CAMERA', 'ENLARGER', 'CINE', 'PROJECTION'),
    'focal_kind': ('UNIFOCAL', 'VARIOFOCAL', 'RANGE', 'UNKNOWN'),
    'mount_kind': ('BAYONET', 'THREAD', 'BARREL', 'SHUTTER', 'ATTACHMENT', 'FIXED', 'UNKNOWN', 'ADAPTER_SYSTEM'),
    'lens_note_kind': ('COATING', 'FINISH', 'EDITION'),
    'name_kind': ('ENGRAVED', 'CATALOGUE', 'REGIONAL', 'CODE', 'FORMER'),
    'model_relation': ('LICENSED', 'UNLICENSED_COPY', 'BRAND_ONLY', 'TAKEN_OVER', 'UNCLEAR', 'SUCCESSOR'),
    'company_relation': ('TAKEOVER', 'MERGER', 'RENAME', 'CONTRACT', 'DISTRIBUTION', 'SPIN_OFF', 'PARTNER'),
    'brand_ownership': ('OWNER', 'LICENCE'),
    'construction_link': ('OWN_DESIGN', 'TYPE_EXAMPLE'),
    'construction_feature': ('SYMMETRIC', 'AIR_SPACED', 'CEMENTED', 'CONVERTIBLE_SET', 'SOFT_FOCUS', 'ASPHERICAL',
                             'ED', 'INTERNAL_FOCUSING'),
    'line_kind': ('SERIES', 'SYSTEM', 'GROUP'),
    'source_kind': ('BOOK', 'ALMANAC', 'CATALOGUE', 'DEALER', 'EXHIBITION', 'WEBSITE', 'DATABASE', 'OWN_OBSERVATION'),
    'serial_method': ('TABLE', 'LINEAR'),
    'item_status': ('OWNED', 'WISHED', 'SOLD'),
}


class ExportError(Exception):
    """The file cannot be read as an export file (header, not a list ...)."""


def sha256(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def load_file(path):
    """The parsed file; raises ExportError when the G1 header is broken."""
    name = os.path.basename(path)
    with open(path, encoding='utf-8') as f:
        data = yaml.load(f, Loader=_Loader)
    if not isinstance(data, dict):
        raise ExportError(f'{name}: not a YAML mapping')
    missing = [h for h in HEADER if h not in data]
    if missing:
        raise ExportError(f'{name}: header without {", ".join(missing)}')
    if data['export'] != name:
        raise ExportError(f'{name}: header says export: {data["export"]}')
    if data['format_version'] != FORMAT_VERSION:
        raise ExportError(f'{name}: format_version {data["format_version"]}, expected {FORMAT_VERSION}')
    records = data.get('records')
    if not isinstance(records, list) or not all(isinstance(r, dict) for r in records):
        raise ExportError(f'{name}: records is not a list of mappings')
    return data


# knowhowAi `lens-prices/<maker>.yaml` (decision XF P6): read directly, there
# is no export file for used-market prices. Kept under this pseudo file name.
PRICES = 'lens-prices'


def load_prices(folder):
    """The used-market prices of knowhowAi `lens-prices/*.yaml` (phase B5;
    lenses.md L18.16, decision XF P6). Each file maps a model id (the model
    source key without `lens:`) to its price sources (today only
    `thelensdb`) with date, name, url, used_usd and variant. Returns the
    parsed data as one pseudo export file {'export', 'records'} with one
    record per model and price source (key `lens:<id>`, the source in
    `price_source`), and the `sha256sum` lines of the files read (the same
    text as the snapshot's SHA256SUMS)."""
    records, sums = [], []
    for name in sorted(os.listdir(folder)):
        if not name.endswith('.yaml'):
            continue
        path = os.path.join(folder, name)
        sums.append(f'{sha256(path)}  {name}\n')
        with open(path, encoding='utf-8') as f:
            data = yaml.load(f, Loader=_Loader)
        if data is None:
            continue
        if not isinstance(data, dict):
            raise ExportError(f'{PRICES}/{name}: not a YAML mapping')
        for model, sources in data.items():
            if not isinstance(sources, dict):
                raise ExportError(f'{PRICES}/{name}: {model}: not a mapping of price sources')
            for src, entry in sources.items():
                if not isinstance(entry, dict):
                    raise ExportError(f'{PRICES}/{name}: {model}.{src}: not a mapping')
                rec = {'key': f'lens:{model}', 'price_source': src}
                rec.update(entry)
                records.append(rec)
    return {'export': PRICES, 'records': records}, ''.join(sums)


def load_dir(folder):
    """{file name: parsed file} for every known export file in the folder, plus
    the list of unknown .yaml files (listed, never read)."""
    files, unknown = {}, []
    for name in sorted(os.listdir(folder)):
        if not name.endswith('.yaml'):
            continue
        if name in FILES:
            files[name] = load_file(os.path.join(folder, name))
        else:
            unknown.append(name)
    return files, unknown


# --- years (rule G9) -------------------------------------------------------

class YearError(ValueError):
    pass


def _year(v, what):
    if isinstance(v, bool) or not isinstance(v, int):
        raise YearError(f'{what}: {v!r} is not a year')
    return v


def parse_year(value, what, allow_ongoing=False):
    """G9 form -> (earliest, latest, circa, ongoing); None -> all empty."""
    if value is None:
        return None, None, False, False
    if value == 'ongoing':
        if not allow_ongoing:
            raise YearError(f'{what}: ongoing only in "to"')
        return None, None, False, True
    if isinstance(value, dict):
        extra = set(value) - {'earliest', 'latest', 'circa'}
        if extra:
            raise YearError(f'{what}: unknown keys {sorted(extra)}')
        e = _year(value.get('earliest'), what) if value.get('earliest') is not None else None
        l_ = _year(value.get('latest'), what) if value.get('latest') is not None else None
        if e is not None and l_ is not None and e > l_:
            raise YearError(f'{what}: earliest {e} after latest {l_}')
        circa = value.get('circa', False)
        if not isinstance(circa, bool):
            raise YearError(f'{what}: circa {circa!r} is not true/false')
        return e, l_, circa, False
    y = _year(value, what)
    return y, y, False, False


def parse_dating(rec, from_field='from', to_field='to'):
    """The eight dating fields of MDT (L18.12) from a record, checked by the
    photracs save rules: earliest <= latest, the earliest from year <= the
    latest to year, ongoing only without to years. Raises YearError."""
    fe, fl, fc, _ = parse_year(rec.get(from_field), from_field)
    te, tl, tc, ongoing = parse_year(rec.get(to_field), to_field, allow_ongoing=True)
    if tc:
        raise YearError(f'{to_field}: circa is only stored for "from"')
    if fe is not None and tl is not None and fe > tl:
        raise YearError(f'from {fe} after to {tl}')
    cert = rec.get('dating_certainty', 'UNKNOWN')
    if cert not in CERTAINTY:
        raise YearError(f'dating_certainty {cert!r} not in the certainty list')
    reason = rec.get('dating_reason')
    if reason is not None and len(reason) > 255:
        raise YearError(f'dating_reason longer than 255 characters ({len(reason)})')
    return {'from_earliest': fe, 'from_latest': fl, 'from_circa': fc,
            'to_earliest': te, 'to_latest': tl, 'to_ongoing': ongoing,
            'dating_certainty': cert, 'dating_reason': reason}


def name_years(n):
    """(from_year, to_year, note) of a name-list entry (B7, ND). A name's
    years are plain years; a `from` given as a range or circa (G9; 6 names of
    the full export) keeps its earliest year and says the rest in the note,
    e.g. "from c. 1976" or "from 1987–1989"."""
    fe, fl, fc, _ = parse_year(n.get('from'), 'name from')
    te, tl, tc, ongoing = parse_year(n.get('to'), 'name to')
    if te != tl or tc:
        raise YearError(f'name to {n.get("to")!r}: only a plain year is stored')
    note = None
    if fe is not None and (fe != fl or fc):
        span = str(fe) if fl in (None, fe) else f'{fe}–{fl}'
        note = f'from {"c. " if fc else ""}{span}'
    if fe is not None and te is not None and fe > te:
        raise YearError(f'from {fe} after to {te}')
    return fe, te, note


def relation_years(rel):
    """Years of a company relation (companies.yaml). The pilot wrote the
    start year as `from` (and `to` is the target maker); from the full run
    on the years are `from_year` / `to_year`. Both forms are accepted; a
    `to` that is not a maker key is a year (old form)."""
    start = rel.get('from_year', rel.get('from'))
    end = rel.get('to_year')
    if end is None and rel.get('to') is not None and not str(rel.get('to')).startswith('maker:'):
        end = rel.get('to')
    return start, end


def relation_target(rel):
    t = rel.get('to')
    return t if isinstance(t, str) and t.startswith('maker:') else rel.get('to_maker')


# --- B3: the value lists of decision RL (lenses.md L18.33) ------------------

# aperture mechanism (enum on the lens, default UNKNOWN): export text -> value
APERTURE_MECHANISMS = {
    'manual': 'MANUAL',
    'no aperture ring (camera-controlled)': 'CAMERA_CONTROLLED',
    'preset ring': 'PRESET',
    'automatic diaphragm': 'AUTOMATIC',
    'rotating disc stops': 'ROTATING_DISC',
    'electromagnetic diaphragm': 'ELECTROMAGNETIC',
    'waterhouse stops': 'WATERHOUSE',
    'iris in shutter': 'IN_SHUTTER',
}
APERTURE_MECHANISM_VALUES = ('MANUAL', 'CAMERA_CONTROLLED', 'PRESET', 'AUTOMATIC', 'ROTATING_DISC',
                             'ELECTROMAGNETIC', 'WATERHOUSE', 'IN_SHUTTER', 'UNKNOWN')
# focus drive (one FocusDrive row each): export text -> the row's name
FOCUS_DRIVES = {
    'manual helicoid': 'Manual helicoid',
    'screw drive': 'Screw drive from the body',
    'stepping motor': 'Stepping motor',
    'ultrasonic ring motor': 'Ultrasonic ring motor',
    'linear motor': 'Linear motor',
    'fixed focus': 'Fixed focus',
    'ultrasonic micro motor': 'Ultrasonic micro motor',
    'ring motor (AF-I core motor)': 'Coreless ring motor (AF-I)',
}
FILTER_KINDS = ('SCREW_IN', 'DROP_IN', 'REAR', 'SLIP_ON', 'FRONT', 'SERIES', 'BUILT_IN')
_FILTER_WORDS = {'screw-in': 'SCREW_IN', 'drop-in': 'DROP_IN', 'rear': 'REAR', 'slip-on': 'SLIP_ON',
                 'front': 'FRONT', 'series': 'SERIES', 'built-in': 'BUILT_IN'}
_FILTER_LABEL = {'SCREW_IN': 'Screw-in', 'DROP_IN': 'Drop-in', 'REAR': 'Rear', 'SLIP_ON': 'Slip-on',
                 'FRONT': 'Front', 'SERIES': 'Series', 'BUILT_IN': 'Built-in'}
FILTER_KIND_NOT_GIVEN = 'filter kind not given'
# aperture scale (AN): F_NUMBER, RELATIVE_EXPOSURE; any other old scale is a relative exposure scale whose
# text goes into the version note
APERTURE_SCALES = ('F_NUMBER', 'RELATIVE_EXPOSURE')
CONVERTER_FACTOR_MAX = 10  # a larger "factor" is the focal length the converter gives, not a factor


def _size(text):
    try:
        v = float(text)
    except ValueError:
        return None
    return int(v) if v == int(v) else v


def filter_name(kind, size):
    """The name of a FilterSystem row: "Screw-in 52 mm", "Series 7", "Drop-in"."""
    label = _FILTER_LABEL[kind]
    if size is None:
        return label
    s = f'{size:g}'
    return f'{label} {s}' if kind == 'SERIES' else f'{label} {s} mm'


def parse_filter(text):
    """One entry of a version's `filters` (decision RL): (kind, size, note) or
    None when it cannot be read (bayonet codes such as "E39", bare numbers):
    those go to the review list, never guessed. A bare size "52 mm" is a
    screw-in filter of that size with the note "filter kind not given"."""
    if not isinstance(text, str):
        return None
    t = text.strip()
    m = re.fullmatch(r'(\d+(?:\.\d+)?) mm', t)
    if m:
        return 'SCREW_IN', _size(m.group(1)), FILTER_KIND_NOT_GIVEN
    m = re.fullmatch(r'(screw-in|drop-in|rear|slip-on|front|series|built-in)(?: (\d+(?:\.\d+)?)(?: mm)?)?', t,
                     re.IGNORECASE)
    if not m:
        return None
    kind = _FILTER_WORDS[m.group(1).lower()]
    size = _size(m.group(2)) if m.group(2) else None
    if kind in ('SCREW_IN', 'SLIP_ON', 'FRONT', 'SERIES') and size is None:
        return None
    return kind, size, None


def version_dating(rec):
    """parse_dating for a version: a `to` given as circa (32 versions of the
    full export; MDT has no circa for "to") keeps its years, and the reason
    gets "End year c. <year>." (decided in B3). Returns (dating, to circa)."""
    to = rec.get('to')
    if isinstance(to, dict) and to.get('circa'):
        r = dict(rec)
        r['to'] = {k: v for k, v in to.items() if k != 'circa'}
        d = parse_dating(r)
        year = d['to_earliest'] if d['to_earliest'] == d['to_latest'] else f'{d["to_earliest"]}–{d["to_latest"]}'
        extra = f'End year c. {year}.'
        d['dating_reason'] = f'{d["dating_reason"]} {extra}' if d['dating_reason'] else extra
        if len(d['dating_reason']) > 255:
            raise YearError('dating_reason with the circa end year longer than 255 characters')
        return d, True
    return parse_dating(rec), False
