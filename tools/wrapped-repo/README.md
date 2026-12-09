# App Store Wrapped

**Your year on the App Store, as a video you can post.** Claude builds it from your own App Store Connect
data, in percentages only, so no download count leaks.

<p align="center">
  <a href="https://github.com/nicovlr/app-store-wrapped/releases/latest/download/swiped-wrapped-2026-story.mp4"><img src="docs/images/story.gif" width="300" alt="Animated story, App Store Wrapped 2026 for Swiped, nine scenes. One: the app icon, App Store Wrapped 2026. Two, the takeoff: 7 quiet months, then November; monthly bars stay flat until October, then November shoots up: 69 % of all downloads came in November, and December is going even faster, 25 % in 7 days. Three, the biggest day: 14 full-height columns close into one block; 14× more downloads than on an average day, November 22. Four: ChatGPT recommends Swiped; 54 % of new users came from links in other apps. Five, around the world: France 20 %, Germany 17 %, United States 17 %; #3 in App Store search for “fotos aufräumen” in Germany. Six: five stars fill, 4.9 average rating. Seven, day one: 17 min in the app for the median new user, as bands rising from the bottom. Eight, the app's personality: The Rocket. Nine: the share card, then Make yours and the repository link."></a>
  <a href="https://github.com/nicovlr/app-store-wrapped/releases/latest/download/swiped-wrapped-2026-card.mp4"><img src="docs/images/card.gif" width="426" alt="Animated card, App Store Wrapped 2026 for Swiped, on a green field: Swiped's 2026 with the app icon; a dark band: your app's personality, The Rocket, 7 quiet months, then 69 % of all downloads in November; top countries France, Germany, United States; where they came from: other apps (ChatGPT), search, browse; 69 % of the year in November, 54 % from links in other apps, 17 min on day one, 4.9 average rating; Make yours, github.com/nicovlr/app-store-wrapped."></a>
</p>
<p align="center"><sub>Swiped's Wrapped 2026, without the review it quotes and the number of countries. Click for
the MP4.</sub></p>

## Install

```
/plugin install app-store-wrapped --marketplace nicovlr/app-store-wrapped
```

Then ask Claude: *"make my App Store Wrapped 2026"*. The first time, it sets up a read-only App Store Connect
API key with you (5 minutes).

## What you get

- A story to tap through in your browser (1080×1920, about 50 s, with music). It ends on a share slide: your
  card in the colour you pick, Save image, Save video, Share. Plus an animated card (1080×1350, about 6 s), and
  MP4 and PNG files of both.
- Any period: *"my Wrapped 2026"*, *"my November"*, *"my week"*, *"since launch"*.
- The story it finds in your numbers: your takeoff and best month, your biggest day, the app that sends you
  users (Apple names it, ChatGPT included), your top countries, your rating and a review, time on day one, and
  your app's personality, from The Rocket to The Newcomer.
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
