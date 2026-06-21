# Scrapes a YouTube playlist (or a single video, if the URL has no playlist)
# into data/<id>.json using yt_dlp, which talks to YouTube's own metadata
# endpoints rather than scraping page HTML -- more robust than the regex
# approach in fetch_youtube_video.py, at the cost of the yt_dlp dependency.
#
# Output is NOT data/songs.json directly: that's the curated/renamed copy
# the rest of the pipeline (scripts/build_bulk_ndjson.py) reads from. Re-run
# this script to refresh raw data, then copy/rename the result over
# data/songs.json once you're happy with it.
import os
import json
import random
import time
import logging
from datetime import datetime
from urllib.parse import urlparse, parse_qs

import yt_dlp

VIDEO_URL = "https://www.youtube.com/watch?v=6u0TDGt2Bug&list=PLts4tK3mHyxahqqNUDeI44XUdeJANInvW"

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUT_DIR = os.path.join(REPO_ROOT, "data")
LOG_PATH = os.path.join(OUTPUT_DIR, "youtube_errors.log")
os.makedirs(OUTPUT_DIR, exist_ok=True)

logger = logging.getLogger("youtube")
logger.setLevel(logging.INFO)
_handler = logging.FileHandler(LOG_PATH, encoding="utf-8")
_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
logger.addHandler(_handler)


def to_metadata(info):
    upload_date = info.get("upload_date")  # "YYYYMMDD"
    published_at = None
    if upload_date:
        published_at = datetime.strptime(upload_date, "%Y%m%d").date().isoformat()

    categories = info.get("categories") or []

    return {
        "videoId": info["id"],
        "videoTitle": info.get("title"),
        "description": info.get("description"),
        "tags": info.get("tags", []),
        "channelTitle": info.get("channel") or info.get("uploader"),
        "channelId": info.get("channel_id"),
        "category": categories[0] if categories else None,
        "durationSeconds": info.get("duration"),
        "publishedAt": published_at,
    }


def get_video_metadata(video_id):
    opts = {"quiet": True, "no_warnings": True, "skip_download": True, "noplaylist": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"https://www.youtube.com/watch?v={video_id}", download=False)
    return to_metadata(info)


def get_playlist_video_ids(playlist_id):
    opts = {"quiet": True, "no_warnings": True, "skip_download": True, "extract_flat": "in_playlist"}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"https://www.youtube.com/playlist?list={playlist_id}", download=False)
    return [entry["id"] for entry in info.get("entries", []) if entry]


parsed_url = urlparse(VIDEO_URL)
query = parse_qs(parsed_url.query)
playlist_id = query.get("list", [None])[0]

if playlist_id:
    try:
        video_ids = get_playlist_video_ids(playlist_id)
    except Exception as e:
        logger.error(f"Failed to list videos for playlist {playlist_id}: {e}")
        raise

    songs = []
    total = len(video_ids)
    for index, video_id in enumerate(video_ids, start=1):
        print(f"Fetching {index}/{total}: {video_id}")
        try:
            songs.append(get_video_metadata(video_id))
        except Exception as e:
            logger.error(f"Failed to fetch metadata for video {video_id} (playlist {playlist_id}): {e}")

        if index < total:
            # Randomized delay to avoid tripping YouTube's rate limiting/bot detection.
            delay = random.uniform(0, 5)
            time.sleep(delay)

    output_path = os.path.join(OUTPUT_DIR, f"{playlist_id}.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(songs, f, indent=2, ensure_ascii=False)

    print(json.dumps(songs, indent=2))
    print(f"Saved {len(songs)}/{total} songs to {output_path}")
else:
    video_id = query.get("v", [None])[0]
    try:
        metadata = get_video_metadata(video_id)
    except Exception as e:
        logger.error(f"Failed to fetch metadata for video {video_id}: {e}")
        raise

    output_path = os.path.join(OUTPUT_DIR, f"{video_id}.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2, ensure_ascii=False)

    print(json.dumps(metadata, indent=2))
    print(f"Saved metadata to {output_path}")
