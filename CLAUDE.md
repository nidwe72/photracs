# photracs backend

photracs, the camera and lens catalogue: the application on the cyrodracs
framework (repo split E1–E4; before that `cyrodracs/photracs/`, see
`README.md`, History). Java 17, Spring Boot 4, a standalone Maven project
on the framework jar (never the framework's sources). `pom.xml` names the
release `com.github.nidwe72.cyrodracs:cyrodracs:vX.Y.Z` (JitPack; tests
also `cyrodracs-test-support` of the same release); locally the
git-ignored `.mvn/maven.config` (the private switch, written by
`tools/ensure-framework.sh`) uses group `sciens`, installed from the
sibling `../cyrodracs` instead. Same version as the library tag in
`../photracs_frontend/pubspec.yaml`; never commit `.mvn/maven.config`.

- Package `photracs` (boot class `PhotracsApplication`), entities in
  `photracs.model`. Framework code belongs in `../cyrodracs`, screens in
  `../cyrodracs_frontend`; the web app is `../photracs_frontend`.
- **Specs are not in this repo.** The application's (`lenses.md`,
  `domainEntities.md`) live in `../photracs_docs/docs/specs/`, the
  framework's and the roadmap `specifications.md` in
  `../cyrodracs_docs/docs/specs/`. A comment like `lenses.md L8` or
  `CF3.4.3` means the heading with that ID in that spec file (file names and
  prefixes are unique over both sites).
- Tests: `tools/ensure-framework.sh && ./mvnw test`: the app's tests
  (`photracs.model` and the app-side guards `photracs.guards`; no test
  lives in `sciens.cyrodracs`, `photracs.guards.PackageBoundaryTest` checks
  it since playground phase D10; the framework's Spring tests run in
  `../cyrodracs_demo` since phase D7e), all on a
  temporary copy of `../photracs_tests_ui/snapshot/photracs.db` (the
  framework's `TestDatabaseSession` from `cyrodracs-test-support`, inputs as
  surefire properties in `pom.xml`; snapshot files: `photracs.testsupport.Snapshot`).
- DB changes: one numbered script per change, A here
  (`src/main/resources/db/migrations-app/`), V in `../cyrodracs`, one number
  sequence; apply to the dev DB and the snapshot with
  `tools/apply-migrations.sh <db>`. Applied scripts are never edited.
  Config drift dev vs snapshot: `tools/config-diff.sh`. DB paths:
  `src/{main,test}/resources/application.properties` (absolute) and the
  bootstrap DB in `../cyrodracs_db/`.
- Tools: lens importer `tools/importer/`, lens sources `tools/migrations/`,
  backups `tools/backup.sh [--prune N]` (`../cyrodracs_db/backup.sh` points
  here).
- All checks: `tools/gate.sh fast|full [--strict]` (every repo of the workspace:
  first the framework gate `../cyrodracs/tools/gate.sh` in the same mode
  (framework unit tests, schema, library, demo, cyrodracs_docs), then
  photracs' part: Spring tests, web app with the release check, importer,
  migrations, UI tests, photracs_docs); `tools/gate.sh start <phase>` writes
  a start record with the counts of both gates.
- Dev app: `./dev-app.sh start|status|stop` (backend 8090 from
  `.cache/dev-backend.jar`, web app 8383 from `../photracs_frontend`).
- After changing spec-relevant behaviour, update the spec (`photracs_docs` or `cyrodracs_docs`)
  and run `../cyrodracs_docs/build.sh check`; it also lists guide pages
  whose code changed — update those too (`../cyrodracs_docs/CLAUDE.md`, "Done rule").

Workspace overview: `../CLAUDE.md`.
