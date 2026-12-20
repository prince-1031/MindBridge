#!/bin/sh
# Invoke with sh from the Compose project root. Keep this directory private.
set -eu
umask 077
target="backups/$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$target"
# Keep the session table schema only. Restoring a backup must not revive old logins.
docker compose exec -T mysql sh -ec '
  export MYSQL_PWD="$MYSQL_PASSWORD"
  dump() {
    mysqldump --no-tablespaces --single-transaction --set-gtid-purged=OFF -u bridge "$@"
  }
  dump --ignore-table=mindbridge.login_sessions mindbridge
  tables=$(mysql -N -B -u bridge mindbridge -e "SHOW TABLES")
  if printf "%s\n" "$tables" | grep -qx login_sessions; then
    dump --no-data mindbridge login_sessions
  fi
' > "$target/db.sql"
docker compose exec -T backend python -c 'import sqlite3,pathlib; f=pathlib.Path("data/tools.db"); f.exists() and sqlite3.connect(f).backup(sqlite3.connect("/tmp/tools-backup.db"))'
if docker compose exec -T backend test -f /tmp/tools-backup.db; then
  docker compose cp backend:/tmp/tools-backup.db "$target/tools.db"
fi
test -s "$target/db.sql"
echo "$target"
