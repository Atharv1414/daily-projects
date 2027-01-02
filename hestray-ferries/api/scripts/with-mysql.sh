#!/usr/bin/env bash
# Run a command against a throwaway MySQL: ./scripts/with-mysql.sh pytest -q
# Sets DATABASE_URL. Uses the server already there if DATABASE_URL is set (as in CI).
set -euo pipefail
if [ -n "${DATABASE_URL:-}" ]; then exec "$@"; fi
dir=$(mktemp -d /tmp/mysqlXXXXXX)   # a short path: the socket name has a length limit
port=${MYSQL_PORT:-33306}
stop() { mysqladmin --no-defaults -uroot -h127.0.0.1 -P"$port" shutdown >/dev/null 2>&1 || true; sleep 1; rm -rf "$dir"; }
trap stop EXIT
mysqld --no-defaults --initialize-insecure --innodb-redo-log-capacity=8M --datadir="$dir/data" >"$dir/init.log" 2>&1
mysqld --no-defaults --datadir="$dir/data" --socket="$dir/s.sock" --port="$port" \
  --bind-address=127.0.0.1 --mysqlx=OFF --innodb-buffer-pool-size=32M --innodb-redo-log-capacity=8M --skip-log-bin >"$dir/log" 2>&1 &
for _ in $(seq 40); do mysqladmin --no-defaults -uroot -h127.0.0.1 -P"$port" ping >/dev/null 2>&1 && break; sleep 1; done
mysql --no-defaults -uroot -h127.0.0.1 -P"$port" -e "create database app"
DATABASE_URL="mysql+pymysql://root@127.0.0.1:$port/app" "$@"
