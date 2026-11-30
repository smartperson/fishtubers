#!/usr/bin/env python3
"""Fetch past livestreams for the channels in channels.yaml and print leaderboards.

Usage: python3 fetch.py [--days 180]
Writes raw data to data/streams.json, and docs/data.js + docs/logos/ for the web page.
"""
import argparse
import html
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
import yaml

ROOT = Path(__file__).parent
API = "https://www.googleapis.com/youtube/v3"


def load_key():
    key = os.environ.get("YOUTUBE_API_KEY")
    env = ROOT / ".env"
    if not key and env.exists():
        for line in env.read_text().splitlines():
            if line.startswith("YOUTUBE_API_KEY="):
                key = line.split("=", 1)[1].strip()
    if not key:
        raise SystemExit("Set YOUTUBE_API_KEY in .env or the environment")
    return key


def get(key, endpoint, **params):
    r = requests.get(f"{API}/{endpoint}", params={**params, "key": key}, timeout=30)
    if not r.ok:
        raise SystemExit(f"{endpoint} failed: {r.status_code} {r.text[:300]}")
    return r.json()


def parse_time(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def resolve_channel(key, handle):
    handle = handle if handle.startswith("@") else "@" + handle
    data = get(key, "channels", part="snippet,contentDetails", forHandle=handle)
    if not data.get("items"):
        raise SystemExit(f"Channel not found: {handle}")
    ch = data["items"][0]
    return {
        "id": ch["id"],
        "handle": handle,
        "title": ch["snippet"]["title"],
        "thumbnail": ch["snippet"]["thumbnails"].get("medium", ch["snippet"]["thumbnails"]["default"])["url"],
        "uploads": ch["contentDetails"]["relatedPlaylists"]["uploads"],
    }


def recent_video_ids(key, playlist, cutoff):
    """Page the uploads playlist (newest first) until videos are older than cutoff."""
    ids, page = [], None
    # Small margin: a stream's publish date can precede its actual start.
    margin = cutoff - timedelta(days=2)
    while True:
        data = get(key, "playlistItems", part="contentDetails", playlistId=playlist,
                   maxResults=50, **({"pageToken": page} if page else {}))
        old = False
        for it in data["items"]:
            published = it["contentDetails"].get("videoPublishedAt")
            if published and parse_time(published) < margin:
                old = True
                continue
            ids.append(it["contentDetails"]["videoId"])
        page = data.get("nextPageToken")
        if old or not page:
            return ids


def iso_duration_seconds(d):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    if not m:
        return 0
    days, h, mi, s = (int(x or 0) for x in m.groups())
    return days * 86400 + h * 3600 + mi * 60 + s


def streams_for(key, channel, cutoff):
    ids = recent_video_ids(key, channel["uploads"], cutoff)
    streams = []
    for i in range(0, len(ids), 50):
        data = get(key, "videos", part="snippet,liveStreamingDetails,contentDetails",
                   id=",".join(ids[i:i + 50]))
        for v in data["items"]:
            live = v.get("liveStreamingDetails")
            if not live or "actualStartTime" not in live or "actualEndTime" not in live:
                continue  # not a livestream, or still live / never started
            start, end = parse_time(live["actualStartTime"]), parse_time(live["actualEndTime"])
            if start < cutoff:
                continue
            streams.append({
                "video_id": v["id"],
                "title": v["snippet"]["title"],
                "start": live["actualStartTime"],
                "end": live["actualEndTime"],
                "seconds": int((end - start).total_seconds()),
                "video_seconds": iso_duration_seconds(v["contentDetails"].get("duration")),
            })
    return streams


def write_site(payload):
    """Write docs/data.js (loadable from file:// too) and download channel logos."""
    site = ROOT / "docs"
    logos = site / "logos"
    logos.mkdir(parents=True, exist_ok=True)
    channels = []
    for c in payload["channels"]:
        logo = f"logos/{c['id']}.jpg"
        try:
            r = requests.get(c["thumbnail"], timeout=30)
            r.raise_for_status()
            (site / logo).write_bytes(r.content)
        except requests.RequestException as e:
            print(f"logo download failed for {c['title']}: {e}")
            logo = None
        channels.append({
            "id": c["id"], "handle": c["handle"], "title": c["title"].strip(), "logo": logo,
            "streams": [{k: s[k] for k in ("video_id", "title", "start", "seconds")}
                        for s in c["streams"]],
        })
    data = {"generated": payload["generated"], "days": payload["days"], "channels": channels}
    (site / "data.js").write_text("window.STREAM_DATA = " + json.dumps(data) + ";\n")
    update_meta(site / "index.html", payload)


def update_meta(index, payload, days=30):
    """Rewrite the static link-preview description and bust the og:image cache."""
    cutoff = datetime.fromisoformat(payload["generated"]) - timedelta(days=days)
    rows = sorted(
        ((sum(s["seconds"] for s in c["streams"] if parse_time(s["start"]) >= cutoff),
          sum(1 for s in c["streams"] if parse_time(s["start"]) >= cutoff),
          c["title"].strip()) for c in payload["channels"]),
        reverse=True)
    def hm(sec):
        m = round(sec / 60)  # round like the web page does
        return f"{m // 60}h {m % 60:02d}m"
    if rows and rows[0][0] > 0:
        desc = f"{rows[0][2]} leads the last {days} days with {hm(rows[0][0])} live across {rows[0][1]} streams."
        if len(rows) > 1:
            desc += f" {rows[1][2]} is 2nd with {hm(rows[1][0])}."
    else:
        desc = f"Nobody streamed in the last {days} days."
    desc += f" Leaderboards and 6-month trends for {len(rows)} fishkeeping YouTubers."
    desc = html.escape(desc, quote=True)
    version = re.sub(r"\D", "", payload["generated"])[:12]

    text = index.read_text()
    text = re.sub(r'(<meta (?:name="description"|property="og:description") content=")[^"]*(")',
                  lambda m: m.group(1) + desc + m.group(2), text)
    text = re.sub(r'(og\.png\?v=)[^"]*', lambda m: m.group(1) + version, text)
    index.write_text(text)


def fmt(sec):
    h, m = divmod(sec // 60, 60)
    return f"{h}h{m:02d}m"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=180)
    args = ap.parse_args()

    key = load_key()
    handles = yaml.safe_load((ROOT / "channels.yaml").read_text())["channels"]
    cutoff = datetime.now(timezone.utc) - timedelta(days=args.days)

    results = []
    for h in handles:
        ch = resolve_channel(key, h)
        ch["streams"] = streams_for(key, ch, cutoff)
        results.append(ch)
        print(f"{ch['title']}: {len(ch['streams'])} streams")

    out = ROOT / "data" / "streams.json"
    out.parent.mkdir(exist_ok=True)
    payload = {"generated": datetime.now(timezone.utc).isoformat(),
               "days": args.days, "channels": results}
    out.write_text(json.dumps(payload, indent=2))
    write_site(payload)

    boards = {
        "Most streams": lambda c: (len(c["streams"]), str(len(c["streams"]))),
        "Total time live": lambda c: (t := sum(s["seconds"] for s in c["streams"]), fmt(t)),
        "Longest single stream": lambda c: (t := max((s["seconds"] for s in c["streams"]), default=0), fmt(t)),
    }
    for name, fn in boards.items():
        print(f"\n== {name} (last {args.days} days) ==")
        ranked = sorted(results, key=lambda c: fn(c)[0], reverse=True)
        for i, c in enumerate(ranked, 1):
            print(f"{i:>2}. {c['title']:<30} {fn(c)[1]}")


if __name__ == "__main__":
    main()
