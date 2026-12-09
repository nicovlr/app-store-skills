# What each number in the report means

All windows end on the last complete day of their source. "7 days" = that day and the 6 before it.

## Downloads (Sales reports, Pacific days)

| Line | Definition |
|---|---|
| First-time downloads, last 7 / 30 days | Sum of `Units` for Product Type 1, 1F, 1T (F1 on Mac) of this app. Refunds appear as negative units. |
| Previous period | The 7 / 30 days just before. "—" when those days were not fetched (raise `sales_days`). |
| Redownloads | Product Type 3*: someone who already had the app downloads it again. |
| Updates | Product Type 7*. |
| In-app purchases | Product Type IA* / FI*, linked to the app by Parent Identifier = app SKU. |
| Countries, devices | First-time downloads of the last 30 days by `Country Code` and `Device`. |
| Cross-check | Sales vs Analytics first-time downloads over the same 28 calendar days (different clocks). |

## Where users come from (Analytics, UTC days)

| Column | Definition |
|---|---|
| 7 days / Previous 7 / 30 days | First-time downloads per `Source Type`, App Downloads Standard, all users. `*` = fewer than 30 days of data. |
| Next-day return | Devices with a session on the day after their first-time download ÷ first-time installs, cohorts downloaded in the usage window that are at least 1 day old. |
| Deleted within 7 days | Delete events on the download day or the 6 following days ÷ first-time installs, cohorts at least 7 days old. Delete rows carry no download type, so a few deletions of redownloads can be included. |
| Median minutes on download day | Total session duration on the download day ÷ devices, one value per device, median. |
| too few | Fewer than `min_sample` devices (default 20) behind the number. |

Source types: **App Store search** (found by searching the store), **App Store browse** (Today, charts, categories,
"you might also like"), **App referrer** (a link inside another app: social, chat, AI assistant, mail...),
**Web referrer** (a link on a website, usually opened in Safari), **Unavailable** (Apple does not know), and a few
rarer ones (institutional purchase, event notification).

Significance: for each source with at least `min_sample` devices, a 2x2 table (source vs all other sources,
event vs no event) goes through a two-sided Fisher exact test. The threshold is 0.05 divided by the number of tests
(Bonferroni). Medians are descriptive only.

## Retention

Day-N retention = devices with at least one session **exactly** on day N after their first-time download ÷
first-time installs of the cohorts that are complete for N (downloaded between the window start and the last
non-provisional day minus N). Day 1 = next day. It is not "came back at least once by day N".
The usage window is the last `cohort_days` (default 30) non-provisional days.

## Usage, week over week

| Line | Definition |
|---|---|
| Week | The 7 days ending on the last non-provisional day (newest usage day minus `provisional_days`). |
| Sessions | Sum of `Sessions`, App Sessions Standard. |
| Installs (all kinds) | Install events (first-time, redownload, restore, auto-download, manual update). |
| Deletions | Delete events. |
| Average session length | Total session duration ÷ sessions. |
| Active devices per day | Sum of `Unique Devices` over the rows of each day, averaged over 7 days. Approximate: a device can appear in two rows (two app versions the same day). |
| On the download day | Share of sessions and of time that happen on the download day itself; median minutes per device. |
| Coverage | First-time installs in usage reports ÷ first-time downloads, same UTC days. |
| Sessions, last 14 days | `*` marks provisional days. |
| Crashes | Sum of the crash column of "App Crashes" when Apple sent files; otherwise "no file received". |

## Keyword ranks and ratings

Position of the app in the first 200 results of the public search API for each configured keyword and storefront;
">200" = not in the top 200. "Move" compares with the previous snapshot (positive = moved up). Ratings: count and
average per storefront from the public lookup API, with the change since the previous snapshot.

## Who sends you users (`referrers`)

| Line | Definition |
|---|---|
| First-time downloads per source type | App Downloads Standard, complete, last N UTC days (30 by default). |
| Named referrer, first-time downloads | Sum of `Counts` of First-time download rows with that `Source Info` in App Downloads Detailed (latest file per date). A minimum: rows under 5 are dropped. |
| Named referrer, product page views | Sum of `Counts` of `Page view` rows with that `Source Info` in Discovery and Engagement Detailed. |
| AI assistant | The bundle id or domain is in the list of known assistants (ChatGPT, Claude, Gemini, Perplexity, Copilot, Grok, DeepSeek, Le Chat, Meta AI, Poe, Kimi, Manus, Character AI, Pi). Other bundle ids are named with the public lookup API. |
| Share carrying a name | Named first-time downloads of a source type divided by that type's total in the Standard report (capped at 100 %). |
| AI share (minimum) | Named AI first-time downloads divided by all first-time downloads. |
| Share of named first-time downloads (`--percent-only`) | A named referrer's first-time downloads divided by all named first-time downloads, shown instead of counts. |
