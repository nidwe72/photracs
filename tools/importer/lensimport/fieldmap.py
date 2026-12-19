"""Field -> phase (decision IA, round 119; lenses.md L18.32): an area is a
phase. Every field of every export file is imported by exactly one phase;
a phase imports only its own fields, from whatever file holds them.

Besides the phases B0 ... B13 a field can be:
  KEY       the record key: used for matching by every phase, not a field
  REVIEW    `conflicts` (G6): the exporter's own conflicts, put on the review
            list of the phase that owns the field named in each entry
  SNAPSHOT  kept only in the export snapshot in git (evidence without a
            field in photracs, e.g. `unknown`, `check_status`)

A field missing from this map is listed on the review list ("field with no
phase") and imported by nobody until the map is extended.
"""

KEY, REVIEW, SNAPSHOT = 'KEY', 'REVIEW', 'SNAPSHOT'
PHASES = ('B0', 'B1', 'B2', 'B3', 'B4', 'B5', 'B6', 'B7', 'B8', 'B9', 'B10', 'B11', 'B12', 'B13')

# Meta fields of the request (G4 - G6) on any record level.
_META = {'key': KEY, 'sources': 'B12', 'claims': 'B12', 'conflicts': REVIEW, 'unknown': SNAPSHOT}


def _level(phase, *fields, **special):
    """All named fields and the record certainty to `phase`, plus the meta fields."""
    m = dict(_META)
    m['certainty'] = phase
    for f in fields:
        m[f] = phase
    m.update(special)
    return m


# (file, level) -> {field: phase}. Level 'record' is a record of `records`;
# the other levels are the entries of a nested list of a record.
FIELDS = {
    ('sources.yaml', 'record'): _level('B0', 'title', 'author', 'link', 'kind', sources=SNAPSHOT),

    ('lens_model_dating.yaml', 'record'): _level(
        'B1', 'from', 'to', 'dating_reason', 'dating_certainty', 'new', 'split_from', 'name', 'producer', 'kind'),

    ('lens_model.yaml', 'record'): _level(
        'B7', 'name', 'kind', 'summary', 'description', 'note', 'names', 'relations', 'milestone',
        'milestone_reason',
        producer='B6', brand='B6', builders='B6',
        format='B2', image_circle_mm='B2',
        converter_factor='B3', model_wide='B3',
        construction_type='B8', refuted_constructions='B8'),

    ('lens.yaml', 'record'): _level(
        'B3', 'model', 'name', 'from', 'to', 'dating_reason', 'dating_certainty', 'order_codes', 'filters', 'hood',
        'weight_g', 'diameter_mm', 'length_mm', 'min_focus_m', 'max_magnification', 'aperture_blades',
        'rounded_blades', 'smallest_aperture', 'aperture_scale', 'prices_new', 'note', 'replaces', 'split_from',
        lenses=KEY),
    ('lens.yaml', 'lenses'): _level(
        'B3', 'replaces', 'mount', 'generation', 'application_area', 'mount_certainty', 'from', 'to', 'focal_kind',
        'focal_min', 'focal_max', 'focal_list', 'largest_aperture_wide', 'largest_aperture_tele', 'name_addition',
        'aperture_mechanism', 'focus_drive', 'stabilised', 'often_sold_as_kit', 'notes',
        shutter_options='B4'),

    ('mounts.yaml', 'record'): _level(
        'B2', 'name', 'kind', 'producer', 'flange_mm', 'thread_size', 'from', 'to', 'default_format', 'note',
        generations=KEY),
    ('mounts.yaml', 'generations'): _level('B2', 'name', 'from', 'to', 'note'),
    ('image_formats.yaml', 'record'): _level('B2', 'name', 'width_mm', 'height_mm', 'note'),
    ('adapters.yaml', 'record'): _level('B2', 'name', 'system', 'mount', 'from', 'to', 'note'),

    ('companies.yaml', 'record'): _level('B6', 'name', 'names', 'from', 'to', 'new', 'relations', 'notes', 'note'),
    ('brands.yaml', 'record'): _level('B6', 'name', 'ownerships', 'note'),

    ('constructions.yaml', 'record'): _level(
        'B8', 'element_count', 'group_count', 'type', 'type_certainty', 'features', 'designer', 'patents', 'models',
        'note', check_status=SNAPSHOT, merged_design_ids=SNAPSHOT),
    ('construction_types.yaml', 'record'): _level('B8', 'name', 'parent', 'from'),
    ('patents.yaml', 'record'): _level(
        'B8', 'country', 'number', 'kind_code', 'raw_number', 'assignee', 'inventor', 'filed', 'granted', 'link',
        'note'),

    ('shutters.yaml', 'record'): _level('B4', 'name', 'producer', 'from', 'to', 'note', sizes=KEY),
    ('shutters.yaml', 'sizes'): _level('B4', 'size', 'cell_thread'),

    ('lines.yaml', 'record'): _level('B10', 'name', 'producer', 'kind', 'parent', 'from', 'to', 'note', 'members'),

    # not an export file: knowhowAi lens-prices/*.yaml, read directly (XF P6)
    ('lens-prices', 'record'): _level('B5', 'price_source', 'date', 'name', 'url', 'used_usd', 'variant'),

    ('collection.yaml', 'record'): _level(
        'B13', 'status', 'lens', 'camera', 'model', 'serial', 'engraving', 'condition', 'built', 'built_certainty',
        'built_sources', 'shutter', 'fitted_with', 'wish_reason', 'note'),
}

# Fields named only in the exporter's `conflicts` entries (G6), not as a
# record field: (file, field) -> the phase whose review list gets them. The
# model's element and group counts are B8's (bare constructions, EG); before
# B7 they fell back to the file's main phase B7.
CONFLICT_FIELDS = {
    ('lens_model.yaml', 'element_count'): 'B8',
    ('lens_model.yaml', 'group_count'): 'B8',
}

# Extra top-level lists: (file, list) -> phase that reads them.
TOP_LISTS = {
    ('collection.yaml', 'serial_tables'): 'B13',
    ('lines.yaml', 'system_lines'): 'B10',
    ('construction_types.yaml', 'bauart_lines'): 'B8',
    ('constructions.yaml', 'refuted_links'): 'B8',
    ('companies.yaml', 'relation_direction'): 'B6',  # export v2 (B6b): the holder of a relation acts
}
# Every file may carry `skipped`: the exporter's list of left-out source
# records; it goes on the review list of the file's main phase.

NESTED = {('lens.yaml', 'lenses'), ('mounts.yaml', 'generations'), ('shutters.yaml', 'sizes')}


def main_phase(file):
    """The phase that owns a file's records (its record certainty)."""
    return FIELDS[(file, 'record')]['certainty']


def phase_of(file, level, field):
    """The phase of a field, or None when the map does not know it."""
    return FIELDS.get((file, level), {}).get(field)


def fields_of_phase(file, level, phase):
    return sorted(f for f, p in FIELDS.get((file, level), {}).items() if p == phase)


def phases_of_file(file):
    out = set()
    for (f, _), m in FIELDS.items():
        if f == file:
            out |= {p for p in m.values() if p in PHASES}
    for (f, _), p in TOP_LISTS.items():
        if f == file:
            out.add(p)
    return sorted(out, key=PHASES.index)


def check_map():
    """Every phase value is a phase or a marker; every file has a record level."""
    bad = []
    for (f, level), m in FIELDS.items():
        for field, p in m.items():
            if p not in PHASES and p not in (KEY, REVIEW, SNAPSHOT):
                bad.append(f'{f} {level}.{field}: {p}')
    for (f, level) in NESTED:
        if (f, level) not in FIELDS:
            bad.append(f'{f}: nested level {level} without a map')
    return bad
