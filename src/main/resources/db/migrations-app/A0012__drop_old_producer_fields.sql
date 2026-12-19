-- V0012 The camera producer's own name and years leave (lens phase L3c,
-- 2026-12-14; lenses.md L3.4, L14 "expand, then contract"). Since V0011
-- every configuration row reads them from the company (company.name,
-- company.foundedYear, company.closedYear); the entity CameraProducer no
-- longer has the fields. Needs SQLite 3.35 or newer (DROP COLUMN).

ALTER TABLE camera_producer DROP COLUMN name;
ALTER TABLE camera_producer DROP COLUMN foundation_year;
ALTER TABLE camera_producer DROP COLUMN shutdown_year;
