-- V0007 Lens schema (lens phase L1 "expand", 2026-12-14; lenses.md L3, L14).
-- Tables and columns as Hibernate exports them for the entities in
-- sciens.cyrodracs.camera (jakarta.persistence.schema-generation, SQLite
-- dialect), so ddl-auto=update finds nothing to add. Ids are declared
-- "integer" like the existing tables (SQLite row id). The old producer
-- fields stay until L3c (expand, then contract). Not repeatable by itself:
-- the ledger runs it once per database.

-- New tables
create table photo_equipment_company (id integer, closed_year integer, founded_year integer, full_name varchar(255), name varchar(255), source_key varchar(255), primary key (id));
create table company_name (id integer, from_year integer, to_year integer, company_id bigint not null, name varchar(255), primary key (id));
create table camera_lens_producer (id integer, from_year integer, to_year integer, company_id bigint not null, primary key (id));
create table camera_lens_model (id integer, aperture_max float, aperture_min float, doubtful boolean, focal_max float, focal_min float, milestone boolean, year integer, year_to integer, producer_id bigint, aperture varchar(255), elements_groups varchar(255), focal varchar(255), kind varchar(255) check ((kind in ('NORMAL','WIDE','TELE','ZOOM','MACRO','FISHEYE','MIRROR','CONVERTER','ENLARGER','SPECIAL','OTHER'))), name varchar(255), source_key varchar(255), primary key (id));
create table camera_lens (id integer, from_year integer, to_year integer, model_id bigint not null, mount_id bigint, mount_certainty varchar(255) check ((mount_certainty in ('CERTAIN','PARTLY','UNCLEAR'))), source_key varchar(255), primary key (id));

-- Existing tables gain columns (nullable: SQLite cannot add NOT NULL columns)
alter table camera_producer add column company_id bigint;
alter table camera_producer add column from_year integer;
alter table camera_producer add column to_year integer;
alter table camera_lens_mount add column kind varchar(255) check ((kind in ('BARREL','SHUTTER','FIXED','THREAD','BAYONET','ADAPTER_SYSTEM','ENLARGER','CINE','OTHER')));
alter table camera_lens_mount add column flange_mm float;
alter table camera_lens_mount add column from_year integer;
alter table camera_lens_mount add column to_year integer;
alter table camera_lens_mount add column source_key varchar(255);

-- Indexes the entities declare (Hibernate export)
create index idx_camera_lens_model on camera_lens (model_id);
create index idx_camera_lens_mount on camera_lens (mount_id);
create index idx_camera_lens_model_producer on camera_lens_model (producer_id);

-- One lens per model and mount (CameraLens; the SQLite dialect does not
-- export unique constraints, so it is created here)
create unique index uk_camera_lens_model_mount on camera_lens (model_id, mount_id);

-- Source keys are unique per table (L16; in the script only, not on the
-- entities). NULLs stay allowed: rows entered by hand have no source key.
create unique index uk_photo_equipment_company_source_key on photo_equipment_company (source_key);
create unique index uk_camera_lens_model_source_key on camera_lens_model (source_key);
create unique index uk_camera_lens_source_key on camera_lens (source_key);
create unique index uk_camera_lens_mount_source_key on camera_lens_mount (source_key);
