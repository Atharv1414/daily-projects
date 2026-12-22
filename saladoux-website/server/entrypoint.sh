#!/bin/sh
# Hosts often attach the disk as root. This gives it to the ordinary user the site runs as, then
# becomes that user, so the site itself never runs with more rights than it needs.
set -e
if [ "$(id -u)" = 0 ]; then
  folder=$(dirname "${DATABASE:?has to say where the database is}")
  mkdir -p "$folder"
  chown -R node:node "$folder"
  exec setpriv --reuid=node --regid=node --init-groups "$@"
fi
exec "$@"
