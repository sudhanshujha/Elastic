#!/usr/bin/env bash
# Bulk-loads data/songs_bulk.ndjson into the local Elasticsearch "songs" index.
# Safe to re-run: documents are keyed by videoId, so reloading overwrites the
# same docs instead of duplicating them. Run scripts/build_bulk_ndjson.py first
# if data/songs_bulk.ndjson doesn't exist yet or data/songs.json has changed.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA_DIR="$(dirname "$SCRIPT_DIR")/data"
ES_URL="${ES_URL:-http://localhost:9200}"

if [ ! -f "$DATA_DIR/songs_bulk.ndjson" ]; then
  echo "Missing $DATA_DIR/songs_bulk.ndjson -- run scripts/build_bulk_ndjson.py first." >&2
  exit 1
fi

curl -sf "$ES_URL" -o /dev/null || {
  echo "Elasticsearch not reachable at $ES_URL -- is 'docker compose up -d' running?" >&2
  exit 1
}

curl -s -H "Content-Type: application/x-ndjson" \
     -X POST "$ES_URL/songs/_bulk" \
     --data-binary "@$DATA_DIR/songs_bulk.ndjson" \
     | python3 -c "
import json, sys
r = json.load(sys.stdin)
errors = [i for i in r['items'] if 'error' in i.get('index', {})]
print(f\"took={r['took']}ms errors={r['errors']} failed={len(errors)}\")
for i in errors[:5]:
    print(i['index']['error'])
"

# _count uses near-real-time search, which only sees docs after the next
# refresh (default: every 1s) -- force one so the printed count is accurate
# immediately instead of intermittently showing 0/stale right after a load.
curl -s -X POST "$ES_URL/songs/_refresh" -o /dev/null
curl -s "$ES_URL/songs/_count"
echo
