# Elastic Song Search Sandbox

A small Elasticsearch + Kibana setup loaded with real YouTube song metadata, used to learn/test search, filtering, and autocomplete query patterns.

- **New here? Want to run it yourself?** → [docs/USER_GUIDE.md](docs/USER_GUIDE.md)
- **Want to know what was built and why, step by step?** → [docs/BUILD_LOG.md](docs/BUILD_LOG.md)

## Layout

```text
docker-compose.yml         Elasticsearch + Kibana, single-node, no auth (local only)
data/
  songs.json                Source data: scraped YouTube song metadata (tracked in git)
  songs_bulk.ndjson          Generated: _bulk-ready NDJSON (gitignored, rebuild from songs.json)
scripts/
  fetch_youtube_playlist.py  Scrape a playlist (or single video) into data/<id>.json via yt_dlp
  fetch_youtube_video.py     Quick single-video scrape via HTML regex (no yt_dlp dependency)
  build_bulk_ndjson.py       data/songs.json -> data/songs_bulk.ndjson
  load_songs_index.sh        Bulk-loads data/songs_bulk.ndjson into the "songs" index
  enable_autocomplete.sh     Adds the search_as_you_type field + reindexes
docs/
  BUILD_LOG.md               What was built, in order, and why
  USER_GUIDE.md               How to run it and example queries
```

## Quick start

```bash
docker compose up -d
./scripts/load_songs_index.sh
```

Kibana: http://localhost:5601 · Elasticsearch: http://localhost:9200 (no auth — local use only)

See [docs/USER_GUIDE.md](docs/USER_GUIDE.md) for example search/filter/autocomplete queries.
