-- V0008 Mount renderers ready for mounts without producer (lens phase L2,
-- step 0, 2026-12-14; lenses.md L16, review 4 finding 1). The lens data
-- (V0009) adds 125 mounts without producer: the templates must not
-- render "Barrel ()" and the mount select (129 mounts, above the F9
-- threshold of 50) needs a search field. Rows found by code. Idempotent.

-- lensMountWithProducerCaption: the producer only when there is one
UPDATE app_config_object
SET code = '{{name}}{{#producer}} ({{producer.name}}){{/producer}}'
WHERE code = '{{name}} ({{producer.name}})'
  AND type_id = (SELECT id FROM app_config_type WHERE code = 'EntityRendererTemplate')
  AND parent_object_id IN (SELECT r.id FROM app_config_object r
                           JOIN app_config_type rt ON rt.id = r.type_id AND rt.code = 'EntityRenderer'
                           WHERE r.code = 'lensMountWithProducerCaption');

-- mountMappingCaption: the same for the mapping's mount
UPDATE app_config_object
SET code = '{{cameraLensMount.name}}{{#cameraLensMount.producer}} ({{cameraLensMount.producer.name}}){{/cameraLensMount.producer}}'
WHERE code = '{{cameraLensMount.name}} ({{cameraLensMount.producer.name}})'
  AND type_id = (SELECT id FROM app_config_type WHERE code = 'EntityRendererTemplate')
  AND parent_object_id IN (SELECT r.id FROM app_config_object r
                           JOIN app_config_type rt ON rt.id = r.type_id AND rt.code = 'EntityRenderer'
                           WHERE r.code = 'mountMappingCaption');

-- lensMountWithProducerCaption: search by mount name
INSERT INTO app_config_object (code, enum_value, parent_object_id, type_id)
SELECT 'name', NULL, r.id, (SELECT id FROM app_config_type WHERE code = 'EntityRendererSearchField')
FROM app_config_object r
JOIN app_config_type rt ON rt.id = r.type_id AND rt.code = 'EntityRenderer'
WHERE r.code = 'lensMountWithProducerCaption'
  AND NOT EXISTS (SELECT 1 FROM app_config_object s
                  JOIN app_config_type st ON st.id = s.type_id AND st.code = 'EntityRendererSearchField'
                  WHERE s.parent_object_id = r.id AND s.code = 'name');
