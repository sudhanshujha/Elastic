#!/usr/bin/env bash
# Adds a search_as_you_type subfield (videoTitle.suggest) to the songs index
# mapping, then re-runs the bulk load so already-indexed documents get it
# populated (a mapping update alone does not retroactively analyze existing
# docs -- only newly (re-)indexed ones get the new field).
#
# Optional: without this, autocomplete still works via match_phrase_prefix
# on plain videoTitle (see docs/USER_GUIDE.md), just prefix-from-start-only
# and without the dedicated n-gram index search_as_you_type builds.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ES_URL="${ES_URL:-http://localhost:9200}"

curl -s -X PUT "$ES_URL/songs/_mapping" -H "Content-Type: application/json" -d '{
  "properties": {
    "videoTitle": {
      "type": "text",
      "fields": {
        "keyword": { "type": "keyword", "ignore_above": 256 },
        "suggest": { "type": "search_as_you_type" }
      }
    }
  }
}'
echo

"$SCRIPT_DIR/load_songs_index.sh"
