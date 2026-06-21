# Converts data/songs.json (a pretty-printed JSON array) into
# data/songs_bulk.ndjson: the action+document pair format required by
# Elasticsearch's _bulk API (https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-bulk).
#
# Plain NDJSON (one doc per line, no action line) is NOT enough for _bulk --
# each document needs a preceding {"index": {...}} line naming the target
# index/id. Kibana's "Upload file" UI also can't be pointed at songs.json
# directly: its format auto-detector misreads pretty-printed multi-line JSON
# as a log format and tries to parse it line-by-line with Grok. Going
# through _bulk sidesteps that entirely.
#
# _id is set to videoId so re-running this + the load script is idempotent
# (reloading overwrites the same docs instead of duplicating them). Source
# data has a handful of duplicate videoIds -- that's expected, see docs/BUILD_LOG.md.
import json
import os

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(os.path.dirname(SCRIPT_DIR), "data")
SOURCE_PATH = os.path.join(DATA_DIR, "songs.json")
OUTPUT_PATH = os.path.join(DATA_DIR, "songs_bulk.ndjson")
INDEX_NAME = "songs"


def main():
    with open(SOURCE_PATH, encoding="utf-8") as f:
        songs = json.load(f)

    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        for song in songs:
            action = {"index": {"_index": INDEX_NAME, "_id": song["videoId"]}}
            f.write(json.dumps(action, ensure_ascii=False) + "\n")
            f.write(json.dumps(song, ensure_ascii=False) + "\n")

    print(f"Wrote {len(songs)} records to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
