# App Store Wrapped

**Your year on the App Store, as a video you can post.** Claude builds it from your own App Store Connect
data, in percentages only, so no download count leaks.

<p align="center">
  <a href="https://github.com/nicovlr/app-store-wrapped/releases/latest/download/swiped-wrapped-2026-story.mp4"><img src="docs/images/story.gif" width="300" alt="Animated story, App Store Wrapped 2026 for the app Swiped, five scenes. One: App Store Wrapped, Swiped, March 31 to December 7, since launch, so far, and 2026 in very large type. Two, on orange: 54 % of new users came from links in other apps; top referrer named by Apple: ChatGPT. Three: downloads over time, weekly, peak = 100, flat until October then a steep rise; best month November, 69 % of all downloads. Four, on orange: where new users come from since November 16, 54 %, 42 %, 3 %, 2 %; 30 % come back the next day, 8 % on day 7, as 100-dot grids. Five: Make yours. Ask Claude: make my App Store Wrapped."></a>
  <a href="https://github.com/nicovlr/app-store-wrapped/releases/latest/download/swiped-wrapped-2026-card.mp4"><img src="docs/images/card.gif" width="426" alt="Animated card, App Store Wrapped 2026 for Swiped. An orange field: 54 % of new users came from links in other apps; top referrer named by Apple: ChatGPT. Then three rows: November, best month, 69 % of the downloads; 30 % come back the next day; 8 % still open it on day 7. Then where new users come from: other apps 54 %, search 42 %, browse 3 %, websites 2 %."></a>
</p>
<p align="center"><sub>Swiped's Wrapped 2026, unedited. Click for the MP4.</sub></p>

## Install

```
/plugin install app-store-wrapped --marketplace nicovlr/app-store-wrapped
```

Then ask Claude: *"make my App Store Wrapped 2026"*. The first time, it sets up a read-only App Store Connect
API key with you (5 minutes).

## What you get

- An animated card (1080×1350, about 6 s) and a story (1080×1920, up to 27 s), as MP4, plus a PNG of every scene.
- Any period: *"my Wrapped 2026"*, *"my November"*, *"my week"*, *"since launch"*.
- The headline it finds for you: the app that sends you users (Apple names it, ChatGPT included), your best
  month, where new users come from, who comes back the next day and on day 7.
- Percentages only unless you ask for counts. Your own colour if you want it (*"use #5B5BD6"*).
- Runs on your Mac, read-only, Python standard library only. Chrome, Edge or Brave encodes the video; nothing
  is uploaded.

Codex, Cursor, Gemini CLI and other agents:
`git clone https://github.com/nicovlr/app-store-wrapped && ./app-store-wrapped/install.sh --agents`

## More

App Store Wrapped is part of [App Store Skills](https://github.com/nicovlr/app-store-skills): which AI sends
you users, retention, deletions, reviews, keywords, release notes. This repository is built from it, so open
issues and pull requests there.

MIT license.
