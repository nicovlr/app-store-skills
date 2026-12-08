# App Store Audit, a Claude Code skill

Ask Claude **"how is my app doing?"** and get an honest audit of your iOS or macOS app from your own
App Store Connect data: downloads, where users come from, retention, deletions, sessions, keyword ranks,
ratings and the reviews you have not answered yet.

- **Official data only.** App Store Connect API (Sales reports, Analytics Reports, reviews) and Apple's public
  search API. No scraping, no third-party service, no account to create.
- **Local and read-only.** Keys, data and reports stay on your machine. The two commands that would change
  something in App Store Connect refuse to run until you say yes.
- **Zero dependencies.** Python 3.9+ standard library and the `openssl` already on your Mac. No `pip install`.
- **Gets the hard parts right.** Apple's reports are easy to misread. This skill encodes the traps that were
  found the hard way on a real app (see below), so the numbers Claude gives you are the ones you can act on.

## The traps it handles for you

| Trap | What goes wrong | What the skill does |
|---|---|---|
| Two clocks | Sales reports use Pacific-time days, Analytics Reports use UTC days | Labels every number with its clock, cross-checks the two |
| Double counting | Each daily download file holds 2 dates, each date is in 2 files | Keeps the latest file per date |
| Moving numbers | Sessions for a day keep growing for ~3 days (70 % the next day) | Latest file wins; the last 2 days are provisional and left out of comparisons |
| Account-wide files | Sales reports list every app of your account | Filters by app id, keeps your in-app purchases |
| Partial view | Usage only covers users who share analytics (often ~1 in 3) | Prints the coverage next to every usage number |
| Tiny samples | "Search users retain 2x better!" on 9 devices | Marks "too few", tests differences with a Fisher exact test before claiming anything |
| Empty cells | Apple leaves some cells blank on small groups | Parses them safely instead of crashing or skipping rows |
| Missing crash file | No file is not zero crashes | Says "no file received" |

## What you get

Claude runs the scripts, reads the report and answers in your language with 3 to 5 findings, their caveats and
a chart when your client can draw one. The full markdown report is saved locally. An excerpt, made with
**synthetic numbers** (not a real app):

> ## Where users come from (Analytics Reports, UTC days)
>
> | Source | 7 days | Previous 7 | 30 days | Next-day return | Deleted within 7 days | Median minutes on download day |
> |---|---:|---:|---:|---:|---:|---:|
> | App Store search (searched the App Store) | 88 | 71 | 342 | 31 % (38/122) | 14 % (15/108) | 6.5 min (n=122) |
> | App referrer (a link inside another app) | 41 | 52 | 175 | 22 % (14/64) | 21 % (12/57) | 4.0 min (n=64) |
> | App Store browse (Today, charts, categories) | 9 | 6 | 31 | too few (2/11) | too few (1/9) | too few (n=11) |
> | Web referrer (a link on a website) | 4 | 7 | 19 | too few (1/6) | too few (0/5) | too few (n=6) |
> | **All sources** | 142 | 136 | 567 | 27 % (55/203) | 16 % (28/179) | 5.5 min (n=203) |
>
> Differences between sources (Fisher exact test, each source vs all others, Bonferroni over 4 test(s), threshold p < 0.013):
> - Next-day return, App Store search: 31 % vs 21 % (n = 122 vs 81), p = 0.146, not significant.
> - Next-day return, App referrer: 22 % vs 29 % (n = 64 vs 139), p = 0.309, not significant.
> - Deleted within 7 days, App Store search: 14 % vs 18 % (n = 108 vs 71), p = 0.529, not significant.
> - Deleted within 7 days, App referrer: 21 % vs 13 % (n = 57 vs 122), p = 0.189, not significant.
> - None of these gaps is statistically significant: do not rank sources on them yet.
>
> ## Retention (first-time installs, devices that share analytics)
>
> | Day | Active that day | Cohort | Rate |
> |---|---:|---:|---:|
> | Next day | 55 | 203 | 27 % |
> | Day 7 | 14 | 151 | 9 % |
> | Day 14 | 5 | 96 | 5 % |
>
> Coverage: 203 first-time installs in usage reports for 598 first-time downloads over the same 30 UTC days,
> about 34 %. Usage only counts devices that share analytics with developers; the rest is invisible here.

The full report also has downloads 7 / 30 days vs the previous period (with redownloads, updates, in-app purchases,
countries and devices), usage week over week, keyword ranks vs the previous snapshot, ratings per storefront, reviews
without a reply and the latest version state.

## Install

**As a plugin** (Claude Code):

```
/plugin marketplace add nicovlr/app-store-audit-skill
/plugin install app-store-audit@nicovlr
```

**Or copy the skill folder** (works with any Agent Skills client that runs scripts):

```bash
git clone https://github.com/nicovlr/app-store-audit-skill
cp -r app-store-audit-skill/skills/app-store-audit ~/.claude/skills/
```

## Set up your keys (5 minutes, once)

1. In App Store Connect → Users and Access → Integrations → App Store Connect API, create a key.
   Sales and Analytics need the **Admin**, **Finance** or **Sales** role (Admin to create the analytics request
   once). You can use one Admin key, or an App Manager key for everyday calls plus an Admin key for reports only.
2. Put the `.p8` file in `~/.appstoreconnect/private_keys/` and `chmod 600` it.
3. Find your vendor number (Payments and Financial Reports, top left) and your app's Apple ID.
4. Ask Claude to "set up the App Store audit", or run:

```bash
python3 -I ~/.claude/skills/app-store-audit/scripts/audit.py init    # writes ~/.config/app-store-audit/config.json (600)
python3 -I ~/.claude/skills/app-store-audit/scripts/audit.py setup   # checks keys, roles, vendor number, analytics request
```

Analytics Reports (sources, retention, usage) need a one-time ONGOING request per app. `setup` looks for an existing
one. If there is none, Claude asks before creating it, and Apple delivers the first files 1 to 2 days later.
Until then, the audit works with Sales reports, ranks and reviews.

Details: [skills/app-store-audit/references/setup-keys.md](skills/app-store-audit/references/setup-keys.md).

## Use

Just ask, in any language:

- "How is my app doing this week?"
- "Where do my users come from, and which source retains best?"
- "Why did my downloads drop?"
- "Audit my App Store downloads and draft replies to new reviews."

Or run the steps yourself:

```bash
S=~/.claude/skills/app-store-audit/scripts/audit.py
python3 -I $S fetch                       # sales, analytics reports, ranks, reviews (only what is new)
python3 -I $S report                      # writes ~/.local/share/app-store-audit/<app id>/reports/<date>.md
python3 -I $S chart downloads --days 60   # JSON for a chart: first-time downloads per day by source
python3 -I $S chart usage --days 30       # JSON: sessions, active devices, deletions (provisional days flagged)
```

Several apps? List them in the config and pass `--app <id or name>`.

## Privacy and safety

- Your `.p8` key is never read by Python, printed or copied: only its path is handed to `openssl` to sign a
  20-minute token.
- Config lives in `~/.config/app-store-audit/` and data in `~/.local/share/app-store-audit/`, both owner-only,
  both outside this repository. Nothing is sent anywhere except to Apple.
- Every API call is a GET, except `create-request` (the one-time analytics request) and `reply` (a public answer to
  a review). Both need `--yes`, and the skill tells Claude to ask you first, and for a reply to show you the exact text.

## Limitations

- Usage, retention and deletions only cover users who share analytics with developers.
- Analytics Reports start the day you create the request: no history before that. Sales reports go back 365 days.
- The referring app or website name (e.g. which chat app sent users) is only in the *Detailed* reports, which drop
  rows under 5; the skill uses the complete *Standard* source types instead.
- No revenue or subscription analytics yet, no impressions or conversion rate (the engagement report's unique counts
  cannot be added up honestly).
- Keyword ranks come from the public search API and differ from what a given device shows.
- Report text is in English; Claude translates its summary to your language.

## Related projects

- [rorkai/app-store-connect-cli-skills](https://github.com/rorkai/app-store-connect-cli-skills): skills for the
  `asc` CLI (builds, TestFlight, metadata). Its analytics skill downloads and verifies report files and deliberately
  leaves interpretation to another workflow; this skill is that interpretation step.
- App Store Connect MCP servers expose the API as tools; this skill instead packages the analysis and its caveats.
- [rshankras/claude-code-apple-skills](https://github.com/rshankras/claude-code-apple-skills): a broad set of
  Apple-platform skills, including metric interpretation from numbers you provide.

No code or text was copied from these projects.

## Development

```bash
python3 -m unittest        # from the repository root; synthetic fixtures in tests/fixtures
```

See [CONTRIBUTING.md](CONTRIBUTING.md). MIT licensed, see [LICENSE](LICENSE).
