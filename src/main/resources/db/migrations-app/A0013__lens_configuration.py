#!/usr/bin/env python3
"""V0013 Lens configuration: companies and lens models (lens phase L4a,
2026-12-14; lenses.md L6.1, L13, L16).

  python3 V0013__lens_configuration.py <db> [--dry-run]

Adds, with existing framework concepts only:

- views `lensModels` (fixed id 22) and `companies` (fixed id 35), so the
  view tree (ordered by id) shows them before `cameraProducers` (48); the
  `lenses` view (id 21) follows in phase L4b;
- providers and null-safe renderers with search fields for companies,
  lens producers, lens models and lenses;
- forms `companyForm` (GRIDs of names, camera roles and lens roles,
  parentReference `company`), `companyNameForm`, `lensProducerForm`,
  `lensModelForm` (GRID of its lenses, parentReference `model`, row form
  `lensForm`) and `lensForm`, each with a label;
- an `Editable` row for every new form element.

Rows are found by (parent, type, code), never by id, except the two view
nodes, whose ids fix their place in the tree. A real run is refused when
the ledger already holds V0013; the script writes its ledger row in the
same transaction (tools/apply-migrations.sh runs it).

Enum fields (`kind`, `mountCertainty`) are shown read-only: a SELECT gets
no options from an enum binding in the framework (open point of L4a).
"""
import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timezone

VERSION = 'V0013'
NAME = 'lens_configuration'


class Stop(Exception):
    pass


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        h.update(f.read())
    return h.hexdigest()


# --- building blocks (type code, code, enum value, children) ---------------

def N(type_code, code, enum=None, *children, id=None):
    return {'type': type_code, 'code': code, 'enum': enum, 'children': list(children), 'id': id}


def sort_field(code, field, direction='ASC'):
    return N('SortField', code, None, N('SortFieldField', field), N('SortDirection', direction, direction))


def provider(code, entity, *sorts):
    return N('EntityProvider', code, None, N('EntityProviderEntityType', entity, entity), *sorts)


def renderer(code, entity, template, search=(), sorts=()):
    children = [N('EntityRendererEntityType', entity, entity), N('EntityRendererTemplate', template)]
    children += [N('EntityRendererSearchField', s) for s in search]
    for i, (field, direction) in enumerate(sorts):
        children.append(N('EntityRendererSortField', f'sortBy{i + 1}', None,
                          N('EntityRendererSortFieldField', field),
                          N('EntityRendererSortFieldDirection', direction, direction)))
    return N('EntityRenderer', code, None, *children)


def element(code, kind, binding=None, editable=True, mandatory=False, provider_ref=None,
            renderer_ref=None, reload_of=None):
    children = [N('DataFormElementType', f'{code}_type', kind)]
    if binding:
        children.append(N('DataBinding', binding))
    if provider_ref:
        children.append(N('EntityProviderRef', provider_ref))
    if renderer_ref:
        children.append(N('EntityRendererRef', renderer_ref))
    if reload_of:
        children.append(N('ReloadOnChangeOf', reload_of))
    if mandatory:
        children.append(N('Mandatory', 'true'))
    children.append(N('Editable', 'true' if editable else 'false'))
    return N('DataFormElement', code, None, *children)


def grid(code, provider_ref, parent_reference, row_form, *columns):
    cols = []
    for col_code, key, header, *rest in columns:
        c = [N('GridTableColumnKey', key), N('GridTableColumnHeader', header)]
        if rest:
            c.append(N('GridTableColumnRendererRef', rest[0]))
        cols.append(N('GridTableColumn', col_code, None, *c))
    return N('DataFormElement', code, None,
             N('DataFormElementType', 'GRID', 'GRID'),
             N('EntityProviderRef', provider_ref),
             *cols,
             N('Editable', 'true'),
             N('ParentReference', parent_reference),
             N('GridDataFormRef', row_form))


def form(code, entity, label, *elements):
    return N('DataForm', code, None, N('DataFormEntityType', f'{code}_entity', entity), *elements,
             N('DataFormLabel', label))


def view(id, code, label, provider_ref, form_ref, *columns):
    cols = []
    for col_code, key, header, *rest in columns:
        c = [N('TableColumnKey', key), N('TableColumnHeader', header)]
        if rest:
            c.append(N('TableColumnRendererRef', rest[0]))
        cols.append(N('TableColumn', col_code, None, *c))
    return N('ViewNode', code, None,
             N('ViewNodeType', f'{code}_type', 'ENTITY_LIST'),
             N('ViewNodeLabel', label),
             N('ViewNodeProviderRef', provider_ref),
             N('ViewNodeDataFormRef', form_ref),
             *cols, id=id)


# --- the configuration -----------------------------------------------------

CONFIG = [
    # providers (allCompanies exists since V0011)
    provider('companiesByName', 'PHOTO_EQUIPMENT_COMPANY', sort_field('sortByName', 'name')),
    provider('namesOfCompany', 'COMPANY_NAME', sort_field('sortByFrom', 'fromYear'), sort_field('sortByName', 'name')),
    provider('cameraRolesOfCompany', 'CAMERA_PRODUCER', sort_field('sortByFrom', 'fromYear')),
    provider('lensRolesOfCompany', 'CAMERA_LENS_PRODUCER', sort_field('sortByFrom', 'fromYear')),
    provider('allLensProducers', 'CAMERA_LENS_PRODUCER'),
    provider('lensModelsByProducer', 'CAMERA_LENS_MODEL',
             sort_field('sortByProducer', 'producer.company.name'), sort_field('sortByName', 'name')),
    provider('allLensModels', 'CAMERA_LENS_MODEL'),
    provider('lensesOfModel', 'CAMERA_LENS', sort_field('sortByMount', 'mount.name')),

    # renderers: every optional reference inside a section (null-safe)
    renderer('lensProducerName', 'CAMERA_LENS_PRODUCER', '{{#company}}{{company.name}}{{/company}}',
             search=['company.name'], sorts=[('company.name', 'ASC')]),
    renderer('lensModelCaption', 'CAMERA_LENS_MODEL', '{{name}}{{#year}} ({{year}}){{/year}}',
             search=['name', 'producer.company.name'], sorts=[('name', 'ASC'), ('year', 'ASC')]),
    renderer('lensCaption', 'CAMERA_LENS',
             '{{#model}}{{model.name}}{{/model}}{{#mount}} ({{mount.name}}){{/mount}}',
             search=['model.name', 'mount.name'], sorts=[('model.name', 'ASC'), ('mount.name', 'ASC')]),

    # forms
    form('companyForm', 'PHOTO_EQUIPMENT_COMPANY', 'Company',
         element('name', 'INPUT_STRING', 'name', mandatory=True),
         element('fullName', 'INPUT_STRING', 'fullName'),
         element('foundedYear', 'INPUT_NUMBER', 'foundedYear'),
         element('closedYear', 'INPUT_NUMBER', 'closedYear'),
         grid('names', 'namesOfCompany', 'company', 'companyNameForm',
              ('col_name', 'name', 'Name'), ('col_from', 'fromYear', 'From'), ('col_to', 'toYear', 'To')),
         grid('cameraRoles', 'cameraRolesOfCompany', 'company', 'cameraProducer',
              ('col_from', 'fromYear', 'Cameras from'), ('col_to', 'toYear', 'To')),
         grid('lensRoles', 'lensRolesOfCompany', 'company', 'lensProducerForm',
              ('col_from', 'fromYear', 'Lenses from'), ('col_to', 'toYear', 'To'))),
    form('companyNameForm', 'COMPANY_NAME', 'Company Name',
         element('company', 'ENTITY_SELECT', 'company', mandatory=True,
                 provider_ref='allCompanies', renderer_ref='companyName'),
         element('name', 'INPUT_STRING', 'name', mandatory=True),
         element('fromYear', 'INPUT_NUMBER', 'fromYear'),
         element('toYear', 'INPUT_NUMBER', 'toYear')),
    form('lensProducerForm', 'CAMERA_LENS_PRODUCER', 'Lens Producer',
         element('company', 'ENTITY_SELECT', 'company', mandatory=True,
                 provider_ref='allCompanies', renderer_ref='companyName'),
         element('fromYear', 'INPUT_NUMBER', 'fromYear'),
         element('toYear', 'INPUT_NUMBER', 'toYear')),
    form('lensForm', 'CAMERA_LENS', 'Lens',
         element('model', 'ENTITY_SELECT', 'model', mandatory=True,
                 provider_ref='allLensModels', renderer_ref='lensModelCaption'),
         element('mount', 'ENTITY_SELECT', 'mount',
                 provider_ref='allCameraLensMounts', renderer_ref='lensMountWithProducerCaption'),
         element('fromYear', 'INPUT_NUMBER', 'fromYear'),
         element('toYear', 'INPUT_NUMBER', 'toYear'),
         element('mountCertainty', 'INPUT_STRING', 'mountCertainty', editable=False)),
    form('lensModelForm', 'CAMERA_LENS_MODEL', 'Lens Model',
         element('producer', 'ENTITY_SELECT', 'producer', mandatory=True,
                 provider_ref='allLensProducers', renderer_ref='lensProducerName'),
         element('name', 'INPUT_STRING', 'name', mandatory=True),
         element('focal', 'INPUT_STRING', 'focal'),
         element('aperture', 'INPUT_STRING', 'aperture'),
         element('kind', 'INPUT_STRING', 'kind', editable=False),
         element('year', 'INPUT_NUMBER', 'year'),
         element('yearTo', 'INPUT_NUMBER', 'yearTo'),
         element('elementsGroups', 'INPUT_STRING', 'elementsGroups'),
         element('milestone', 'CHECKBOX', 'milestone'),
         element('doubtful', 'CHECKBOX', 'doubtful'),
         grid('lenses', 'lensesOfModel', 'model', 'lensForm',
              ('col_mount', 'mount', 'Mount', 'lensMountCaption'), ('col_from', 'fromYear', 'From'),
              ('col_to', 'toYear', 'To'), ('col_certainty', 'mountCertainty', 'Certainty'))),

    # views: fixed ids place them in the tree before cameraProducers (48)
    view(22, 'lensModels', 'Lens Models', 'lensModelsByProducer', 'lensModelForm',
         ('col_producer', 'producer.company.name', 'Producer'), ('col_name', 'name', 'Lens'),
         ('col_focal', 'focal', 'Focal length'), ('col_aperture', 'aperture', 'Aperture'),
         ('col_kind', 'kind', 'Kind'), ('col_year', 'year', 'Year'), ('col_doubtful', 'doubtful', 'Doubtful')),
    view(35, 'companies', 'Companies', 'companiesByName', 'companyForm',
         ('col_name', 'name', 'Name'), ('col_founded', 'foundedYear', 'Founded'),
         ('col_closed', 'closedYear', 'Closed')),
]


class Migration:
    def __init__(self, conn):
        self.conn = conn
        self.types = dict(conn.execute('SELECT code, id FROM app_config_type'))
        self.added = 0

    def type_id(self, code):
        if code not in self.types:
            raise Stop(f'unknown config type {code}')
        return self.types[code]

    def ensure(self, parent_id, n):
        t = self.type_id(n['type'])
        row = self.conn.execute(
            'SELECT id FROM app_config_object WHERE parent_object_id = ? AND type_id = ? AND code = ?',
            (parent_id, t, n['code'])).fetchone()
        if row:
            node_id = row[0]
        else:
            if n['id'] is not None:
                taken = self.conn.execute('SELECT code FROM app_config_object WHERE id = ?', (n['id'],)).fetchone()
                if taken:
                    raise Stop(f'id {n["id"]} for {n["code"]} is taken by {taken[0]}')
                self.conn.execute(
                    'INSERT INTO app_config_object (id, code, enum_value, parent_object_id, type_id) VALUES (?, ?, ?, ?, ?)',
                    (n['id'], n['code'], n['enum'], parent_id, t))
                node_id = n['id']
            else:
                node_id = self.conn.execute(
                    'INSERT INTO app_config_object (code, enum_value, parent_object_id, type_id) VALUES (?, ?, ?, ?)',
                    (n['code'], n['enum'], parent_id, t)).lastrowid
            self.added += 1
        for c in n['children']:
            self.ensure(node_id, c)

    def run(self):
        root = self.conn.execute(
            "SELECT o.id FROM app_config_object o JOIN app_config_type t ON t.id = o.type_id "
            "WHERE t.code = 'AppConfig' AND o.code = 'default'").fetchone()
        if not root:
            raise Stop('no AppConfig "default"')
        for n in CONFIG:
            self.ensure(root[0], n)
        missing = self.conn.execute(
            "SELECT count(*) FROM app_config_object e JOIN app_config_type et ON et.id = e.type_id "
            "WHERE et.code = 'DataFormElement' AND e.id < 100000 AND NOT EXISTS ("
            "  SELECT 1 FROM app_config_object c JOIN app_config_type ct ON ct.id = c.type_id "
            "  WHERE c.parent_object_id = e.id AND ct.code = 'Editable')").fetchone()[0]
        if missing:
            raise Stop(f'{missing} form element(s) without an Editable row')


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    db, dry = argv[1], '--dry-run' in argv[2:]
    conn = sqlite3.connect(db, isolation_level=None)
    in_ledger = conn.execute("SELECT count(*) FROM sqlite_master WHERE name = 'db_migration'").fetchone()[0] \
        and conn.execute('SELECT 1 FROM db_migration WHERE version = ?', (VERSION,)).fetchone()
    if in_ledger and not dry:
        raise Stop(f'{VERSION} is already in the ledger of {db}')
    mig = Migration(conn)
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
    print(f'{"DRY RUN (nothing written)" if dry else "applied"}: {db}: {mig.added} configuration rows added')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv))
    except Stop as e:
        print(f'{VERSION}: {e}', file=sys.stderr)
        sys.exit(2)
