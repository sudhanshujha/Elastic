# Quick-and-dirty single-video lookup: scrapes the watch page HTML and pulls
# the embedded ytInitialPlayerResponse JSON blob via regex, instead of using
# yt_dlp like fetch_youtube_playlist.py does. No extra dependency, but it's
# fragile -- breaks if YouTube renames/restructures that inline blob. Use
# fetch_youtube_playlist.py (pass a single video URL, no &list=) for anything
# that needs to be reliable.
import re
import json
import requests

VIDEO_URL = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"

response = requests.get(
    VIDEO_URL,
    headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
    },
)

match = re.search(r"var ytInitialPlayerResponse\s*=\s*({.+?});\s*var", response.text, re.DOTALL)
data = json.loads(match.group(1))
details = data["videoDetails"]

print(details["title"])      # video title
print(details["viewCount"])  # view count as string
print(details["author"])     # channel name