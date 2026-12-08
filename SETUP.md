# Profile README setup

This repo (`jinzurei/jinzurei`) is the GitHub profile README. The two X
(Twitter) sections are pre-populated with real posts scraped from the public
timeline, and are refreshed hourly by GitHub Actions once the RSS feeds are
connected (see below). X's Highlights tab requires login to view
programmatically, so the highlights section is curated from the pinned post
and strongest public posts until a feed takes over.

## One-time setup for the live X feeds

X does not offer a free public API/RSS for timelines, so the workflows read an
RSS feed of the account. Creating the feed takes about 2 minutes:

1. Go to <https://rss.app> (free tier works) and create two feeds:
   - **Recent posts:** source URL `https://x.com/jinzurei`
   - **Highlights:** source URL `https://x.com/jinzurei/highlights`
   (Any X→RSS bridge works; RSSHub or a self-hosted Nitter instance are
   alternatives.)
2. In this repo, go to **Settings → Secrets and variables → Actions →
   Variables** and add two *repository variables*:
   - `X_RECENT_FEED_URL` - the RSS URL of the timeline feed
   - `X_HIGHLIGHTS_FEED_URL` - the RSS URL of the highlights feed
3. Run each workflow once by hand: **Actions → Update latest X posts → Run
   workflow** (same for highlights). After that they refresh on their own
   every hour.

Until the variables are set, the workflows skip themselves and the README
shows placeholder text - nothing breaks.

## Files

- `README.md` - the profile page itself
- `.github/workflows/x-recent.yml` - hourly refresh of the 10 most recent posts
- `.github/workflows/x-highlights.yml` - hourly refresh of highlighted posts

## Theme notes

All colors sit on GitHub dark mode backgrounds (`#0d1117`) with a custom
two-tone palette sampled from the profile picture's heterochromia: teal
`#2DD4BF` and ember orange `#F26B3A`, with near-white `#f0f6fc` text. Cards come from
[github-readme-stats](https://github.com/anuraghazra/github-readme-stats)
(`github_dark` theme), [streak-stats](https://github.com/DenverCoder1/github-readme-streak-stats),
[readme-typing-svg](https://github.com/DenverCoder1/readme-typing-svg),
[capsule-render](https://github.com/kyechan99/capsule-render), and
[shields.io](https://shields.io/) badges flattened onto the `#0d1117` base.
