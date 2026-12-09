---
name: app-store-wrapped
description: Make a shareable "App Store Wrapped" card for an iOS or macOS app (HTML, SVG and a 1080x1350 PNG for X, LinkedIn, Instagram or Threads) from official App Store Connect data - downloads trend, where users come from, top referring app, next-day and day-7 return - in percentages only by default, so no volume is revealed. Use when the user asks for a "wrapped", "a card to share", "a #buildinpublic image", "stats I can post", "my month in numbers", or the same in any language ("une carte à partager", "mon wrapped App Store", "Bild zum Teilen", "tarjeta para compartir").
license: MIT
compatibility: Needs the app-store-audit skill installed next to this one (same parent folder) and its setup done. Python 3.9+ standard library. The PNG needs Chrome, Chromium, Edge or Brave (headless) or macOS Quick Look; otherwise the HTML page has a Save PNG button.
allowed-tools:
  - Bash(python3 -I "${CLAUDE_SKILL_DIR}/../app-store-audit/scripts/audit.py" fetch *)
  - Bash(python3 -I "${CLAUDE_SKILL_DIR}/../app-store-audit/scripts/audit.py" wrapped *)
---

# App Store Wrapped

One image a developer can post: the headline number, three tiles, the source split and the curve.
Built on the user's machine from their own App Store Connect data. Nothing is uploaded.

Answer in the user's language.

## Procedure

Run commands as `python3 -I "${CLAUDE_SKILL_DIR}/../app-store-audit/scripts/audit.py" <command>`
(if `${CLAUDE_SKILL_DIR}` is not substituted, use the `app-store-audit` folder next to this file).

1. `fetch` (only downloads what is new).
2. `wrapped` with, as needed: `--days 7|30|90`, `--lang fr` (card text in French; default English),
   `--absolute` (adds counts: only if the user explicitly asks to show volumes), `--out <folder>`.
3. It prints the paths of the HTML, SVG and PNG, then the card's content as JSON. Show the PNG if the
   client can display images; otherwise give the paths. Read the JSON back to the user in one or two lines
   so they know what they are about to post.
4. Offer a short post to go with it (under 280 characters as X counts them; check with the launch-post
   skill's `launch check` if it is installed), ending with `#buildinpublic`. Never post anything yourself.

## What the card shows, and when it does not

- Headline, in this order of preference: share of new users from links in other apps when the top named
  referrer is an AI assistant and that share is at least 15 %; else the change in first-time downloads when
  it moved by 20 % or more; else the share from App Store search.
- Tiles: first-time downloads vs the previous period (only when both periods are on disk), next-day and
  day-7 return (only with at least `min_sample` devices), top three countries' share.
- The curve is a 7-day average indexed to its peak (peak = 100): it shows the shape, not the volume.
- The source split covers the Analytics days on disk; when they start later than the card's period, the
  title of that block shows its own dates.
- Percentages only by default. Before suggesting the user posts it, check nothing on it reveals a count
  they did not want to share (for example "+100 %" on a tiny base is fine, a count is not).
