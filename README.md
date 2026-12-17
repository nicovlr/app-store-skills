# App Store Skills

**Ask Claude or Codex where your iOS users come from. It might answer: ChatGPT.**

Seven free skills for Claude Code and Codex, for iOS and macOS developers, built on your own App Store Connect
data. They run on your Mac, read-only, with nothing to install but the skills.

<p align="center">
  <img src="docs/images/hero-skills.png" width="900" alt="Which AI sends you users? Seven skills for Claude Code and Codex, for iOS and macOS developers, from your own App Store Connect data: referrers, retention, deletions, keywords, reviews, and your App Store Wrapped. Local and read-only. Swiped, real data: 54 % of new users came from a link inside another app, and Apple names the app: ChatGPT.">
</p>

**It's Wrapped season.** Ask Claude or Codex for *"my App Store Wrapped 2026"*: a story to tap through, with
music, and the video to post, built from your own App Store Connect data, in percentages.
**[Tap through a real one](https://nicovlr.github.io/app-store-wrapped/demo/)** (Swiped's). Just the Wrapped? It also installs on its own from
[nicovlr/app-store-wrapped](https://github.com/nicovlr/app-store-wrapped).

## Install

The fastest: paste this into Claude Code or Codex.

```
https://github.com/nicovlr/app-store-skills

Install these skills, then set up the App Store audit.
```

Or in Claude Code:

```
/plugin install app-store-skills --marketplace nicovlr/app-store-skills
```

From a terminal, the same: `claude plugin install app-store-skills --marketplace nicovlr/app-store-skills`.

**Codex** (and Cursor, Gemini CLI, GitHub Copilot, OpenCode, Amp, Windsurf):

```bash
npx skills add nicovlr/app-store-skills --skill '*' -a codex -g -y
```

or `git clone https://github.com/nicovlr/app-store-skills && ./app-store-skills/install.sh --agents`. Both put
every skill in `~/.agents/skills`, where Codex looks; install them all, since the others run app-store-audit's
scripts. Codex runs commands in a sandbox with no network by default: approve the ones that reach App Store
Connect when it asks.

Then ask: *"set up the App Store audit"*. It walks you through the API key (5 minutes, once).

<details>
<summary>Older Claude Code, other agents</summary>

Older Claude Code:

```
/plugin marketplace add nicovlr/app-store-skills
/plugin install app-store-skills@nicovlr
```

Any agent that reads [Agent Skills](https://agentskills.io) folders (Codex, Cursor, Gemini CLI, GitHub Copilot,
OpenCode, Amp and Windsurf all read `~/.agents/skills`):

```bash
git clone https://github.com/nicovlr/app-store-skills && ./app-store-skills/install.sh --agents
```

`./install.sh` alone links the skills into `~/.claude/skills`. The pack is built and tested with Claude Code.
Every SKILL.md follows the [Agent Skills](https://agentskills.io/specification) standard (the tests check it),
and the commands are plain `python3`; Codex and the other agents have not been run end to end yet.
</details>

## The seven skills

| Ask | Skill | What you get |
|---|---|---|
| "How is my app doing?" | `app-store-audit` | Downloads vs the previous period, sources, next-day / day-7 / day-14 return, deletions, sessions, ranks, ratings, unanswered reviews. With the caveats Apple doesn't print. |
| "Which AI sends me users?" | `ai-referrals` | The referring apps and websites Apple names (ChatGPT, Claude, Gemini, Perplexity...), and how much of the traffic those names cover. |
| "Make my App Store Wrapped 2026" | `app-store-wrapped` | An animated card (1080×1350) and story (1080×1920), as MP4 and PNG, for a week, a month, a year or since launch. Percentages only unless you ask for counts. |
| "Answer my reviews" / "What do users complain about?" | `review-replies` | Complaint themes with counts and review ids, for your app or any competitor (public reviews, with versions). Reply drafts, posted only after your OK on the exact text. |
| "Where do I rank for 'photo cleaner'?" | `aso-keywords` | Rank, how crowded the term is, who holds it. A lint of your keyword field in every locale against Apple's own rules. |
| "Write the release notes" | `release-notes` | What's New for every App Store locale, from your git commits, checked for length and untranslated copies. |
| "Write a launch post" | `launch-post` | X thread, Reddit, Show HN, Product Hunt drafts from verified facts. Each X post counted the way X counts. |

## A real example: Swiped

[Swiped: Photo & Video Cleaner](https://apps.apple.com/app/id6761209879) is a free photo cleaner, no ads,
"Data Not Collected". Its developer built these skills. Real data, shown in percentages only
(November 16 to December 7, 2026):

- **54 %** of new users came from a link inside another app. Apple's Detailed report names that app for every
  row it doesn't hide: **ChatGPT** (`com.openai.chat`). App Store Connect on the web names ChatGPT for
  **98 %** of that traffic. The developer did not know.
- **42 %** came from App Store search. App Store browse (Today, charts): 3 %.
- Users from search deleted the app within 7 days more often: **24 %** vs **11 %** for ChatGPT links.
  The audit says p = 0.025, **not significant** once corrected for 4 tests. So: don't rank sources yet.
- Next-day return: 30 %. Day 7: 8 %. Usage only covers devices that share analytics (about 31 % of downloads),
  and the audit prints that next to every rate.
- The keyword lint found that `photo` in the French keyword field repeats `photos` from the app name
  (Apple counts plurals as duplicates): characters to reuse.

<p align="center">
  <img src="docs/images/swiped-wrapped-2026.png" width="420" alt="App Store Wrapped 2026 card for Swiped, on a blue field: the app icon, Swiped, The Rocket; #1 referring app ChatGPT, 54 % from links in other apps; 67 % in November; 14× on the peak day, November 22; 4.9 rating; 17 min on day one; #3 in search for “fotos aufräumen” in Germany; top countries France 19 %, Germany 18 %, United States 17 %; Make yours: github.com/nicovlr/app-store-wrapped. Percentages only.">
  <img src="docs/images/swiped-deletions.svg" width="460" alt="Bar chart: deleted within 7 days, App Store search 24 %, links in other apps (ChatGPT) 11 %, all sources 16 %. Fisher exact test p = 0.025, Bonferroni threshold 0.013: not significant yet.">
</p>

The card above is the last frame of `wrapped --year 2026`; the command also saves it as a 6-second MP4.
The same data as a 50-second story (`--story`, 1080×1920, with music) to tap through in the browser, ending on a
share slide (the card in a colour you pick, Save image, Save video, Share), here as a GIF. The public versions
leave out the review the story quotes and the number of countries. [Tap through it here](https://nicovlr.github.io/app-store-wrapped/demo/), or watch the GIF:

<p align="center">
  <a href="https://nicovlr.github.io/app-store-wrapped/demo/"><img src="docs/images/wrapped-2026/story.gif" width="300" alt="Animated story, App Store Wrapped 2026 for Swiped, ten scenes on flat colour fields. One: the app icon on a hand of cards, App Store Wrapped 2026. Two: 7 quiet months, then November: 67 % of all downloads came in November, and December is going even faster, 28 % in 8 days. Three: the biggest day, November 22, 14× an average day, as a tower of icons. Four: a countdown, then ChatGPT, the #1 referring app: 54 % of new users came from links in other apps. Five: top countries, France 19 %, Germany 18 %, USA 17 %, everywhere else 46 %. Six: 4.9 average rating. Seven: 17 min in the app on day one for the median new user. Eight: #3 in App Store search for “fotos aufräumen” in Germany. Nine: a slot reel lands on the app's personality, The Rocket. Ten: the share card and Make yours: github.com/nicovlr/app-store-wrapped."></a>
</p>

Everything moves on one timeline drawn on a canvas: flat colour fields from the app's icon, giant type, die-cut
stickers, one idea per scene, every reveal on a beat of the music the page makes itself. The browser encodes the
MP4 itself (WebCodecs), so there is nothing to install.

## Numbers worth knowing

| | | Source |
|---|---|---|
| **2,172,472** | apps on the App Store | [Apple, 2025 App Store Transparency Report](https://www.apple.com/legal/app-store/transparency/2025/) |
| **9.1 million** | app submissions reviewed by Apple in 2025, **23 %** rejected | same report (9,100,620 reviewed, 2,093,244 rejected) |
| **557,000** | new iOS apps in 2025, +24 % on 2024 | [Appfigures, Dec 5 2025](https://appfigures.com/resources/insights/20251205/2-the-app-store-just-logged-its-biggest-release-year-in-nearly-a-decade) |
| **1,770** | apps whose name says they clean photos or storage, found in 13 storefronts. 917 of them came out in 2026 | [method and list](docs/market/README.md), Apple's public search API, 2026-12-09 |
| **0.60 %** | of website traffic comes from AI assistants (vs 26.57 % from search engines) | [Ahrefs AI vs Search benchmark, Nov 2026 data](https://ahrefs.com/benchmarks/ai-vs-search) |
| **37.6 %** | of the sources ChatGPT cites when it recommends a mobile app are App Store pages | [AppTweak, 125,000+ answers, US, May 2026](https://www.apptweak.com/en/aso-blog/which-sources-do-ai-search-engines-cite-when-recommending-mobile-apps) |
| **46 %** | of the apps ChatGPT recommended were still recommended two months later (85 % for an App Store top 10) | [AppTweak, Dec 2 2026](https://www.apptweak.com/en/aso-blog/stability-chatgpt-app-recommendations) |
| **0** | of the 10 most-starred repos under GitHub topics `claude-skills` and `agent-skills` are for app developers | GitHub search, 2026-12-09 |

For websites, AI assistants are a rounding error. For one small iOS app, a chat assistant sent more than half
the users. App Store Connect can tell you which app sends yours: its Detailed reports name it. Few developers
open them.

## Why the numbers can be trusted

Apple's reports are easy to misread. Every trap below was hit on a real app before it was encoded.

| Trap | What goes wrong | What the skills do |
|---|---|---|
| Two clocks | Sales reports use Pacific days, Analytics Reports UTC days | Label every number with its clock, cross-check the two |
| Double counting | Each daily download file holds 2 dates, each date is in 2 files | Keep the latest file per date |
| Moving numbers | A day's sessions keep growing for 3 days (70 % the next day) | The last 2 days are provisional and left out of comparisons |
| Hidden names | Detailed reports drop every row under 5 | Totals from Standard reports; names only from Detailed, with the share they cover |
| Partial view | Usage only covers users who share analytics (often 1 in 3) | Coverage printed next to every usage number |
| Tiny samples | "Search users retain 2× better!" on 9 devices | "too few" under 20 devices; Fisher exact test with Bonferroni before any claim |
| Account-wide files | Sales reports list every app of the account | Filter by app id, keep its in-app purchases |
| Missing crash file | No file is not zero crashes | Says "no file received" |

## Set up your key (5 minutes, once)

1. App Store Connect → Users and Access → Integrations → App Store Connect API: create a key with the **Admin**
   role (Sales and Analytics reports need Admin, Finance or Sales; Admin creates the analytics request once).
   Or an App Manager key for everyday calls plus an Admin key for reports only.
2. Put the `.p8` file in `~/.appstoreconnect/private_keys/` and `chmod 600` it.
3. Note your vendor number (Payments and Financial Reports) and your app's Apple ID.
4. Ask Claude to "set up the App Store audit", or run `audit.py init` then `audit.py setup`.

Sources, retention and referrer names need a one-time Analytics Report request per app. Claude asks before
creating it; Apple delivers the first files 1 to 2 days later. Details:
[setup-keys.md](skills/app-store-audit/references/setup-keys.md).

## Privacy and safety

- Your `.p8` key is never read by Python, printed or copied: only its path goes to `openssl` to sign a
  20-minute token.
- Config in `~/.config/app-store-audit/`, data in `~/.local/share/app-store-audit/`, both owner-only, both outside
  any repository. Nothing is sent anywhere except to Apple.
- Every call is a GET, except two: the one-time analytics request and a review reply. Both need `--yes`, and the
  skills tell Claude to ask you first, and to show you the exact reply text.
- No dependency: Python 3.9+ standard library and the `openssl` already on your Mac.

## Command line

The skills drive one script. You can run it yourself:

```bash
S=~/.claude/skills/app-store-audit/scripts/audit.py
python3 -I $S fetch                          # what is new: sales, analytics, ranks, reviews
python3 -I $S report                         # the audit, as markdown
python3 -I $S referrers                      # who sends you users
python3 -I $S wrapped --year 2026 --story    # Wrapped 2026: card + story, MP4 + PNG (--month, --week, --period all)
python3 -I $S reviews --store 6448311069     # any app's public reviews, here ChatGPT's
python3 -I $S keywords lint                  # your keyword field, every locale
python3 -I $S keywords check "photo cleaner" --country us,fr
python3 -I $S release-notes --repo ~/code/myapp
python3 -I $S launch check thread.txt        # X length, the way X counts
```

<details>
<summary>What the audit report looks like (synthetic numbers)</summary>

> | Source | 7 days | Previous 7 | 30 days | Next-day return | Deleted within 7 days |
> |---|---:|---:|---:|---:|---:|
> | App Store search | 88 | 71 | 342 | 31 % (38/122) | 14 % (15/108) |
> | App referrer | 41 | 52 | 175 | 22 % (14/64) | 21 % (12/57) |
> | App Store browse | 9 | 6 | 31 | too few (2/11) | too few (1/9) |
>
> - Next-day return, App Store search: 31 % vs 21 % (n = 122 vs 81), p = 0.146, not significant.
> - None of these gaps is statistically significant: do not rank sources on them yet.
>
> Coverage: 203 first-time installs in usage reports for 598 first-time downloads over the same 30 UTC days,
> about 34 %. Usage only counts devices that share analytics with developers.
</details>

## Limitations

- Usage, retention and deletions only cover users who share analytics with developers.
- Analytics Reports start the day you create the request: no history before that. Sales reports go back 365 days.
- Referrer names are a sample for small apps (rows under 5 are dropped); the web dashboard shows more.
- No revenue or subscription analysis yet, no conversion rate (the engagement report's unique counts cannot be
  added up honestly).
- Keyword ranks come from the public search API and differ from what a given iPhone shows.

## Questions

**Which AI sends users to my iOS app?** App Store Connect's Detailed reports name the app behind "App referrer"
downloads, ChatGPT included (`com.openai.chat`). Ask *"which AI sends me users?"*: the `ai-referrals` skill reads
those reports and tells you how much of that traffic the names cover.

**How do I get my app's day-7 retention without a paid analytics SDK?** From App Store Connect's own Analytics
Reports, with your API key: `app-store-audit` gives next-day, day-7 and day-14 return and deletions, per source.
They only cover devices that share analytics with developers, and the report prints that coverage.

**Is my data or my API key uploaded?** No. Everything runs on your Mac and only talks to Apple. Python never reads
the `.p8` key: only its path goes to `openssl`.

**Does it change anything in App Store Connect?** Only two calls write: the one-time analytics request and a review
reply. Both need `--yes`, and the skills ask you first.

**Is it free?** Yes: MIT, no paid API, no account, no dependency beyond Python 3.9+ and `openssl`.

**Does it work with Codex, Cursor or Gemini CLI?** Every skill is a standard [Agent Skill](https://agentskills.io/specification)
and they all read the same folders. The pack is built and tested with Claude Code; the other agents have not been
run end to end yet.

## Where this fits

The most-starred Apple-platform skills teach agents SwiftUI, Swift concurrency or Xcode. The largest ASO pack,
[appeeky/aso-skills](https://github.com/appeeky/aso-skills), gets its data from a paid API.
[rorkai/app-store-connect-cli-skills](https://github.com/rorkai/app-store-connect-cli-skills) downloads report files
and leaves the reading to you; [rshankras/claude-code-apple-skills](https://github.com/rshankras/claude-code-apple-skills)
interprets numbers you paste. This pack reads your own App Store Connect data, locally, and tells you what it
can and cannot conclude. No code or text was copied from these projects.

## Contributing

`python3 -m unittest` from the repository root (synthetic fixtures, no network). See
[CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md). MIT licensed.
