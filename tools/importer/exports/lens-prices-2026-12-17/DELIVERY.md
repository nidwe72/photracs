# knowhowAi lens prices (read directly, phase B5)

Copied byte-identical on 2026-12-17 from knowhowAi `_tools/maps/lens-prices/*.yaml`
(174 files, 81 of them empty `{}`); knowhowAi itself is not versioned, so this
folder is the record of what V0040 imported (decision UR). There is no export
file for prices (decision XF P6): the importer reads these files as they are
(`lens_import.py <db> --prices <folder>`, `lensimport.export.load_prices`).

Each file maps a model id (the photracs model source key without `lens:`) to
its price sources; today only `thelensdb` with `date`, `name`, `url`,
`used_usd` and `variant`. 3,877 entries: 3,766 stored on 3,766 models, 110
skipped (model not in photracs), 1 skipped (`mc-rf-rokkor-1600mm-f11-1974`,
`used_usd: $3,9955` is not a price). 278 entries have `variant: true`, 272 of
them stored with their name as version text. 3,876 pages, 3,765 stored as
sources (one page, Kaleinar-5N 100mm, serves two models).

`SHA256SUMS` lists the files in byte order (`LC_ALL=C`), the order the
importer reads them; V0040 pins the sha256 of that file.
