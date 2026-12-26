# photracs

photracs, the camera and lens catalogue: an application on the cyrodracs
framework (repository `cyrodracs`). This repository holds the app backend
(`pom.xml`, package `photracs`), its A migration scripts
(`src/main/resources/db/migrations-app/`), its tests (the framework's Spring tests moved to
`cyrodracs_demo` in playground phases D6–D7e; the app-side guards in
`photracs.guards` stay), the
app tools in `tools/` (importer, migrations, apply-migrations, config-diff,
ensure-framework, backup) and `dev-app.sh`.

It lives in the cyrodracs workspace beside its sibling repos (`cyrodracs`,
`cyrodracs_frontend`, `cyrodracs_docs`, `photracs_frontend`,
`photracs_tests_ui`, `photracs_docs`) and the database folder
`cyrodracs_db/`. Setting up from scratch: `cyrodracs_docs`, Administrator
Guide, "Setup and operation"; notes for Claude: `CLAUDE.md`. Documentation: `cyrodracs_docs`
(Administrator and Developer Guide).

## How photracs gets the framework

- `pom.xml` names a **released framework version**:
  `com.github.nidwe72.cyrodracs:cyrodracs:v0.6.0` (and for the tests
  `cyrodracs-test-support` of the same release; the UI tests in
  `photracs_tests_ui` use its `cyrodracs-testkit`) from
  [JitPack](https://jitpack.io), which builds the jars from the tag
  `v0.6.0` of [cyrodracs](https://github.com/nidwe72/cyrodracs). A clone of this repo
  alone builds: `./mvnw package -DskipTests` (the tests need the workspace:
  they run on the UI-test snapshot database of `photracs_tests_ui`).
- For local work the **private switch**, the git-ignored
  `.mvn/maven.config`, sets the framework to the jar installed from the
  sibling folder `../cyrodracs` (group `sciens`, the version in its
  `pom.xml`). `tools/ensure-framework.sh` writes it and installs the jar when
  the framework code changed; `dev-app.sh`, the UI tests and the gate call it.
  Delete the file to build against the release.
- The framework version here and the library tag in
  `../photracs_frontend/pubspec.yaml` are the same (one framework version);
  the gate checks that, and that this repo builds on the release without the
  switch. Moving to a new framework version: `cyrodracs_docs`, Developer
  Guide, how-to "Release a framework version".

## Running

Build and test: `tools/ensure-framework.sh && ./mvnw test`. Development app:
`./dev-app.sh start|status|stop`. UI tests: `photracs_tests_ui/run.sh`.

Status: the repo split (blocks E/F in `cyrodracs_docs`,
`specs/specifications.md`) is done and published. Since phase E2 the scripts and
tests here run from this repo; since phase E4 the old copy
`cyrodracs/photracs/` is gone (commit `529efdc` in `cyrodracs`). Since phase E3 the full gate is
here: `tools/gate.sh fast|full [--strict]` and `tools/gate.sh start <phase>`
(the framework keeps a small gate in `cyrodracs/tools/gate.sh`; since
playground D5 the full gate runs it first and then only photracs' part). Until phase
VR1 (2026-12-20) `pom.xml` named the framework as `sciens:cyrodracs:0.0.1-SNAPSHOT`,
always the jar installed from the sibling folder; since then it names the
release and the local jar is the private switch.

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
