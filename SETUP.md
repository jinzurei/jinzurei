# Profile README setup

This repo (`jinzurei/jinzurei`) is the GitHub profile README. The X
(Twitter) sections are rendered by `tools/update_x.py`, which runs hourly
via `.github/workflows/update-x.yml` and refreshes them with real post
text, images/video thumbnails, likes, and dates using the public fxtwitter
API (no X API key needed).

## X Highlights (curated, works now)

X's Highlights tab requires login to read programmatically, so the source
of truth is `highlights.txt` in this repo: one post URL per line. Edit it
(anything you add is rendered with full media on the next hourly run, or
immediately via Actions > Update X sections > Run workflow).

## Latest from X (automatic, already configured)

The recent-posts section reads an RSS feed of the timeline generated with
<https://keep.md/tools/twitter-rss-feed> (no account needed):

    https://keep.md/api/x-rss/jinzurei.xml?content=posts

It is stored in the repository variable `X_RECENT_FEED_URL` (Settings >
Secrets and variables > Actions > Variables). The workflow runs hourly and
renders the 10 newest posts with images/video thumbnails via the fxtwitter
API. Reposts of other people's posts are filtered out - only original
posts by @jinzurei appear.

Note: keep.md's free tier checks the X profile for new posts once every
24 hours, so a brand-new post can take up to a day to appear in the feed.
If the feed ever dies, create a fresh one at the same URL above (or any
X-to-RSS service) and update the variable.

## Files

- `README.md` - the profile page itself
- `highlights.txt` - curated post URLs for the X Highlights section
- `tools/update_x.py` - renders both X sections via the fxtwitter API
- `.github/workflows/update-x.yml` - hourly refresh
- `assets/terminal.svg` - the animated ASCII intro (SMIL, self-hosted)

## Theme notes

All colors sit on GitHub dark mode backgrounds (`#0d1117`) with a custom
two-tone palette sampled from the profile picture's heterochromia: teal
`#2DD4BF` and ember orange `#F26B3A`, with near-white `#f0f6fc` text.
Cards come from
[github-readme-stats](https://github.com/anuraghazra/github-readme-stats)
(mirrored instance, `github_dark` theme),
[streak-stats](https://github.com/DenverCoder1/github-readme-streak-stats),
[capsule-render](https://github.com/kyechan99/capsule-render), and
[shields.io](https://shields.io/) badges flattened onto the `#0d1117` base.
