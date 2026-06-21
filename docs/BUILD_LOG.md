# Build Log — How This System Was Put Together

This documents what was actually done, in order, and why each step happened. It's a record of the work, not a tutorial — see [USER_GUIDE.md](USER_GUIDE.md) if you just want to run this yourself.

## 1. Stand up Elasticsearch + Kibana

`docker-compose.yml` defines two services:

- `elasticsearch:9.0.0` on port `9200`, single-node, **security disabled** (`xpack.security.enabled=false`) — fine for local experimentation, not for anything reachable outside your machine.
- `kibana:9.0.0` on port `5601`, depends on Elasticsearch.

Started with:
```bash
docker compose up -d
```

## 2. Collect source data (YouTube song metadata)

Two standalone Python scripts pull metadata from YouTube using `yt_dlp` (originally `playlist.py` / `singleVideo.py` at the repo root — renamed to `scripts/fetch_youtube_playlist.py` / `scripts/fetch_youtube_video.py` during the later reorg in step 9):

- **`scripts/fetch_youtube_playlist.py`** — given a YouTube playlist URL (`VIDEO_URL` constant), lists every video ID in the playlist, then fetches metadata for each one individually: `videoId`, `videoTitle`, `description`, `tags`, `channelTitle`, `channelId`, `category`, `durationSeconds`, `publishedAt`. Adds a random 0–5s delay between requests to avoid rate-limiting, and logs failures to `data/youtube_errors.log` instead of crashing the whole run. Writes the result array to `data/<playlist_id>.json`.
- **`scripts/fetch_youtube_video.py`** — simpler one-off script that scrapes a single video page's `ytInitialPlayerResponse` JSON blob via `requests` + regex, for quick title/view-count/author lookups without `yt_dlp`.

Running the playlist script against the target playlist produced 100 song records, saved as `data/songs.json` (a pretty-printed JSON array).

## 3. First upload attempt: Kibana's "Upload file" UI — failed

Tried Integrations → **Upload file**, dropped in `songs.json` directly.

**Result:** "Some documents could not be imported" — 100/100 failed, with the error "lines not matching the Grok pattern."

**Root cause:** Kibana's file uploader auto-detects the file format by sampling lines. `songs.json` was a *pretty-printed* multi-line JSON array (one field per line, nested indentation), which the detector misread as a log/semi-structured text format and tried to parse line-by-line with Grok — instead of recognizing it as JSON.

## 4. Fix: convert to NDJSON

Converted the JSON array into newline-delimited JSON (one compact JSON object per line, no `[`/`]`/commas) — the format Kibana's uploader reliably auto-detects as JSON:

```python
import json
data = json.load(open('songs.json', encoding='utf-8'))
with open('songs.ndjson', 'w', encoding='utf-8') as f:
    for obj in data:
        f.write(json.dumps(obj, ensure_ascii=False) + '\n')
```

This produced `songs.ndjson`. (In the end we didn't go back through the Kibana UI with this file — we switched to a more reliable direct API path instead, step 5. The file itself added no further value once the bulk-format file in step 5 existed, and was deleted during the step-9 reorg rather than kept as clutter.)

## 5. Actual upload: Elasticsearch `_bulk` API directly

Rather than fight the Kibana file-upload UI further, indexed straight into Elasticsearch via the [`_bulk` API](https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-bulk), which is the standard way to load data in volume.

The `_bulk` endpoint requires an **action line + document line** pair per record (plain NDJSON docs aren't enough — each needs a preceding `{"index": {...}}` line):

```python
import json
data = json.load(open('songs.json', encoding='utf-8'))
with open('songs_bulk.ndjson', 'w', encoding='utf-8') as f:
    for obj in data:
        action = {'index': {'_index': 'songs', '_id': obj['videoId']}}
        f.write(json.dumps(action, ensure_ascii=False) + '\n')
        f.write(json.dumps(obj, ensure_ascii=False) + '\n')
```

`videoId` was used as the document `_id` (idempotent — re-running the bulk just overwrites the same docs instead of duplicating them). This conversion logic was later formalized into `scripts/build_bulk_ndjson.py` (step 9) instead of staying as an inline one-off.

Loaded with:
```bash
curl -H "Content-Type: application/x-ndjson" \
     -X POST "localhost:9200/songs/_bulk" \
     --data-binary @songs_bulk.ndjson
```

**Result:** HTTP 200, 0 errors. `GET /songs/_count` returned **96**, not 100 — checked the source data and found 4 duplicate `videoId` values in `songs.json` (the playlist apparently listed a few videos twice). Since `_id` = `videoId`, duplicates simply overwrote each other. This is expected dedup, not data loss.

## 6. Verify with a sample search

```bash
curl "localhost:9200/songs/_search?q=sajna&size=1"
```
Returned the expected "Sajna - Official Song..." document — confirmed the data is queryable.

## 7. Test the search/filter query types

Inspected the auto-generated mapping (`GET /songs/_mapping`) — Elasticsearch's dynamic mapping gave every string field a `text` type with a `.keyword` sub-field (good for both full-text search and exact-match filtering/aggregation), `durationSeconds` as `long`, and `publishedAt` as `date`.

Ran aggregations to understand the data shape before writing test queries:
- Categories: `Music` (82), `Entertainment` (7), `People & Blogs` (7)
- Top channels: Zee Music Company, Sony Music India, T-Series, Amit Trivedi, Ashu Shukla
- `durationSeconds`: min 90, max 3656, avg ~346

Confirmed each query type works against the real data:

| Phase | Query type | Example | Result |
|---|---|---|---|
| 1 | `match` keyword search | `videoTitle: "sajna"` | 1 hit |
| 2 | `bool` (must + filter) | match "song" + filter `category.keyword=Music` | 14 hits |
| 2 | `filter`-only (`bool.filter`) | `category.keyword=Music` AND `channelTitle.keyword=Zee Music Company` | exact-match, unscored |
| 2 | `range` | `durationSeconds` 200–250 | 21 hits |
| 3 | `match_phrase_prefix` (quick autocomplete) | `videoTitle` prefix `"saj"` | matches "Sajna..." |

Full example queries are in [USER_GUIDE.md](USER_GUIDE.md). (These were run via curl/Kibana Console directly at the time; the load/mapping steps below were later wrapped into the `scripts/*.sh` helpers in step 9.)

## 8. Upgrade autocomplete: `search_as_you_type`

`match_phrase_prefix` only matches from the *start* of the text and re-scans the whole field at query time — fine for a small demo, not how production autocomplete is built. Added a proper autocomplete field instead:

**Update the mapping** (adds a new multi-field, doesn't require recreating the index):
```bash
curl -X PUT "localhost:9200/songs/_mapping" -H "Content-Type: application/json" -d '{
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
```

**Reindex existing docs** so the new field actually gets populated (a mapping update alone doesn't retroactively analyze already-indexed documents — re-ran the same `songs_bulk.ndjson` bulk load, which overwrites each doc by `_id` and triggers (re-)analysis):
```bash
curl -H "Content-Type: application/x-ndjson" -X POST "localhost:9200/songs/_bulk" --data-binary @songs_bulk.ndjson
```

`search_as_you_type` automatically generates shingle sub-fields (`videoTitle.suggest._2gram`, `._3gram`, `._index_prefix`) that let you prefix-match *any word* in the title, not just the first one:
```bash
curl "localhost:9200/songs/_search" -H "Content-Type: application/json" -d '{
  "query": {
    "multi_match": {
      "query": "kan",
      "type": "bool_prefix",
      "fields": ["videoTitle.suggest", "videoTitle.suggest._2gram", "videoTitle.suggest._3gram"]
    }
  }
}'
```
Confirmed: typing `"kan"` matches both "**Kan**ha..." (prefix of title) and "...Pan**ga**... **Kan**gana Ranaut..." (mid-title word) — something `match_phrase_prefix` cannot do.

## 9. Reorganize the project

Once the pipeline (steps 2–8) had been proven out manually via curl one-liners and inline Python snippets pasted into a terminal, the repo got restructured so the same pipeline is reproducible by reading the code instead of this doc:

- Source/raw/generated data moved into `data/` (was scattered at repo root).
- Scripts moved into `scripts/`, renamed for clarity: `playlist.py` → `fetch_youtube_playlist.py`, `singleVideo.py` → `fetch_youtube_video.py`.
- The inline conversion/load/mapping snippets from steps 5 and 8 became real, reusable scripts: `build_bulk_ndjson.py`, `load_songs_index.sh`, `enable_autocomplete.sh`.
- `songs.ndjson` (the dead-end intermediate from step 4) was deleted — it had no consumer once `songs_bulk.ndjson` existed.
- Added `.gitignore` so generated artifacts (`data/songs_bulk.ndjson`, `data/youtube_errors.log`) don't get committed — only `data/songs.json` (the curated source) is tracked.
- Added context comments to `docker-compose.yml` and each script explaining non-obvious choices (why security is disabled, why two different YouTube-scraping approaches exist, why `_id = videoId`, etc.) instead of relying on this doc being read first.

## Where things stand

- Elasticsearch index `songs`: 96 documents, dynamic mapping + one custom `search_as_you_type` field.
- All 4 planned query phases (keyword search, bool, filter, range, autocomplete) verified against real data.
- Pipeline is now scripted end-to-end: `docker compose up -d` → `scripts/load_songs_index.sh` → (optional) `scripts/enable_autocomplete.sh`.
- No application layer yet — everything so far is direct Elasticsearch API access (curl / Kibana Dev Tools Console). A Spring Boot (or similar) API layer is a separate, not-yet-started piece — see the note in [USER_GUIDE.md](USER_GUIDE.md#whats-not-built-yet).

## Files in this repo

| File | Purpose |
|---|---|
| `docker-compose.yml` | Elasticsearch + Kibana, single-node, no auth |
| `scripts/fetch_youtube_playlist.py` | Scrapes a YouTube playlist into `data/<playlist_id>.json` via `yt_dlp` |
| `scripts/fetch_youtube_video.py` | Quick single-video metadata scrape via HTML regex (no `yt_dlp`) |
| `scripts/build_bulk_ndjson.py` | `data/songs.json` → `data/songs_bulk.ndjson` |
| `scripts/load_songs_index.sh` | Bulk-loads `data/songs_bulk.ndjson` into the `songs` index |
| `scripts/enable_autocomplete.sh` | Adds the `search_as_you_type` field + reindexes |
| `data/songs.json` | Raw scraped data (100 records, pretty-printed array, 4 duplicate `videoId`s) — tracked in git |
| `data/songs_bulk.ndjson` | Bulk-API-ready file (`{"index":...}` + doc pairs) — generated, gitignored |
| `data/youtube_errors.log` | Per-video scrape failures from `fetch_youtube_playlist.py`, if any — generated, gitignored |
