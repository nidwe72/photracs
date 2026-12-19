#!/usr/bin/env bash
# side: app
# The migration runner for photracs databases (separation phase S4c1, T1):
# the framework's generic runner cyrodracs/tools/apply-migrations.sh with
# photracs' own A scripts (photracs/src/main/resources/db/migrations-app).
#
#   photracs/tools/apply-migrations.sh <db>           apply every pending script
#   photracs/tools/apply-migrations.sh <db> --check   list applied/pending, change nothing
#
# Runs from any working directory; everything else (number order, legacy
# rule, backups into cyrodracs_db/backups) as the framework runner, see its
# header and cyrodracs_docs dev/howtos.md, "Write and apply a database migration".
set -euo pipefail
HERE="$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
APP="$(dirname "$HERE")"
exec "$(dirname "$APP")/tools/apply-migrations.sh" --app-folder "$APP/src/main/resources/db/migrations-app" "$@"
