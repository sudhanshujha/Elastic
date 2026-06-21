# User Guide — Try This Yourself

A small Elasticsearch + Kibana sandbox loaded with ~100 real YouTube song records, used to try out search, filtering, and autocomplete query patterns. This guide gets you from zero to running your own queries.

## Prerequisites

- Docker Desktop (running)
- `curl` and a `bash` shell (Git Bash on Windows works) to run the `scripts/*.sh` helpers
- Python 3 (only needed if you want to regenerate `data/songs.json` yourself via `scripts/fetch_youtube_playlist.py`, or rebuild `data/songs_bulk.ndjson`)

## 1. Start Elasticsearch + Kibana

From the project root:
```bash
docker compose up -d
```

Wait ~30–60s for both containers to be healthy, then check:
```bash
curl localhost:9200
```
You should get back a JSON blob with `"tagline": "You Know, for Search"`. If it doesn't respond yet, give it a few more seconds and retry.

Kibana is at **http://localhost:5601** (no login — security is disabled in `docker-compose.yml`).

## 2. Load the data

The repo already includes `data/songs_bulk.ndjson` (pre-built, bulk-API-ready). Load it with:
```bash
./scripts/load_songs_index.sh
```
This checks Elasticsearch is reachable, bulk-loads the data, and prints the resulting doc count.

Expect a final count of **96** (96 unique songs — 4 of the 100 source records were duplicates and overwrote each other by design; see [BUILD_LOG.md](BUILD_LOG.md)).

> Re-running this script is safe — documents are keyed by `videoId`, so reloading just overwrites the same docs rather than duplicating them.

### (Optional) Add the autocomplete field

If you want the upgraded autocomplete field (`videoTitle.suggest`), run:
```bash
./scripts/enable_autocomplete.sh
```
This updates the mapping, then re-runs `load_songs_index.sh` so existing documents actually get the new field populated (a mapping change alone doesn't retroactively analyze already-indexed docs).

## 3. Run queries

You can run any of the queries below three ways:

- **Kibana Dev Tools Console** (recommended) — open http://localhost:5601 → menu (☰) → **Dev Tools** → **Console**. Paste a query, place your cursor on it, click the ▶ button. No headers or auth to worry about.
- **curl** — wrap the query body in `curl -X GET "localhost:9200/songs/_search" -H "Content-Type: application/json" -d '...'`.
- **Postman** — import the curl command (Import → Raw text), then attach any body manually since Postman won't follow `@file` shorthand.

### Phase 1 — Search by keyword
```
GET /songs/_search
{
  "query": { "match": { "videoTitle": "sajna" } },
  "_source": ["videoTitle"]
}
```

### Phase 2 — Filters

**Bool query** (relevance-scored match + an exact filter):
```
GET /songs/_search
{
  "query": {
    "bool": {
      "must":   { "match": { "videoTitle": "song" } },
      "filter": { "term": { "category.keyword": "Music" } }
    }
  },
  "_source": ["videoTitle", "category"]
}
```

**Filter query** (no relevance scoring, pure include/exclude — good for facets/checkboxes in a UI):
```
GET /songs/_search
{
  "query": {
    "bool": {
      "filter": [
        { "term": { "category.keyword": "Music" } },
        { "term": { "channelTitle.keyword": "Zee Music Company" } }
      ]
    }
  }
}
```

**Range query** (numeric or date ranges):
```
GET /songs/_search
{
  "query": { "range": { "durationSeconds": { "gte": 200, "lte": 250 } } },
  "_source": ["videoTitle", "durationSeconds"]
}
```
Also works on dates, e.g. `"publishedAt": { "gte": "2020-01-01", "lte": "2022-12-31" }`.

### Phase 3 — Autocomplete

**Without the extra mapping** (works on the default setup, prefix-only from the start of the field):
```
GET /songs/_search
{
  "query": { "match_phrase_prefix": { "videoTitle": "saj" } },
  "_source": ["videoTitle"]
}
```

**With the `search_as_you_type` field** (requires the optional mapping step above) — matches a prefix anywhere in the title, not just at the start:
```
GET /songs/_search
{
  "query": {
    "multi_match": {
      "query": "kan",
      "type": "bool_prefix",
      "fields": ["videoTitle.suggest", "videoTitle.suggest._2gram", "videoTitle.suggest._3gram"]
    }
  },
  "_source": ["videoTitle"]
}
```

## 4. Explore visually (optional)

In Kibana: ☰ → **Discover**, pick the `songs` data view, and browse/filter the data with the UI instead of raw queries.

## 5. Reset / start over

```bash
curl -X DELETE localhost:9200/songs
```
Then repeat step 2 (and the optional autocomplete mapping step, if you want it again — mappings aren't preserved across a delete).

## Regenerating the data from scratch (optional)

Only needed if you want fresh data instead of the included `data/songs_bulk.ndjson`:

1. Edit the `VIDEO_URL` constant in `scripts/fetch_youtube_playlist.py` to point at the YouTube playlist you want.
2. `pip install yt_dlp`
3. `python scripts/fetch_youtube_playlist.py` → produces `data/<playlist_id>.json`. Rename/copy it to `data/songs.json`.
4. Rebuild the bulk file: `python scripts/build_bulk_ndjson.py` → produces `data/songs_bulk.ndjson`.
5. Load it: `./scripts/load_songs_index.sh`.

## What's not built yet

This sandbox is **direct Elasticsearch access only** — there's no application/API layer in front of it yet. That matters because:

- `xpack.security.enabled=false` means anyone who can reach port 9200 has full unauthenticated read/write/delete access. Fine on localhost, not fine if this ever gets exposed beyond your machine.
- There's no `GET/PUT/DELETE /videos/{videoId}`-style REST API — a real application would put a backend (e.g. Spring Boot) in front of Elasticsearch to add auth, validation, and a stable contract instead of exposing the raw Elasticsearch query DSL to clients.

If/when that's built, it deserves its own doc (API contract, auth model, deployment) — see suggestions below.

## Other docs worth adding later

- **API reference** for a backend service, once one exists (request/response shapes for `/videos/{videoId}` endpoints, error codes, auth).
- **Architecture/decision doc** if a Spring Boot (or other) layer gets added — why ES is behind it, how indexing/sync from a source-of-truth DB (if any) would work.
- **Index mapping reference** — a living doc of the `songs` mapping and why each field is shaped the way it is, especially once more custom fields (autocomplete, synonyms, etc.) get added.
- **Data refresh runbook** — how/when `playlist.py` gets re-run and re-bulk-loaded if this becomes a recurring data source rather than a one-off snapshot.
