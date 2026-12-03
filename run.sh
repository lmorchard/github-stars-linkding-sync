#!/bin/sh
# Hourly or daily runner for github-stars-linkding-sync on myriad-docker.
#
# Steady state, NOT the initial bulk loader.
# The initial load of historical stars should be performed once via:
#   python3 sync.py fetch --out stars.json
#   python3 sync.py emit  --in stars.json --out github-stars-import.html
# followed by importing github-stars-import.html through Linkding's UI (Settings -> Import).
#
# Thereafter, this script runs via cron to check for newly starred repos.
set -e

DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

# Authoritative .env file beside this script
unset GITHUB_TOKEN
unset LINKDING_URL
unset LINKDING_URL_INTERNAL
unset LINKDING_TOKEN

if [ -f .env ]; then
  set -a
  . ./.env
  set +a
fi

if [ -z "$LINKDING_TOKEN" ]; then
  echo "FATAL: LINKDING_TOKEN is empty; .env missing or malformed" >&2
  exit 1
fi

if [ -z "$GITHUB_TOKEN" ]; then
  echo "FATAL: GITHUB_TOKEN is empty; .env missing or malformed" >&2
  exit 1
fi

echo "=== GitHub Stars sync started: $(date -u '+%Y-%m-%dT%H:%M:%SZ') ==="

# 1. Fetch only recent stars (1 page = up to 100 stars) for steady-state sync
python3 sync.py fetch --max-pages 1 --out stars-recent.json

# 2. Incremental apply: create newly discovered stars, add missing tags.
#    Capped at --max-creates 25 as a safety circuit breaker.
#    --shared marks newly synced stars as public bookmarks.
python3 sync.py apply --in stars-recent.json --apply --max-creates 25 --shared

echo "=== GitHub Stars sync finished: $(date -u '+%Y-%m-%dT%H:%M:%SZ') ==="
