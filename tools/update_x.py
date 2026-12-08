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
GALLERY_FILE = Path("media/index.html")
GALLERY_URL = "https://jinzurei.github.io/jinzurei/media/"
FX_URL = "https://api.fxtwitter.com/status/{}"
MAX_RECENT = 10
GIF_WIDTH = 400
GIF_FPS = 10
GIF_MAX_SECONDS = 6
CARD_MEDIA_WIDTH = 360
CARD_TEXT_LIMIT = 220
SLIDESHOW_SECONDS = 2.5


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
            "split[s0][s1];[s0]palettegen=max_colors=96[p];[s1][p]paletteuse=dither=bayer"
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


def slideshow_gif(tweet, photos):
    """Combine a multi-photo post into one auto-cycling slideshow GIF
    (GitHub markdown cannot do click-through carousels - no JS/CSS).
    Frames are letterboxed onto the theme background."""
    status_id = tweet.get("id") or ""
    if not status_id:
        return None
    out = MEDIA_DIR / f"{status_id}_photos.gif"
    if out.exists():
        return str(out)
    tmp_imgs = []
    try:
        MEDIA_DIR.mkdir(parents=True, exist_ok=True)
        inputs, filters, labels = [], [], []
        for i, p in enumerate(photos[:4]):
            img = MEDIA_DIR / f"{status_id}_{i}.jpg"
            img.write_bytes(fetch(p["url"], timeout=60))
            tmp_imgs.append(img)
            inputs += ["-loop", "1", "-t", str(SLIDESHOW_SECONDS), "-i", str(img)]
            filters.append(
                f"[{i}:v]scale=400:400:force_original_aspect_ratio=decrease,"
                f"pad=400:400:(ow-iw)/2:(oh-ih)/2:color=0x0D1117,setsar=1,fps={GIF_FPS}[v{i}]"
            )
            labels.append(f"[v{i}]")
        n = len(labels)
        fc = (
            ";".join(filters)
            + f";{''.join(labels)}concat=n={n}:v=1:a=0,"
            "split[s0][s1];[s0]palettegen=max_colors=96[p];[s1][p]paletteuse=dither=bayer"
        )
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", fc, str(out)],
            check=True, timeout=180,
        )
        return str(out)
    except Exception as e:
        print(f"warning: slideshow conversion failed for {status_id}: {e}")
        return None
    finally:
        for img in tmp_imgs:
            img.unlink(missing_ok=True)


def media_imgs(tweet, width, max_imgs):
    out = []
    media = tweet.get("media") or {}
    photos = media.get("photos") or []
    videos = media.get("videos") or []
    if len(photos) >= 2 and not videos:
        gif = slideshow_gif(tweet, photos)
        if gif:
            USED_MEDIA.append(gif)
            return [f'<a href="{tweet["url"]}"><img src="{gif}" width="{width}"/></a>']
    for p in photos[:max_imgs]:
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


def card_parts(tweet):
    """The four rows of one post card: title bar, text, media, stats."""
    author = tweet.get("author") or {}
    url = tweet["url"]
    name = author.get("name") or "Jin"
    avatar = author.get("avatar_url")
    date = fmt_date(tweet.get("created_at", ""))
    header = f'**[{name}]({url})** · [{date}]({url})'
    if avatar:
        header = f'[<img src="{avatar}" width="26"/>]({url}) ' + header
    text = squash(tweet.get("text"), CARD_TEXT_LIMIT).replace("|", "\\|")
    media = "<br>".join(media_imgs(tweet, CARD_MEDIA_WIDTH, 2))
    stats = (
        f'<sub>[View post]({url}) · {tweet.get("likes", 0)} likes'
        f' · {tweet.get("retweets", 0)} reposts</sub>'
    )
    return header, text, media, stats


def render_card_table(tweets):
    """Render 1-2 posts as a table: the shaded header row is each card's
    window title bar; rows below are text / media / stats, one column
    per post, so two posts sit side by side."""
    cols = [card_parts(t) for t in tweets]

    def row(i):
        return "| " + " | ".join(c[i] for c in cols) + " |"

    lines = [row(0), "| --- " * len(cols) + "|", row(1)]
    if any(c[2].strip() for c in cols):
        lines.append(row(2))
    lines.append(row(3))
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


GALLERY_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>Jin · X Highlights Gallery</title>
<style>
:root { --bg:#0d1117; --panel:#161b22; --border:#30363d; --text:#f0f6fc; --muted:#8b949e; --teal:#2DD4BF; --ember:#F26B3A; }
* { box-sizing: border-box; }
body { background:var(--bg); color:var(--text); font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace; margin:0 auto; padding:2rem 1rem; max-width:860px; }
h1 { background:linear-gradient(90deg,var(--ember),var(--teal)); -webkit-background-clip:text; background-clip:text; color:transparent; margin:0 0 .25rem; }
.sub { color:var(--muted); margin-top:0; }
h2 { color:var(--ember); border-bottom:1px solid var(--border); padding-bottom:.3rem; margin-top:2rem; }
a { color:var(--teal); }
.card { background:var(--panel); border:1px solid var(--border); border-radius:10px; margin:1rem 0; overflow:hidden; }
.head { padding:.6rem .9rem; border-bottom:1px solid var(--border); display:flex; gap:.5rem; align-items:center; font-size:.9rem; }
.head img { border-radius:50%; }
.muted { color:var(--muted); }
.body { padding:.9rem; line-height:1.45; white-space:pre-wrap; }
.media { position:relative; }
.strip { display:flex; overflow-x:auto; scroll-snap-type:x mandatory; scrollbar-width:none; }
.strip::-webkit-scrollbar { display:none; }
.strip > * { flex:0 0 100%; scroll-snap-align:center; }
.strip img, .strip video { width:100%; display:block; background:#010409; }
button.nav { position:absolute; top:50%; transform:translateY(-50%); background:rgba(13,17,23,.75); color:var(--teal); border:1px solid var(--border); border-radius:50%; width:38px; height:38px; cursor:pointer; font-size:20px; line-height:1; }
button.nav:hover { border-color:var(--teal); }
.prev { left:10px; } .next { right:10px; }
.dots { text-align:center; padding:.45rem 0; }
.dots span { display:inline-block; width:8px; height:8px; margin:0 4px; border-radius:50%; background:var(--border); cursor:pointer; }
.dots span.on { background:var(--teal); }
.meta { padding:.55rem .9rem; border-top:1px solid var(--border); color:var(--muted); font-size:.82rem; }
footer { color:var(--muted); margin-top:2.5rem; font-size:.85rem; text-align:center; }
</style>
</head>
<body>
<h1>X Highlights</h1>
<p class="sub">Interactive gallery for <a href="https://github.com/jinzurei">github.com/jinzurei</a> - arrows, swipe, and real video playback. Regenerated hourly from highlights.txt.</p>
__CONTENT__
<footer><a href="https://github.com/jinzurei/jinzurei">profile repo</a> · <a href="https://x.com/jinzurei/highlights">highlights on X</a></footer>
<script>
document.querySelectorAll('.card').forEach(function (card) {
  var strip = card.querySelector('.strip');
  if (!strip || strip.children.length < 2) return;
  var items = strip.children.length;
  var prev = card.querySelector('.prev');
  var next = card.querySelector('.next');
  var dots = card.querySelectorAll('.dots span');
  function current() { return Math.round(strip.scrollLeft / strip.clientWidth); }
  function go(i) {
    var idx = ((i % items) + items) % items;
    strip.scrollTo({ left: idx * strip.clientWidth, behavior: 'smooth' });
  }
  if (prev) prev.addEventListener('click', function () { go(current() - 1); });
  if (next) next.addEventListener('click', function () { go(current() + 1); });
  dots.forEach(function (d, i) { d.addEventListener('click', function () { go(i); }); });
  strip.addEventListener('scroll', function () {
    dots.forEach(function (d, i) { d.classList.toggle('on', i === current()); });
  });
});
</script>
</body>
</html>
"""


def render_gallery(groups_tweets):
    """Write media/index.html: an interactive gallery of the highlight
    posts with real arrow/swipe carousels and <video> playback - all the
    things GitHub markdown sanitizes away."""
    import html as H

    sections = []
    for name, tweets in groups_tweets:
        cards = []
        for t in tweets:
            author = t.get("author") or {}
            media_items = []
            m = t.get("media") or {}
            for p in m.get("photos") or []:
                media_items.append(f'<img src="{p["url"]}" alt="post media"/>')
            for v in m.get("videos") or []:
                src = v.get("url") or ""
                poster = v.get("thumbnail_url") or ""
                media_items.append(
                    f'<video controls playsinline preload="metadata" '
                    f'poster="{poster}" src="{src}"></video>'
                )
            strip = ""
            if media_items:
                nav = ""
                if len(media_items) > 1:
                    dots = "".join(
                        f'<span class="{"on" if i == 0 else ""}"></span>'
                        for i in range(len(media_items))
                    )
                    nav = (
                        '<button class="nav prev" aria-label="previous">&#8249;</button>'
                        '<button class="nav next" aria-label="next">&#8250;</button>'
                        f'<div class="dots">{dots}</div>'
                    )
                strip = f'<div class="media"><div class="strip">{"".join(media_items)}</div>{nav}</div>'
            text = H.escape(" ".join((t.get("text") or "").split()))
            stats = f'{t.get("likes", 0)} likes · {t.get("retweets", 0)} reposts'
            cards.append(
                f'<div class="card">\n'
                f'<div class="head"><img src="{author.get("avatar_url", "")}" width="28" alt=""/>'
                f'<strong>{H.escape(author.get("name") or "Jin")}</strong>'
                f'<span class="muted">@{H.escape(author.get("screen_name") or "jinzurei")}'
                f' · {fmt_date(t.get("created_at", ""))}</span></div>\n'
                f'<div class="body">{text}</div>\n{strip}\n'
                f'<div class="meta"><a href="{t["url"]}">View on X</a> · {stats}</div>\n</div>'
            )
        if cards:
            heading = H.escape(name) if name else "Highlights"
            sections.append(f"<h2>{heading}</h2>\n" + "\n".join(cards))

    GALLERY_FILE.parent.mkdir(parents=True, exist_ok=True)
    GALLERY_FILE.write_text(GALLERY_TEMPLATE.replace("__CONTENT__", "\n".join(sections)))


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


def is_bare_link(text):
    """True for posts that are just a link to another post (quote tweets
    posted as a bare 'Original post: <url>' style link)."""
    t = re.sub(r"https?://\S+", "", text or "")
    t = t.replace("Original post:", "").strip()
    return not t


def read_highlight_groups():
    """Parse highlights.txt into [(group_name, [urls]), ...]. Lines like
    '## Name' start a named project group; other comments are ignored."""
    groups = [(None, [])]
    if not HIGHLIGHTS_FILE.exists():
        return groups
    for line in HIGHLIGHTS_FILE.read_text().splitlines():
        line = line.strip()
        if line.startswith("## "):
            groups.append((line[3:].strip(), []))
        elif line and not line.startswith("#"):
            groups[-1][1].append(line)
    return [g for g in groups if g[1]]


def main():
    readme = README.read_text()

    groups = read_highlight_groups()
    highlight_ids = [sid for _, urls in groups for sid in (status_id_from(u) for u in urls) if sid]

    # Only pull the live feed when something needs it: the recent section
    # exists in the README, or highlights has no explicit URLs.
    need_feed = "<!-- X-RECENT:START -->" in readme or not highlight_ids
    feed_url = os.environ.get("X_RECENT_FEED_URL", "").strip()
    feed_tweets = []
    if need_feed and feed_url:
        try:
            ids = feed_status_ids(feed_url)
        except Exception as e:
            print(f"warning: could not read feed: {e}")
            ids = []
        for sid in ids:
            t = fx_status(sid)
            if t and not is_bare_link(t.get("text")):
                feed_tweets.append(t)
        print(f"feed: {len(feed_tweets)} own posts resolved")

    # Highlights: explicit groups from highlights.txt win; otherwise the
    # top 5 own posts by likes from the feed (auto-updating).
    if highlight_ids:
        parts = []
        groups_tweets = []
        for name, urls in groups:
            tweets = []
            for u in urls:
                sid = status_id_from(u)
                if not sid:
                    continue
                t = fx_status(sid)
                if t and not is_bare_link(t.get("text")):
                    tweets.append(t)
            if tweets:
                groups_tweets.append((name, tweets))
                tables = [
                    render_card_table(tweets[i : i + 2])
                    for i in range(0, len(tweets), 2)
                ]
                group_md = "\n\n".join(tables)
                if name:
                    group_md = f"#### {name}\n\n{group_md}"
                parts.append(group_md)
        body = "\n\n".join(parts) if parts else ""
        if groups_tweets:
            render_gallery(groups_tweets)
            print("gallery: rendered media/index.html")
    elif feed_tweets:
        top = sorted(feed_tweets, key=lambda t: t.get("likes") or 0, reverse=True)[:5]
        body = "\n\n".join(
            render_card_table(top[i : i + 2]) for i in range(0, len(top), 2)
        )
    else:
        body = ""
    if body:
        body += (
            f'\n\nMore at [@jinzurei](https://x.com/jinzurei/highlights)'
            f' · [interactive gallery ↗]({GALLERY_URL})'
        )
        readme = replace_section(readme, "X-HIGHLIGHTS", body)
        print("highlights: rendered")

    # Recent posts: newest first from the feed (only if the section exists).
    if feed_tweets and "<!-- X-RECENT:START -->" in readme:
        items = [render_recent(t) for t in feed_tweets[:MAX_RECENT]]
        recent_body = "\n\n---\n\n".join(items) + '\n\nMore at [@jinzurei](https://x.com/jinzurei)'
        readme = replace_section(readme, "X-RECENT", recent_body)
        print(f"recent: rendered {len(items)} posts")

    prune_media(USED_MEDIA)
    README.write_text(readme)


if __name__ == "__main__":
    main()
