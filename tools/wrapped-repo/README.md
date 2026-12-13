# App Store Wrapped

**The App Store Wrapped skill for Claude Code and Codex.** Ask your agent for *"my App Store Wrapped 2026"*: it
turns your own App Store Connect data into a story you can post, in percentages only, so no download count
leaks.

**[▶ Tap through a real one](https://nicovlr.github.io/app-store-wrapped/demo/)**: Swiped's Wrapped 2026, with music.

<p align="center">
  <a href="https://github.com/nicovlr/app-store-wrapped/releases/latest/download/swiped-wrapped-2026-story.mp4"><img src="docs/images/story.gif" width="300" alt="Animated story, App Store Wrapped 2026 for Swiped, ten scenes on flat colour fields. One: the app icon on a hand of cards, App Store Wrapped 2026. Two: 7 quiet months, then November: 67 % of all downloads came in November, and December is going even faster, 28 % in 8 days. Three: the biggest day, November 22, 14× an average day, as a tower of icons. Four: a countdown, then ChatGPT, the #1 referring app: 54 % of new users came from links in other apps. Five: top countries, France 19 %, Germany 18 %, USA 17 %, everywhere else 46 %. Six: 4.9 average rating. Seven: 17 min in the app on day one for the median new user. Eight: #3 in App Store search for “fotos aufräumen” in Germany. Nine: a slot reel lands on the app's personality, The Rocket. Ten: the share card and Make yours: github.com/nicovlr/app-store-wrapped."></a>
  <a href="https://github.com/nicovlr/app-store-wrapped/releases/latest/download/swiped-wrapped-2026-card.mp4"><img src="docs/images/card.gif" width="426" alt="Animated card. App Store Wrapped 2026 card for Swiped, on a blue field: the app icon, Swiped, The Rocket; #1 referring app ChatGPT, 54 % from links in other apps; 67 % in November; 14× on the peak day, November 22; 4.9 rating; 17 min on day one; #3 in search for “fotos aufräumen” in Germany; top countries France 19 %, Germany 18 %, United States 17 %; Make yours: github.com/nicovlr/app-store-wrapped. Percentages only."></a>
</p>
<p align="center"><sub>Swiped's Wrapped 2026, without the review it quotes and the number of countries. Click for
the MP4.</sub></p>

## Install

The fastest: paste this into Claude Code or Codex.

```
https://github.com/nicovlr/app-store-wrapped

Install this skill, then make my App Store Wrapped 2026.
```

**Claude Code**

```
/plugin install app-store-wrapped --marketplace nicovlr/app-store-wrapped
```

From a terminal, the same: `claude plugin install app-store-wrapped --marketplace nicovlr/app-store-wrapped`.

**Codex** (and Cursor, Gemini CLI, GitHub Copilot, OpenCode, Amp, Windsurf)

```bash
npx skills add nicovlr/app-store-wrapped --skill '*' -a codex -g -y
```

or `git clone https://github.com/nicovlr/app-store-wrapped && ./app-store-wrapped/install.sh --agents`. Both put
the two skills in `~/.agents/skills`, where Codex looks (the Wrapped runs the audit skill's scripts). Codex runs
commands in a sandbox with no network by default: approve the ones that reach App Store Connect when it asks.

Then ask: *"make my App Store Wrapped 2026"*. The first time, it sets up a read-only App Store Connect API key
with you (5 minutes).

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

## Questions

**Does it reveal how many downloads my app has?** No. By default every number is a percentage, a duration, a
multiple of an average day or the rating. Ask for counts if you want them.

**Is my data uploaded?** No. It runs on your Mac, reads App Store Connect read-only with your own key, and your
browser encodes the video.

**Does it work with Codex?** Yes: it is a standard [Agent Skill](https://agentskills.io/specification). It is
built and tested with Claude Code; Codex loads the same SKILL.md files and `python3` commands.

**Can it tell me which AI sends users to my iOS app?** Yes. App Store Connect's Detailed reports name the app
behind "App referrer" downloads, ChatGPT included. The Wrapped shows the top one; the full analysis is the
`ai-referrals` skill in [App Store Skills](https://github.com/nicovlr/app-store-skills).

## More

App Store Wrapped is part of [App Store Skills](https://github.com/nicovlr/app-store-skills): which AI sends
you users, retention, deletions, reviews, keywords, release notes. This repository is built from it, so open
issues and pull requests there.

MIT license. If your Wrapped made you smile, a star helps other developers find it.
