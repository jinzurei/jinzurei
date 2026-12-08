#!/usr/bin/env python3
"""Update the X sections of README.md with real post text and media.

Data comes from the public fxtwitter API (no auth needed), which resolves
individual post URLs into text, photos, video thumbnails, and stats.

Highlights: rendered from highlights.txt (one post URL per line, curated by
the repo owner - the X Highlights tab requires login to read, so this file
is the source of truth).

Recent posts: rendered from an RSS feed of the timeline when the
X_RECENT_FEED_URL env var (repo variable) is set; otherwise the section is
left untouched.
"""

import json
import os
import re
import subprocess
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

README = Path("README.md")
HIGHLIGHTS_FILE = Path("highlights.txt")
MEDIA_DIR = Path("assets/x-media")
FX_URL = "https://api.fxtwitter.com/status/{}"
MAX_RECENT = 10
GIF_WIDTH = 420
GIF_FPS = 12
GIF_MAX_SECONDS = 8


def fetch(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fx_status(status_id):
    try:
        data = json.loads(fetch(FX_URL.format(status_id)))
        tweet = data.get("tweet")
        if not tweet:
            return None
        author = (tweet.get("author") or {}).get("screen_name", "")
        if author.lower() != "jinzurei":
            print(f"info: status {status_id} is by @{author} (repost) - skipped")
            return None
        return tweet
    except Exception as e:
        print(f"warning: could not resolve status {status_id}: {e}")
        return None


def status_id_from(url):
    m = re.search(r"/status(?:es)?/(\d+)", url)
    return m.group(1) if m else None


def fmt_date(created_at):
    try:
        dt = datetime.strptime(created_at, "%a %b %d %H:%M:%S %z %Y")
        return dt.strftime("%b %-d, %Y")
    except Exception:
        return created_at


def squash(text, limit=240):
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def gif_for_video(tweet, video):
    """Convert the post's video to a looping GIF committed in-repo (GitHub
    strips <video autoplay>, but GIFs autoplay as images). Returns the
    repo-relative path, or None on failure."""
    status_id = tweet.get("id") or ""
    if not status_id:
        return None
    out = MEDIA_DIR / f"{status_id}.gif"
    if out.exists():
        return str(out)
    src = video.get("url")
    if not src:
        formats = [f for f in (video.get("formats") or []) if f.get("container") == "mp4"]
        if formats:
            src = formats[0]["url"]
    if not src:
        return None
    try:
        MEDIA_DIR.mkdir(parents=True, exist_ok=True)
        tmp = MEDIA_DIR / f"{status_id}.mp4"
        tmp.write_bytes(fetch(src, timeout=60))
        vf = (
            f"fps={GIF_FPS},scale={GIF_WIDTH}:-1:flags=lanczos,"
            "split[s0][s1];[s0]palettegen=max_colors=128[p];[s1][p]paletteuse=dither=bayer"
        )
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", str(tmp),
             "-t", str(GIF_MAX_SECONDS), "-vf", vf, str(out)],
            check=True, timeout=120,
        )
        tmp.unlink()
        return str(out)
    except Exception as e:
        print(f"warning: GIF conversion failed for {status_id}: {e}")
        return None


def prune_media(used):
    if not MEDIA_DIR.exists():
        return
    for f in MEDIA_DIR.iterdir():
        if f.suffix in (".gif", ".mp4") and str(f) not in used:
            print(f"pruning stale media: {f}")
            f.unlink()


USED_MEDIA = []


def media_imgs(tweet, width, max_imgs):
    out = []
    media = tweet.get("media") or {}
    for p in (media.get("photos") or [])[:max_imgs]:
        out.append(f'<a href="{tweet["url"]}"><img src="{p["url"]}" width="{width}"/></a>')
    for v in (media.get("videos") or [])[: max_imgs - len(out)]:
        gif = gif_for_video(tweet, v)
        if gif:
            USED_MEDIA.append(gif)
            out.append(f'<a href="{tweet["url"]}"><img src="{gif}" width="{width}"/></a>')
            continue
        thumb = v.get("thumbnail_url")
        if thumb:
            out.append(f'<a href="{tweet["url"]}"><img src="{thumb}" width="{width}"/></a>')
    return out


def render_highlight(tweet):
    lines = [f'> {squash(tweet.get("text"))}']
    imgs = media_imgs(tweet, 420, 2)
    if imgs:
        lines.append("")
        lines.append(" ".join(imgs))
    stats = f'{tweet.get("likes", 0)} likes · {tweet.get("retweets", 0)} reposts · {fmt_date(tweet.get("created_at", ""))}'
    lines.append("")
    lines.append(f'<sub><a href="{tweet["url"]}">View post</a> · {stats}</sub>')
    return "\n".join(lines)


def render_recent(tweet):
    lines = [
        f'**[{fmt_date(tweet.get("created_at", ""))}]({tweet["url"]})** · {squash(tweet.get("text"), 180)}'
    ]
    imgs = media_imgs(tweet, 300, 1)
    if imgs:
        lines.append("")
        lines.append(" ".join(imgs))
    return "\n".join(lines)


def replace_section(readme, tag, body):
    pattern = re.compile(
        rf"(<!-- {tag}:START -->\n).*?(\n<!-- {tag}:END -->)", re.DOTALL
    )
    return pattern.sub(rf"\g<1>{body}\g<2>", readme)


def feed_status_ids(feed_url):
    raw = fetch(feed_url)
    root = ET.fromstring(raw)
    links = []
    for item in root.iter("item"):
        link = item.findtext("link") or ""
        links.append(link)
    if not links:  # Atom
        ns = {"a": "http://www.w3.org/2005/Atom"}
        for entry in root.iter("{http://www.w3.org/2005/Atom}entry"):
            link_el = entry.find("a:link", ns)
            if link_el is not None and link_el.get("href"):
                links.append(link_el.get("href"))
    ids = []
    for link in links:
        sid = status_id_from(link)
        if sid and sid not in ids:
            ids.append(sid)
    return ids[:MAX_RECENT]


def main():
    readme = README.read_text()

    # Highlights from highlights.txt
    urls = []
    if HIGHLIGHTS_FILE.exists():
        for line in HIGHLIGHTS_FILE.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                urls.append(line)
    highlight_ids = [sid for sid in (status_id_from(u) for u in urls) if sid]
    blocks = []
    for sid in highlight_ids:
        t = fx_status(sid)
        if t:
            blocks.append(render_highlight(t))
    if blocks:
        body = "\n\n---\n\n".join(blocks) + '\n\nMore at [@jinzurei](https://x.com/jinzurei/highlights)'
        readme = replace_section(readme, "X-HIGHLIGHTS", body)
        print(f"highlights: rendered {len(blocks)} posts")
    else:
        body = '*Add post URLs to `highlights.txt` and they will appear here - in the meantime, see [@jinzurei](https://x.com/jinzurei/highlights) on X.*'
        readme = replace_section(readme, "X-HIGHLIGHTS", body)
        print("highlights.txt has no post URLs - wrote placeholder")

    # Recent posts from RSS feed, when configured
    feed_url = os.environ.get("X_RECENT_FEED_URL", "").strip()
    if feed_url:
        try:
            ids = feed_status_ids(feed_url)
        except Exception as e:
            print(f"warning: could not read feed: {e}")
            ids = []
        items = []
        for sid in ids:
            t = fx_status(sid)
            if t:
                items.append(render_recent(t))
        if items:
            body = "\n\n---\n\n".join(items) + '\n\nMore at [@jinzurei](https://x.com/jinzurei)'
            readme = replace_section(readme, "X-RECENT", body)
            print(f"recent: rendered {len(items)} posts")
    else:
        print("X_RECENT_FEED_URL not set - leaving recent section as-is")

    prune_media(USED_MEDIA)
    README.write_text(readme)


if __name__ == "__main__":
    main()
