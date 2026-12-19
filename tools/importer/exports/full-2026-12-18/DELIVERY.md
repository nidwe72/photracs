# photracs full export — delivery 18.12.2026

All 323 lens makers of the knowhowAi catalogue. Same format as the pilot (format_version 1) plus the 12 corrections of 17.12.

## Import order and counts

| # | file | records | skipped |
|---|---|---|---|
| 1 | image_formats.yaml | 34 | 0 |
| 2 | mounts.yaml | 129 | 4 |
| 3 | companies.yaml | 211 | 11 |
| 4 | brands.yaml | 1 | 36 |
| 5 | construction_types.yaml | 53 | 0 |
| 6 | patents.yaml | 1244 | 0 |
| 7 | constructions.yaml | 5276 | 0 |
| 8 | lines.yaml | 382 | 0 |
| 9 | shutters.yaml | 6 | 0 |
| 10 | lens_model.yaml | 7999 | 0 |
| 11 | lens_model_dating.yaml | 7999 | 0 |
| 12 | lens.yaml | 9252 | 15 |
| 13 | collection.yaml | 133 | 7 |
| 14 | sources.yaml | 11108 | 0 |

lens.yaml: 9252 versions with 14044 lenses; lens_model.yaml: 7999 models; 210 of them are new to photracs (flag `new: true` in lens_model_dating.yaml), the other 7,789 match your model key list.

## Checks

- photracs_validate.py: 0 errors, 2 warnings (quoted engraving text and the French size names 'bis'/'ter' — not German, left as is).
- photracs_crosscheck.py: 0 dangling references (every key used exists in these files or in your three reference lists).
- Spot check: automated rules over all 7,999 models (model year vs catalogue within 3 years, no lost mounts) — no hits; 400 random + 231 complex (3+ versions) models listed in ../work-full/spotcheck.json, a sample read by hand.
- No web access in any step (0 web requests in all agent logs).

## Corrections 1–12

1. replaces only to keys in photracs-lens-keys.txt; new models' lenses carry none (15 old keys without a successor are listed under lens.yaml skipped).
2. mounts per version; replaces on the earliest version with that mount.
3. model conflicts only element_count / group_count; other model conflicts moved to v1 with a note, aperture conflicts into the version note; constructions conflicts as numbers.
4. shutter_options only {size, from, to, certainty}; collection shutter as shutter:<slug>:unknown (sizes not legible); every used size exists in shutters.yaml.
5. every patent cited anywhere exists in patents.yaml (56 added, note 'cited as a source'); refuted links only to exported constructions.
6. raw_number always a list.
7. mounts skipped lists only cine / enlarger / interchangeable / projection (their lenses: mount:unknown + application_area).
8. company records with only key + certainty dropped.
9. your mount names used; new to you: fuji-gx680, fujica-g690, fujica-x, fujifilm-gfx, fujifilm-x.
10. model_wide checked; with one version moved onto that version.
11. construction type / type_certainty where known (lens kind zoom/fisheye/mirror, or bauart line).
12. from_year / to_year in company relations.

## Further repairs in the full run

- Ranges with one end only: latest = export year (6 Nittoh lenses) or earliest = maker's founding year (1 Dallmeyer lens), each with a note.
- Duplicate lens keys (two mount spellings for one mount) merged; focal_kind always set.
- Every version year carries a dating_certainty (inherited from the model where the year is the model's).
- Model relations to three old collective Zeiss entries (no longer models) turned into notes; builder alias kino-precision -> maker:kiron; lerebours -> maker:lerebours-secretan.
- Same-name groups outside the pilot (Meike 50/1.7, Tamron 85–210 and 80–250 Adaptall, Yashica ML 50/2) kept as models with SUCCESSOR, GUESSED.
- Pilot makers are included again (with the corrections); the full files supersede the pilot files.

## SHA256

```
f050412eb02ee058bd66f9dfba6acde3c6193f2ab420bd0f4078f0cd75a71e85  image_formats.yaml
8faa715ef7ade43b142d8a8c08ffcd2323cb52336105f885d353b382674a68fe  mounts.yaml
cd03c2da94bbda55e1156516bbfd88f185374364b8d5f5df2e558a90e77f9251  companies.yaml
901c687de92f20491a2cb4419cce397fecd2520548edcd04881dc526e23b0cbf  brands.yaml
15709fd27629849f5421ce02a05a42df0fb4e13ce69869f9c0bd15f55b2d1815  construction_types.yaml
8390e009381522f4e863a743d0141ca5d9b219bd3a568332be56553fdccd3544  patents.yaml
807b341185877fd794578f40d847bdfbe98a7a037fb70839106d03d915a2a22c  constructions.yaml
4c70baec7ff7bf311e45764f6c3f6970e7c699388483c9a5e82ea03b46f2e8a5  lines.yaml
8ca805bb0fa425694c329aa7d8b8771ec73b9835487fdbff9b85a4e436e200e4  shutters.yaml
cb7e2b54820c4f626cbe357f9565139c35fcb2cc4e2697032d5017f85a802bf2  lens_model.yaml
2f8f54dd380979557636206b61acc03d7d9392d7392e893d81b2a9ff65f27487  lens_model_dating.yaml
a4570cea5eb9bf55a1832e79a6cb7ab620a15b1261259b5e6c07c98bdbe33220  lens.yaml
8eeae8fbbb463cd89b270727e8f81b1c46e6c784a62e57780d9e16b8490fd813  collection.yaml
5fea1373d0e1c47310a1e1fc866ab9eca3840bea2191adc4291ed9a6858ff8c1  sources.yaml
```
