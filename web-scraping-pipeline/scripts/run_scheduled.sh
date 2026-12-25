#!/usr/bin/env bash
# Cron entry point. Cron has a minimal environment, so everything is set here.
# With no arguments it runs the pipeline. Otherwise the arguments go to harvest: `... status`.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a
[ -f .env ] && . ./.env
set +a
if [ "$#" -gt 0 ]; then exec .venv/bin/harvest "$@"; fi
exec .venv/bin/harvest --verbose run >> harvest.log 2>&1
