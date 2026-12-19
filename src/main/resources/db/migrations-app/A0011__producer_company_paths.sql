-- V0011 Source names and company paths (lens phase L3b, 2026-12-14;
-- lenses.md L4, L6.2). The camera producer's name and years now come
-- from its company; the configuration reads them through `company.*`
-- (the old producer fields leave in L3c). Rows are found by code, never
-- by id. Templates stay null-safe: a producer saved without company, a
-- company without years, a mount without producer render without error.

-- 1. Mounts take their source names (found by source key)
UPDATE camera_lens_mount SET name = 'Nikon F' WHERE source_key = 'mount:nikon-f' AND name = 'F-Mount';
UPDATE camera_lens_mount SET name = 'Pentax K' WHERE source_key = 'mount:pentax-k' AND name = 'K-mount';

-- 2. Renderer templates
UPDATE app_config_object
SET code = '{{#company}}{{company.name}}{{#company.foundedYear}} ({{company.foundedYear}}-{{#company.closedYear}}{{company.closedYear}}{{/company.closedYear}}{{^company.closedYear}}Now{{/company.closedYear}}){{/company.foundedYear}}{{/company}}'
WHERE type_id = (SELECT id FROM app_config_type WHERE code = 'EntityRendererTemplate')
  AND parent_object_id IN (SELECT r.id FROM app_config_object r JOIN app_config_type rt ON rt.id = r.type_id
                           WHERE rt.code = 'EntityRenderer' AND r.code = 'cameraProducerName');

UPDATE app_config_object
SET code = '{{#company}}{{company.name}}{{/company}}'
WHERE type_id = (SELECT id FROM app_config_type WHERE code = 'EntityRendererTemplate')
  AND parent_object_id IN (SELECT r.id FROM app_config_object r JOIN app_config_type rt ON rt.id = r.type_id
                           WHERE rt.code = 'EntityRenderer' AND r.code = 'producerCaption');

UPDATE app_config_object
SET code = '{{name}}{{#producer.company}} ({{producer.company.name}}){{/producer.company}}'
WHERE type_id = (SELECT id FROM app_config_type WHERE code = 'EntityRendererTemplate')
  AND parent_object_id IN (SELECT r.id FROM app_config_object r JOIN app_config_type rt ON rt.id = r.type_id
                           WHERE rt.code = 'EntityRenderer' AND r.code = 'lensMountWithProducerCaption');

UPDATE app_config_object
SET code = '{{cameraLensMount.name}}{{#cameraLensMount.producer.company}} ({{cameraLensMount.producer.company.name}}){{/cameraLensMount.producer.company}}'
WHERE type_id = (SELECT id FROM app_config_type WHERE code = 'EntityRendererTemplate')
  AND parent_object_id IN (SELECT r.id FROM app_config_object r JOIN app_config_type rt ON rt.id = r.type_id
                           WHERE rt.code = 'EntityRenderer' AND r.code = 'mountMappingCaption');

-- 3. Search and sort fields of the producer renderers
UPDATE app_config_object
SET code = CASE code WHEN 'name' THEN 'company.name'
                     WHEN 'foundationYear' THEN 'company.foundedYear'
                     WHEN 'shutdownYear' THEN 'company.closedYear' END
WHERE code IN ('name', 'foundationYear', 'shutdownYear')
  AND type_id = (SELECT id FROM app_config_type WHERE code = 'EntityRendererSearchField')
  AND parent_object_id IN (SELECT r.id FROM app_config_object r JOIN app_config_type rt ON rt.id = r.type_id
                           WHERE rt.code = 'EntityRenderer' AND r.code IN ('cameraProducerName', 'producerCaption'));

UPDATE app_config_object
SET code = 'company.name'
WHERE code = 'name'
  AND type_id = (SELECT id FROM app_config_type WHERE code = 'EntityRendererSortFieldField')
  AND parent_object_id IN (SELECT s.id FROM app_config_object s
                           JOIN app_config_object r ON r.id = s.parent_object_id
                           JOIN app_config_type rt ON rt.id = r.type_id
                           WHERE rt.code = 'EntityRenderer' AND r.code IN ('cameraProducerName', 'producerCaption'));

-- 4. Provider sort field (allLensMountMappings) and the producer list's name column
UPDATE app_config_object
SET code = 'cameraProducer.company.name'
WHERE code = 'cameraProducer.name'
  AND type_id = (SELECT id FROM app_config_type WHERE code = 'SortFieldField');

UPDATE app_config_object
SET code = 'company.name'
WHERE code = 'name'
  AND type_id = (SELECT id FROM app_config_type WHERE code = 'TableColumnKey')
  AND parent_object_id IN (SELECT c.id FROM app_config_object c
                           JOIN app_config_object v ON v.id = c.parent_object_id
                           JOIN app_config_type vt ON vt.id = v.type_id
                           WHERE vt.code = 'ViewNode' AND v.code = 'cameraProducers');

-- 5. Companies: a provider and a renderer (searchable: 325 companies)
INSERT INTO app_config_object (code, enum_value, parent_object_id, type_id)
SELECT 'allCompanies', NULL, a.id, (SELECT id FROM app_config_type WHERE code = 'EntityProvider')
FROM app_config_object a JOIN app_config_type at ON at.id = a.type_id AND at.code = 'AppConfig'
WHERE a.code = 'default'
  AND NOT EXISTS (SELECT 1 FROM app_config_object x JOIN app_config_type xt ON xt.id = x.type_id
                  WHERE xt.code = 'EntityProvider' AND x.code = 'allCompanies');

INSERT INTO app_config_object (code, enum_value, parent_object_id, type_id)
SELECT 'PHOTO_EQUIPMENT_COMPANY', 'PHOTO_EQUIPMENT_COMPANY', p.id, (SELECT id FROM app_config_type WHERE code = 'EntityProviderEntityType')
FROM app_config_object p JOIN app_config_type pt ON pt.id = p.type_id AND pt.code = 'EntityProvider'
WHERE p.code = 'allCompanies'
  AND NOT EXISTS (SELECT 1 FROM app_config_object c WHERE c.parent_object_id = p.id
                  AND c.type_id = (SELECT id FROM app_config_type WHERE code = 'EntityProviderEntityType'));

INSERT INTO app_config_object (code, enum_value, parent_object_id, type_id)
SELECT 'companyName', NULL, a.id, (SELECT id FROM app_config_type WHERE code = 'EntityRenderer')
FROM app_config_object a JOIN app_config_type at ON at.id = a.type_id AND at.code = 'AppConfig'
WHERE a.code = 'default'
  AND NOT EXISTS (SELECT 1 FROM app_config_object x JOIN app_config_type xt ON xt.id = x.type_id
                  WHERE xt.code = 'EntityRenderer' AND x.code = 'companyName');

INSERT INTO app_config_object (code, enum_value, parent_object_id, type_id)
SELECT v.code, v.enum_value, r.id, (SELECT id FROM app_config_type WHERE code = v.type)
FROM app_config_object r JOIN app_config_type rt ON rt.id = r.type_id AND rt.code = 'EntityRenderer',
     (SELECT 'PHOTO_EQUIPMENT_COMPANY' AS code, 'PHOTO_EQUIPMENT_COMPANY' AS enum_value, 'EntityRendererEntityType' AS type
      UNION ALL SELECT '{{name}}', NULL, 'EntityRendererTemplate'
      UNION ALL SELECT 'name', NULL, 'EntityRendererSearchField'
      UNION ALL SELECT 'sortByName', NULL, 'EntityRendererSortField') v
WHERE r.code = 'companyName'
  AND NOT EXISTS (SELECT 1 FROM app_config_object c WHERE c.parent_object_id = r.id);

INSERT INTO app_config_object (code, enum_value, parent_object_id, type_id)
SELECT v.code, v.enum_value, s.id, (SELECT id FROM app_config_type WHERE code = v.type)
FROM app_config_object s
JOIN app_config_type st ON st.id = s.type_id AND st.code = 'EntityRendererSortField'
JOIN app_config_object r ON r.id = s.parent_object_id AND r.code = 'companyName',
     (SELECT 'name' AS code, NULL AS enum_value, 'EntityRendererSortFieldField' AS type
      UNION ALL SELECT 'ASC', 'ASC', 'EntityRendererSortFieldDirection') v
WHERE NOT EXISTS (SELECT 1 FROM app_config_object c WHERE c.parent_object_id = s.id);

-- 6. The producer form: the element "name" becomes the company select,
--    the year elements show the company's years read-only and follow it
UPDATE app_config_object SET code = 'company'
WHERE code = 'name'
  AND type_id = (SELECT id FROM app_config_type WHERE code = 'DataFormElement')
  AND parent_object_id IN (SELECT f.id FROM app_config_object f JOIN app_config_type ft ON ft.id = f.type_id
                           WHERE ft.code = 'DataForm' AND f.code = 'cameraProducer');

UPDATE app_config_object SET code = 'foundedYear'
WHERE code = 'foundationYear'
  AND type_id = (SELECT id FROM app_config_type WHERE code = 'DataFormElement')
  AND parent_object_id IN (SELECT f.id FROM app_config_object f JOIN app_config_type ft ON ft.id = f.type_id
                           WHERE ft.code = 'DataForm' AND f.code = 'cameraProducer');

UPDATE app_config_object SET code = 'closedYear'
WHERE code = 'shutdownYear'
  AND type_id = (SELECT id FROM app_config_type WHERE code = 'DataFormElement')
  AND parent_object_id IN (SELECT f.id FROM app_config_object f JOIN app_config_type ft ON ft.id = f.type_id
                           WHERE ft.code = 'DataForm' AND f.code = 'cameraProducer');

-- Element types, bindings and Editable of the three elements
UPDATE app_config_object
SET code = 'company_type', enum_value = 'ENTITY_SELECT'
WHERE type_id = (SELECT id FROM app_config_type WHERE code = 'DataFormElementType')
  AND parent_object_id IN (SELECT e.id FROM app_config_object e JOIN app_config_object f ON f.id = e.parent_object_id
                           JOIN app_config_type ft ON ft.id = f.type_id
                           WHERE ft.code = 'DataForm' AND f.code = 'cameraProducer' AND e.code = 'company');

UPDATE app_config_object
SET code = CASE code WHEN 'foundationYear_type' THEN 'foundedYear_type' ELSE 'closedYear_type' END,
    enum_value = 'INPUT_NUMBER'
WHERE type_id = (SELECT id FROM app_config_type WHERE code = 'DataFormElementType')
  AND parent_object_id IN (SELECT e.id FROM app_config_object e JOIN app_config_object f ON f.id = e.parent_object_id
                           JOIN app_config_type ft ON ft.id = f.type_id
                           WHERE ft.code = 'DataForm' AND f.code = 'cameraProducer' AND e.code IN ('foundedYear', 'closedYear'));

UPDATE app_config_object
SET code = CASE code WHEN 'name' THEN 'company'
                     WHEN 'foundationYear' THEN 'company.foundedYear'
                     WHEN 'shutdownYear' THEN 'company.closedYear' END
WHERE code IN ('name', 'foundationYear', 'shutdownYear')
  AND type_id = (SELECT id FROM app_config_type WHERE code = 'DataBinding')
  AND parent_object_id IN (SELECT e.id FROM app_config_object e JOIN app_config_object f ON f.id = e.parent_object_id
                           JOIN app_config_type ft ON ft.id = f.type_id
                           WHERE ft.code = 'DataForm' AND f.code = 'cameraProducer');

-- The years are read-only (as dotted bindings they would write through
-- and change the company); the company select stays editable
UPDATE app_config_object SET code = 'false'
WHERE type_id = (SELECT id FROM app_config_type WHERE code = 'Editable')
  AND parent_object_id IN (SELECT e.id FROM app_config_object e JOIN app_config_object f ON f.id = e.parent_object_id
                           JOIN app_config_type ft ON ft.id = f.type_id
                           WHERE ft.code = 'DataForm' AND f.code = 'cameraProducer' AND e.code IN ('foundedYear', 'closedYear'));

-- The company select: provider, renderer
INSERT INTO app_config_object (code, enum_value, parent_object_id, type_id)
SELECT v.code, NULL, e.id, (SELECT id FROM app_config_type WHERE code = v.type)
FROM app_config_object e JOIN app_config_object f ON f.id = e.parent_object_id
JOIN app_config_type ft ON ft.id = f.type_id AND ft.code = 'DataForm',
     (SELECT 'allCompanies' AS code, 'EntityProviderRef' AS type
      UNION ALL SELECT 'companyName', 'EntityRendererRef') v
WHERE f.code = 'cameraProducer' AND e.code = 'company'
  AND NOT EXISTS (SELECT 1 FROM app_config_object c WHERE c.parent_object_id = e.id
                  AND c.type_id = (SELECT id FROM app_config_type WHERE code = v.type));

-- The years follow the company select
INSERT INTO app_config_object (code, enum_value, parent_object_id, type_id)
SELECT 'company', NULL, e.id, (SELECT id FROM app_config_type WHERE code = 'ReloadOnChangeOf')
FROM app_config_object e JOIN app_config_object f ON f.id = e.parent_object_id
JOIN app_config_type ft ON ft.id = f.type_id AND ft.code = 'DataForm'
WHERE f.code = 'cameraProducer' AND e.code IN ('foundedYear', 'closedYear')
  AND NOT EXISTS (SELECT 1 FROM app_config_object c WHERE c.parent_object_id = e.id
                  AND c.type_id = (SELECT id FROM app_config_type WHERE code = 'ReloadOnChangeOf'));
