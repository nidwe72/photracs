-- V0010 The views Nikon, Minolta and Chinon Cameras filter on the
-- producer's id instead of its name (lens phase L3a, 2026-12-14;
-- lenses.md L14). The producer names move to the company in L3b/L3c, so
-- a filter on producer.name would break. Rows are found by code: the
-- providers nikonCameras, minoltaCameras, chinonCameras and their
-- comparison nodes isNikon, isMinolta, isChinon; the producer id is
-- looked up by the old name, which still exists here. Idempotent.

-- The value first: it is found through the field that still says producer.name
UPDATE app_config_object
SET code = (SELECT CAST(p.id AS TEXT) FROM camera_producer p WHERE p.name = app_config_object.code)
WHERE type_id = (SELECT id FROM app_config_type WHERE code = 'FilterValue')
  AND code IN ('Nikon', 'Minolta', 'Chinon')
  AND parent_object_id IN (
      SELECT n.id FROM app_config_object n
      JOIN app_config_type nt ON nt.id = n.type_id AND nt.code = 'FilterNode'
      JOIN app_config_object f ON f.parent_object_id = n.id AND f.code = 'producer.name'
      JOIN app_config_type ft ON ft.id = f.type_id AND ft.code = 'FilterField'
      JOIN app_config_object g ON g.id = n.parent_object_id
      JOIN app_config_object prov ON prov.id = g.parent_object_id
      JOIN app_config_type pt ON pt.id = prov.type_id AND pt.code = 'EntityProvider'
      WHERE n.code IN ('isNikon', 'isMinolta', 'isChinon')
        AND prov.code IN ('nikonCameras', 'minoltaCameras', 'chinonCameras'))
  AND EXISTS (SELECT 1 FROM camera_producer p WHERE p.name = app_config_object.code);

UPDATE app_config_object
SET code = 'producer.id'
WHERE code = 'producer.name'
  AND type_id = (SELECT id FROM app_config_type WHERE code = 'FilterField')
  AND parent_object_id IN (
      SELECT n.id FROM app_config_object n
      JOIN app_config_type nt ON nt.id = n.type_id AND nt.code = 'FilterNode'
      JOIN app_config_object g ON g.id = n.parent_object_id
      JOIN app_config_object prov ON prov.id = g.parent_object_id
      JOIN app_config_type pt ON pt.id = prov.type_id AND pt.code = 'EntityProvider'
      WHERE n.code IN ('isNikon', 'isMinolta', 'isChinon')
        AND prov.code IN ('nikonCameras', 'minoltaCameras', 'chinonCameras'));
