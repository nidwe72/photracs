# photracs pilot delivery (knowhowAi, 17.12.2026)

Makers: leitz, nikon, voigtlaender, goerz, agfa. All files: G1 header, validated by `_tools/export/photracs_validate.py`
(0 errors). Generators (re-runnable, read-only on knowhowAi data, no network): `_tools/export/photracs_pilot_*.py`.
No web access: agents ran headless with only Read/Write tools; 0 web requests in all 31 logs.

| Order | File | Records | Skipped | Notes |
|---|---|---|---|---|
| 6.1 | mounts.yaml | 41 | 4 | delivered earlier (step 1) |
| 6.1 | image_formats.yaml | 34 | 0 | delivered earlier (step 1) |
| 6.2 | lens_model_dating.yaml | 927 | 0 | 4 Voigtländer X models `new: true` with name/producer/kind |
| 6.3 | lens.yaml | 1088 versions | 4 | 1,524 lenses, 1,113 with `replaces` (1,117 old keys − 4 skipped); skipped = 4 IX-Nikkor `@nikon-f` keys (lenses only on nikon-ix) |
| 6.4 | lens_model.yaml | 927 | 0 | no merges: all 8 Leitz same-name groups are new designs -> SUCCESSOR |
| 6.5 | companies.yaml | 50 | 1 | 46 relations; Cosina brand licence moved to brands; rare kinds in `notes` |
| 6.5 | brands.yaml | 1 | 36 | brand:voigtlaender; the 36 trade_brand makers skipped (BR = A) |
| 6.6 | constructions.yaml | 980 | 0 | 398 real designs (merged by patent+example) + 582 `construction:bare:`; 3 refuted links in `refuted_links` |
| 6.6 | construction_types.yaml | 52 | 0 | tree from bauformen.yaml + types after 1900; `bauart_lines` maps the 11 pilot bauart lines |
| 6.6 | patents.yaml | 295 | 0 | Q7 keys; 60 merged double numbers (`raw_number` list); assignee = applicant only |
| 6.7 | shutters.yaml | 8 | 0 | producers/sizes from general knowledge (PROBABLE/GUESSED) |
| 6.9 | lines.yaml | 31 | 0 | series + kept system lines + groups; `system_lines` lists all 25 system lines with their target (Q5) |
| 6.11 | sources.yaml | 1622 | 0 | every url:/source: cited in the pilot files; titles from our page links |
| 6.12 | collection.yaml | 26 | 2 | items + `serial_tables` (Goerz LINEAR); 2 accessories skipped |
