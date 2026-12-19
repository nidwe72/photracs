# photracs

photracs, the camera and lens catalogue: an application on the cyrodracs
framework (repository `cyrodracs`). This repository holds the app backend
(`pom.xml`, package `photracs`), its A migration scripts
(`src/main/resources/db/migrations-app/`), the framework's Spring tests, the
app tools in `tools/` (importer, migrations, apply-migrations, config-diff,
ensure-framework, backup) and `dev-app.sh`.

It lives in the cyrodracs workspace beside its sibling repos (`cyrodracs`,
`cyrodracs_frontend`, `cyrodracs_docs`, `photracs_frontend`,
`photracs_tests_ui`, `photracs_docs`) and the database folder
`cyrodracs_db/`. Setting up from scratch: `cyrodracs_docs`, Administrator
Guide, "Setup and operation"; notes for Claude: `CLAUDE.md`. Documentation: `cyrodracs_docs`
(Administrator and Developer Guide).

Build and test: `./mvnw test` (the scripts install the framework jar from
the sibling `cyrodracs` first, `tools/ensure-framework.sh`). Development app:
`./dev-app.sh start|status|stop`. UI tests: `photracs_tests_ui/run.sh`.

Status: the repo split (blocks E/F in `cyrodracs_docs`,
`specs/specifications.md`) is in progress. Since phase E2 the scripts and
tests here run from this repo; since phase E4 the old copy
`cyrodracs/photracs/` is gone (commit `529efdc` in `cyrodracs`). Since phase E3 the full gate is
here: `tools/gate.sh fast|full [--strict]` and `tools/gate.sh start <phase>`
(the framework keeps a small gate in `cyrodracs/tools/gate.sh`).

## History

This repository started as a plain copy (decision EH = A, no history
rewrite) of the folder `photracs/` of the repository `cyrodracs`
(github.com/nidwe72/cyrodracs) at commit
`b543dda191b80968c4b106e82b91a207bcb85e7e` (repo split, phase E1,
2026-12-19). Every imported file has the same git blob id as its source.
Added beside the import: the Maven wrapper (`mvnw`, `mvnw.cmd`,
`.mvn/wrapper/maven-wrapper.properties`) and `.gitattributes` from the root
of `cyrodracs` at the same commit, plus `.gitignore` and this README.

Old paths: `cyrodracs/photracs/<path>` is now `<path>` here (for example
`cyrodracs/photracs/tools/importer/` is `tools/importer/`). Before phase
S4c1 the app code lived in the `cyrodracs` tree itself (package
`sciens.cyrodracs.camera`, then `photracs.model`). The earlier history is
in the `cyrodracs` repository:

    git -C cyrodracs log -- photracs/
    git -C cyrodracs log --follow -- photracs/<path>
