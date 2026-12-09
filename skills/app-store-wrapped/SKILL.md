---
name: app-store-wrapped
description: Make a shareable, animated "App Store Wrapped" for an iOS or macOS app - a 1080x1350 card and an optional 3-5 scene story (1080x1920), as MP4 videos and PNG images for X, LinkedIn, Instagram or Threads - for a week, a month, a year ("Wrapped 2026") or everything since launch, from official App Store Connect data - downloads trend, best month, where users come from, top referring app, next-day and day-7 return - in percentages only by default, so no volume is revealed. Use when the user asks for a "wrapped", "my year on the App Store", "a card to share", "a #buildinpublic image", "stats I can post", "my month in numbers", or the same in any language ("mon wrapped App Store", "mon année", "une carte à partager", "Bild zum Teilen", "tarjeta para compartir").
license: MIT
compatibility: Needs the app-store-audit skill installed next to this one (same parent folder) and its setup done. Python 3.9+ standard library. The MP4 and PNG files are saved by Chrome, Chromium, Edge or Brave (headless); without one, the HTML pages play the animation and save them in Chrome, Edge or Safari, and macOS Quick Look renders a static card.
allowed-tools:
  - Bash(python3 -I "${CLAUDE_SKILL_DIR}/../app-store-audit/scripts/audit.py" fetch *)
  - Bash(python3 -I "${CLAUDE_SKILL_DIR}/../app-store-audit/scripts/audit.py" wrapped *)
---

# App Store Wrapped

A short animated card (and, if wanted, a story) a developer can post: the headline number, three stats, the
source split and the downloads curve, for the period they choose. Type rises into place, numbers count up, the
curve draws itself, colour fields wipe between scenes. Built on the user's machine from their own App Store
Connect data; nothing is uploaded.

Answer in the user's language.

## Procedure

Run commands as `python3 -I "${CLAUDE_SKILL_DIR}/../app-store-audit/scripts/audit.py" <command>`
(if `${CLAUDE_SKILL_DIR}` is not substituted, use the `app-store-audit` folder next to this file).

1. Pick the period from the request: "this week" / "my week" → `--period week`; "my month", "November" →
   `--period month` or `--month 2026-11`; "my year", "Wrapped 2026" → `--period year` or `--year 2026`;
   "since launch", "all time" → `--period all`; otherwise the last 30 days (`--days 7|30|90`).
   Without an explicit date, week and month mean the last complete one, year means this year so far.
2. Ask once, unless the user already said: percentages only (the default, safe to post) or with counts
   (`--absolute`)? Never add counts on your own.
3. `fetch` (no configuration yet: do the app-store-audit skill's setup first, its step 1). For a year or
   "since launch" card, add `--only sales,ranks --sales-days 365` the first time:
   Sales reports go back 365 days but the default config keeps 90, and `ranks` saves the app's public release
   date (so the card can say "since launch" instead of "data since <date>").
4. `wrapped` with the period options, plus as needed `--story` (3 to 5 scenes, 1080x1920, about 25 s),
   `--lang fr` (default English), `--absolute` or `--percent-only`, `--accent "#RRGGBB"` (their brand colour;
   default `#FF4B1F`), `--no-video` (PNG only, faster), `--out <folder>`.
5. It prints the paths: the card (animated HTML page, MP4, PNG, static SVG), the story (HTML page, MP4, one
   PNG per scene), then the content as JSON. Show a PNG if the client can display images; otherwise give the
   paths, and say the MP4 is what to post for motion. Read the JSON back in one or two lines so the user
   knows what they are about to post, including any window note.
6. Offer a short post to go with it (under 280 characters as X counts them; check with the launch-post
   skill's `launch check` if it is installed), ending with `#buildinpublic`. Never post anything yourself.

## What the card shows, and when it does not

- The date line says when the data starts: "since launch" (the release date is inside the period), or
  "data since <date>" (the history on disk starts later than the period), and "so far" for a period that is
  not over. Analytics Reports only exist from the day they were requested, so the source split and the return
  rates often cover fewer days than the card: their own dates are printed next to them. Say so to the user.
- Headline, in this order of preference: share of new users from links in other apps when the top named
  referrer is an AI assistant and that share is at least 15 %; else the change in first-time downloads when
  it moved by 20 % or more; else the share from App Store search.
- Tiles: first-time downloads vs the previous period (only when the data covers both: the previous week,
  month or year, or the same days of it while the period is not over), the best month (year and all-time
  cards), next-day and day-7 return (only with at least `min_sample` devices), top three countries' share.
- The curve is a 7-day average (weekly totals for more than 120 days) indexed to its peak (peak = 100): it
  shows the shape, not the volume.
- Story: intro (the period, very large), headline, downloads over time with the best month, sources and
  return (100-dot grids), outro with the repo link. A scene without data is left out.
- Percentages only by default. Before suggesting the user posts it, check nothing on it reveals a count
  they did not want to share.
