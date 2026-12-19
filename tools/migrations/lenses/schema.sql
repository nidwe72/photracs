-- Objektiv-Datenbank (12.12.2026). Wird von build_db.py jedes Mal neu aus den YAMLs erzeugt; nie von Hand ändern.
PRAGMA foreign_keys = ON;

CREATE TABLE maker (
  id    TEXT PRIMARY KEY,           -- wie Dateiname in maps/lenses/
  name  TEXT,
  tier  TEXT                        -- A|B|C aus maker-tiers-lens.yaml, sonst NULL
);

CREATE TABLE mount (
  id        TEXT PRIMARY KEY,
  name      TEXT NOT NULL,
  kind      TEXT NOT NULL,          -- bajonett|gewinde|adaptersystem|verschluss|fassung|fest|vergroesserer|kino|sonstige
  flange_mm REAL,                   -- Auflagemaß, nur wo sicher bekannt
  year_from INTEGER,
  year_to   INTEGER
);

CREATE TABLE lens (
  id            TEXT PRIMARY KEY,
  maker_id      TEXT NOT NULL REFERENCES maker(id),
  built_by_id   TEXT REFERENCES maker(id),   -- OEM, falls zuordenbar
  built_by_text TEXT,                        -- Originalangabe
  name          TEXT NOT NULL,
  year          INTEGER,
  year_to       INTEGER,
  year_min      INTEGER,
  year_max      INTEGER,
  focal         TEXT,                        -- Originaltext
  f_min         REAL,
  f_max         REAL,
  aperture      TEXT,                        -- Originaltext
  n_min         REAL,                        -- größte Öffnung (kleinste Blendenzahl)
  n_max         REAL,
  design        TEXT,                        -- z. B. 4/3 (Linsen/Gruppen)
  kind          TEXT,
  family        TEXT,
  milestone     INTEGER NOT NULL DEFAULT 0,
  doubt         INTEGER NOT NULL DEFAULT 0,
  variants      TEXT,                        -- JSON-Liste, Originaltext
  note          TEXT
);

CREATE TABLE lens_mount (
  lens_id   TEXT NOT NULL REFERENCES lens(id),
  mount_id  TEXT REFERENCES mount(id),       -- NULL = nicht zuordenbar
  raw_text  TEXT NOT NULL,
  status    TEXT NOT NULL                    -- ok|teilweise|unklar
);

CREATE TABLE patent (
  number    TEXT PRIMARY KEY,                -- wie in den Datensätzen (z. B. US3737214A, CH314381)
  country   TEXT,
  assignee  TEXT,                            -- JSON-Liste, soweit bekannt
  inventor  TEXT,                            -- JSON-Liste, soweit bekannt
  pdf_path  TEXT                             -- relativ zu _tools/patents/
);

CREATE TABLE design (
  id              TEXT PRIMARY KEY,          -- Dateiname ohne .yaml
  set_name        TEXT NOT NULL,             -- Arbeitsordner (nikon, makers2, opticalbench …)
  patent_no       TEXT NOT NULL REFERENCES patent(number),
  name            TEXT,
  year            INTEGER,
  designer        TEXT,
  example         INTEGER,
  f               REAL,
  patent_f        REAL,
  patent_bf       REAL,
  aperture        TEXT,
  field           REAL,
  is_zoom         INTEGER NOT NULL DEFAULT 0,
  n_surfaces      INTEGER NOT NULL,
  source          TEXT,
  data_origin     TEXT NOT NULL,             -- ob|text|scan
  check_status    TEXT,                      -- ok|pruefen|fehler (check.py), NULL = nicht geprüft
  check_dev_f     REAL,
  check_note      TEXT,                      -- z. B. Scan-Befund
  asph_convention TEXT,
  notes           TEXT
);

CREATE TABLE surface (
  design_id TEXT NOT NULL REFERENCES design(id),
  idx       INTEGER NOT NULL,                -- 1-basiert, von vorn nach hinten
  r         REAL,                            -- NULL = plan (unendlich) oder Blende
  d         REAL,
  nd        REAL,
  vd        REAL,
  sd        REAL,
  stop      INTEGER NOT NULL DEFAULT 0,
  mirror    INTEGER NOT NULL DEFAULT 0,
  k         REAL,                            -- Kegelschnitt, NULL = sphärisch
  extra     TEXT,                            -- JSON: obsc, glass, doe … falls vorhanden
  PRIMARY KEY (design_id, idx)
);

CREATE TABLE asph_coef (
  design_id TEXT NOT NULL,
  idx       INTEGER NOT NULL,
  power     INTEGER NOT NULL,                -- 4 für A4 usw.
  value     REAL NOT NULL,
  PRIMARY KEY (design_id, idx, power),
  FOREIGN KEY (design_id, idx) REFERENCES surface(design_id, idx)
);

CREATE TABLE zoom_position (
  design_id TEXT NOT NULL REFERENCES design(id),
  pos       INTEGER NOT NULL,                -- 1 = erste Stellung im Patent
  f         REAL,
  bf        REAL,
  fno       REAL,
  PRIMARY KEY (design_id, pos)
);

CREATE TABLE zoom_gap (
  design_id   TEXT NOT NULL,
  pos         INTEGER NOT NULL,
  surface_idx INTEGER NOT NULL,              -- Abstand d hinter dieser Fläche
  d           REAL NOT NULL,
  PRIMARY KEY (design_id, pos, surface_idx),
  FOREIGN KEY (design_id, pos) REFERENCES zoom_position(design_id, pos)
);

CREATE TABLE lens_design (
  lens_id        TEXT NOT NULL REFERENCES lens(id),
  design_id      TEXT NOT NULL REFERENCES design(id),
  relation       TEXT NOT NULL,              -- eigen|bauart|stellvertreter
  certainty      TEXT NOT NULL,              -- sicher|wahrscheinlich|zweifel|widerlegt|unbekannt
  via            TEXT NOT NULL,              -- Herkunft der Zuordnung (opticalbench|Arbeitsordner)
  representative INTEGER NOT NULL DEFAULT 0,
  evidence       TEXT,
  PRIMARY KEY (lens_id, design_id)
);
CREATE UNIQUE INDEX one_representative ON lens_design(lens_id) WHERE representative = 1;

CREATE INDEX lens_maker ON lens(maker_id);
CREATE INDEX lens_mount_lens ON lens_mount(lens_id);
CREATE INDEX lens_mount_mount ON lens_mount(mount_id);
CREATE INDEX lens_design_design ON lens_design(design_id);
CREATE INDEX design_patent ON design(patent_no);

-- Bequeme Sicht: je Objektiv das repräsentative Design
CREATE VIEW lens_representative AS
SELECT l.id AS lens_id, l.maker_id, l.name, l.year, ld.design_id, ld.relation, ld.certainty, d.patent_no, d.f, d.aperture AS design_aperture
FROM lens l JOIN lens_design ld ON ld.lens_id = l.id AND ld.representative = 1 JOIN design d ON d.id = ld.design_id;
