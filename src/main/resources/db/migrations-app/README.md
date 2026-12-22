# Application scripts (photracs)

Migration scripts of the application: `A<nnnn>__<what>.sql|.py`. They share
one number sequence with the framework scripts in the cyrodracs repo,
`cyrodracs/framework/src/main/resources/db/migrations/` (`V<nnnn>`), and run together
with them in number order. How to write and apply one: cyrodracs_docs `dev/howtos.md`, "Write and apply a database
migration".

- **Run them only through `tools/apply-migrations.sh`**, never by hand. The
  scripts up to `LAST_LEGACY` (0066, `MigrationLedger.java`) were written
  as `V` scripts and moved here unchanged (byte-identical, separation phase
  S1, 2026-12-19); their ledger rows keep the `V` names. Most of them check
  "already applied" by their old hard-coded `V` name. `A0009` takes its
  name from its file and checks its ledger row under its new name `A0009`,
  so run by hand on an up-to-date database it would not notice that
  `V0009` is there; the runner knows both names and records `V0009`.
- Never edit a script after it was applied (its sha256 is in the ledger).
- Old names (`V0040` …) in comments, messages and the specs are history and
  stay as they are. The mapping below holds for all of them.

## Mapping: old V name → file here

Every script `V0007`–`V0066` except the framework script `V0016` (still in
`cyrodracs/framework/src/main/resources/db/migrations/`) moved here; the number stays, only the letter changes:
`V<nnnn>` → `A<nnnn>`.

| Old name | File now |
|---|---|
| `V0007__lenses_schema.sql` | `A0007__lenses_schema.sql` |
| `V0008__lens_mount_renderers.sql` | `A0008__lens_mount_renderers.sql` |
| `V0009__lenses_data.py` | `A0009__lenses_data.py` |
| `V0010__camera_views_by_producer_id.sql` | `A0010__camera_views_by_producer_id.sql` |
| `V0011__producer_company_paths.sql` | `A0011__producer_company_paths.sql` |
| `V0012__drop_old_producer_fields.sql` | `A0012__drop_old_producer_fields.sql` |
| `V0013__lens_configuration.py` | `A0013__lens_configuration.py` |
| `V0014__lenses_view.py` | `A0014__lenses_view.py` |
| `V0015__lens_enum_selects.py` | `A0015__lens_enum_selects.py` |
| `V0017__year_pickers_and_rules.py` | `A0017__year_pickers_and_rules.py` |
| `V0018__lens_focal_kind_data.py` | `A0018__lens_focal_kind_data.py` |
| `V0019__lens_model_form_and_lists.py` | `A0019__lens_model_form_and_lists.py` |
| `V0020__camera_role_form.py` | `A0020__camera_role_form.py` |
| `V0021__remove_dev_test_rows.py` | `A0021__remove_dev_test_rows.py` |
| `V0022__remove_dev_test_rows_2.py` | `A0022__remove_dev_test_rows_2.py` |
| `V0023__menu_groups.py` | `A0023__menu_groups.py` |
| `V0024__mount_kinds_and_application_area.py` | `A0024__mount_kinds_and_application_area.py` |
| `V0025__mount_and_lens_screens.py` | `A0025__mount_and_lens_screens.py` |
| `V0026__one_certainty_list.py` | `A0026__one_certainty_list.py` |
| `V0027__model_dating.py` | `A0027__model_dating.py` |
| `V0028__model_dating_on_the_form.py` | `A0028__model_dating_on_the_form.py` |
| `V0029__drop_model_year_and_doubtful.py` | `A0029__drop_model_year_and_doubtful.py` |
| `V0030__versions_and_generations.py` | `A0030__versions_and_generations.py` |
| `V0031__versions_and_generations_on_the_screens.py` | `A0031__versions_and_generations_on_the_screens.py` |
| `V0032__lens_focal_and_aperture.py` | `A0032__lens_focal_and_aperture.py` |
| `V0033__lens_focal_on_the_screens.py` | `A0033__lens_focal_on_the_screens.py` |
| `V0034__drop_model_focal_fields.py` | `A0034__drop_model_focal_fields.py` |
| `V0035__drop_lens_model_link.py` | `A0035__drop_lens_model_link.py` |
| `V0036__shutters.py` | `A0036__shutters.py` |
| `V0037__shutter_screens.py` | `A0037__shutter_screens.py` |
| `V0038__lens_key_not_null.py` | `A0038__lens_key_not_null.py` |
| `V0039__sources_and_key_history.py` | `A0039__sources_and_key_history.py` |
| `V0040__market_prices.py` | `A0040__market_prices.py` |
| `V0041__market_price_screens.py` | `A0041__market_price_screens.py` |
| `V0042__model_dating_and_new_models.py` | `A0042__model_dating_and_new_models.py` |
| `V0043__lens_dating_fields.py` | `A0043__lens_dating_fields.py` |
| `V0044__market_prices_of_new_models.py` | `A0044__market_prices_of_new_models.py` |
| `V0045__mounts_formats_generations.py` | `A0045__mounts_formats_generations.py` |
| `V0046__mount_format_adapter_screens.py` | `A0046__mount_format_adapter_screens.py` |
| `V0047__model_texts_names_relations.py` | `A0047__model_texts_names_relations.py` |
| `V0048__model_texts_names_relations_screens.py` | `A0048__model_texts_names_relations_screens.py` |
| `V0049__companies_brands_builders.py` | `A0049__companies_brands_builders.py` |
| `V0050__companies_brands_builders_screens.py` | `A0050__companies_brands_builders_screens.py` |
| `V0051__versions_lenses_facts.py` | `A0051__versions_lenses_facts.py` |
| `V0052__version_lens_fact_screens.py` | `A0052__version_lens_fact_screens.py` |
| `V0053__shutter_options.py` | `A0053__shutter_options.py` |
| `V0054__company_relation_direction_and_brands.py` | `A0054__company_relation_direction_and_brands.py` |
| `V0055__company_relation_direction_screens.py` | `A0055__company_relation_direction_screens.py` |
| `V0056__constructions_types_patents.py` | `A0056__constructions_types_patents.py` |
| `V0057__construction_screens.py` | `A0057__construction_screens.py` |
| `V0058__drop_model_counts_and_design.py` | `A0058__drop_model_counts_and_design.py` |
| `V0059__lens_setup_data.py` | `A0059__lens_setup_data.py` |
| `V0060__lens_setup_screens.py` | `A0060__lens_setup_screens.py` |
| `V0061__lens_lines.py` | `A0061__lens_lines.py` |
| `V0062__lens_line_screens.py` | `A0062__lens_line_screens.py` |
| `V0063__shutter_options_visible_with_rows.py` | `A0063__shutter_options_visible_with_rows.py` |
| `V0064__mount_adapters_visible_with_rows.py` | `A0064__mount_adapters_visible_with_rows.py` |
| `V0065__model_lens_list_read_only.py` | `A0065__model_lens_list_read_only.py` |
| `V0066__model_relations_to.py` | `A0066__model_relations_to.py` |
