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
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

README = Path("README.md")
HIGHLIGHTS_FILE = Path("highlights.txt")
FX_URL = "https://api.fxtwitter.com/status/{}"
MAX_RECENT = 10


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


def media_imgs(tweet, width, max_imgs):
    out = []
    media = tweet.get("media") or {}
    for p in (media.get("photos") or [])[:max_imgs]:
        out.append(f'<a href="{tweet["url"]}"><img src="{p["url"]}" width="{width}"/></a>')
    for v in (media.get("videos") or [])[: max_imgs - len(out)]:
        thumb = v.get("thumbnail_url")
        if thumb:
            out.append(f'<a href="{tweet["url"]}"><img src="{thumb}" width="{width}"/></a>')
    return out


def render_highlight(tweet):
    lines = [f'- {squash(tweet.get("text"))}']
    imgs = media_imgs(tweet, 420, 2)
    if imgs:
        lines.append(f'  <br>{" ".join(imgs)}')
    stats = f'{tweet.get("likes", 0)} likes · {tweet.get("retweets", 0)} reposts · {fmt_date(tweet.get("created_at", ""))}'
    lines.append(f'  <br><sub><a href="{tweet["url"]}">View post</a> · {stats}</sub>')
    return "\n".join(lines)


def render_recent(tweet):
    line = f'- {squash(tweet.get("text"), 180)} - [{fmt_date(tweet.get("created_at", ""))}]({tweet["url"]})'
    imgs = media_imgs(tweet, 300, 1)
    if imgs:
        line += f'\n  <br>{" ".join(imgs)}'
    return line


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
    if highlight_ids:
        blocks = []
        for sid in highlight_ids:
            t = fx_status(sid)
            if t:
                blocks.append(render_highlight(t))
        if blocks:
            body = "\n\n".join(blocks) + '\n\nMore at [@jinzurei](https://x.com/jinzurei/highlights)'
            readme = replace_section(readme, "X-HIGHLIGHTS", body)
            print(f"highlights: rendered {len(blocks)} posts")
    else:
        print("highlights.txt has no post URLs - leaving section as-is")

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
            body = "\n".join(items) + '\n\nMore at [@jinzurei](https://x.com/jinzurei)'
            readme = replace_section(readme, "X-RECENT", body)
            print(f"recent: rendered {len(items)} posts")
    else:
        print("X_RECENT_FEED_URL not set - leaving recent section as-is")

    README.write_text(readme)


if __name__ == "__main__":
    main()
