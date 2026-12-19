#!/usr/bin/env bash
# side: app
# Backs up the photracs dev databases (cyrodracs_db/appConfig.db and
# appConfigBootstrap.db) with a timestamp into cyrodracs_db/backups/
# (separation phase E0, decision BS; until E0 this script lived in
# cyrodracs_db/, which now holds a pointer to it; guide: cyrodracs_docs
# admin/howtos.md, "Back up and restore the databases").
#
# Usage:  photracs/tools/backup.sh            # keep all backups
#         photracs/tools/backup.sh --prune 5  # keep only the 5 most recent
#                                             # timestamped backups per DB
#
# --prune only ever deletes files named <db>_YYYYMMDD_HHMMSS.db (this
# script's own backups). Backups with other names, such as the migration
# runner's <db>_<timestamp>_pre_<script>.db, are never pruned.
#
# Environment: CYRODRACS_WORKSPACE (else the workspace is found by walking
# up to the folder that holds cyrodracs_db/).
set -euo pipefail

# --- workspace (dev/howtos.md, "Find the workspace from a script or test") --
find_workspace() {
  if [ -n "${CYRODRACS_WORKSPACE:-}" ]; then
    (CDPATH= cd -- "$CYRODRACS_WORKSPACE" && pwd) && return
    echo "backup: CYRODRACS_WORKSPACE=$CYRODRACS_WORKSPACE is not a folder" >&2; return 1
  fi
  local d; d="$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
  while [ "$d" != / ]; do
    [ -d "$d/cyrodracs_db" ] && { echo "$d"; return 0; }
    d="$(dirname "$d")"
  done
  echo "backup: workspace not found (no cyrodracs_db/ above this script; set CYRODRACS_WORKSPACE)" >&2; return 1
}
WS="$(find_workspace)" || exit 2

DB_DIR="$WS/cyrodracs_db"
BACKUP_DIR="$DB_DIR/backups"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"

mkdir -p "$BACKUP_DIR"

backed_up=0
for db in "$DB_DIR"/appConfig.db "$DB_DIR"/appConfigBootstrap.db; do
    [ -f "$db" ] || continue
    name="$(basename "$db" .db)"
    dest="$BACKUP_DIR/${name}_${TIMESTAMP}.db"
    # Use sqlite3 .backup for a consistent copy (safe even if the DB is in use)
    sqlite3 "$db" ".backup '$dest'"
    echo "Backed up: $dest"
    backed_up=$((backed_up + 1))
done

if [ "$backed_up" -eq 0 ]; then
    echo "No databases found to back up."
    exit 1
fi

# Optional pruning: keep only the N most recent timestamped backups per database
if [ "${1:-}" = "--prune" ] && [ -n "${2:-}" ]; then
    keep="$2"
    for prefix in appConfig appConfigBootstrap; do
        # Newest first; only <prefix>_YYYYMMDD_HHMMSS.db (never *_pre_*.db);
        # skip the first $keep, delete the rest
        ls -t "$BACKUP_DIR" 2>/dev/null | grep -E "^${prefix}_[0-9]{8}_[0-9]{6}\.db$" \
          | tail -n +"$((keep + 1))" | while read -r old; do
            rm -f "$BACKUP_DIR/$old"
            echo "Pruned: $BACKUP_DIR/$old"
        done
    done
fi

echo "Done. Backups in $BACKUP_DIR"
