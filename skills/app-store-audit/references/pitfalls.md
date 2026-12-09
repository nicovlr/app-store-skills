# Pitfalls of App Store Connect data (and what the scripts do about them)

Each item below was hit on a real app before it was encoded here.

## Two clocks

- **Sales reports** (`SALES` / `SUMMARY` / `DAILY`, read with the vendor number) use **Pacific-time days**
  (UTC-8, UTC-7 in summer).
- **Analytics Reports** use **UTC days**.
- Both stop at **yesterday** in their own time zone. A Sales day is published the next morning, Pacific time;
  `fetch` reports the last one or two days as "not published yet" rather than as zero.
- So the same 30 days rarely give exactly the same total in both. The report prints a cross-check over 28 common
  days; a gap of a few percent is the time-zone shift, not a bug.

## Sales reports cover the whole account

One daily file lists every app of the developer account. Always filter on **Apple Identifier** (the numeric app id).
In-app purchases of the app have their own Apple Identifier; they are linked through **Parent Identifier = the app's
SKU**. The scripts store the raw daily files once per vendor number (`_sales/<vendor>/`) and filter per app when
reporting.

Product Type Identifier: `1`, `1F`, `1T` (and `F1` on the Mac) = first-time downloads; `3*` = redownloads;
`7*` = updates; `IA*` / `FI*` = in-app purchases. Only first-time downloads are "downloads" in the report.
A day with no sale at all on the account returns HTTP 404 "no sales"; it is stored as an empty `.none` file so it is not asked again.

## Roles

- Sales reports and Analytics Reports need a key with the **Admin**, **Finance** or **Sales** role
  (creating the Analytics request needs **Admin**). An **App Manager** key gets HTTP 403 on both.
- Reviews, versions and app info work with an App Manager key.
- You can configure one key for everything, or two: `key_id` (general) and `reports_key_id` (reports only).
  Using the most powerful key only for reading reports limits the damage if it leaks.

## Analytics Reports need a standing request

- Analytics Reports exist only after an **ONGOING `analyticsReportRequest`** was created for the app.
  Creating it is a **write** in App Store Connect: the skill first looks for an existing one (`setup`, `fetch`)
  and only creates one with `create-request --yes` after the user agreed.
- Apple delivers the first daily files **1 to 2 days** after the request, then one per day.
- Apple stops a request nobody reads for a long time (`stoppedDueToInactivity`); `setup` ignores stopped ones.
- One instance can be split into several **segments**: they are downloaded, checked against Apple's MD5 and
  merged under a single header.

## Each date comes back in several files

- **App Downloads Standard**: every daily file holds 2 dates and every date is in 2 files. Adding the files up
  double-counts. The scripts keep, for each date, the rows of the **latest file** (files are named by processing date).
- **App Sessions Standard** and **App Store Installation and Deletion Standard**: a date keeps being revised in later
  files. Measured on a real app: about **70 %** of a day's sessions are in the next-day file, **96 %** at D+2,
  **100 %** at D+3. Latest file wins, and the **last 2 days are provisional**: they are excluded from week-over-week
  comparisons and flagged in the usage chart (`provisional_days` in the config).

## Empty cells

Apple sometimes leaves a cell empty, for example "Unique Devices" or "App Download Date" on small groups.
Empty is parsed as 0, and a sessions row with at least one session counts as at least one device.
Rows without "App Download Date" still count in totals but not in cohorts.

## "Detailed" reports hide small rows

The *Detailed* variants add "Source Info": the referring app's bundle id (App referrer, e.g. `com.openai.chat` for
ChatGPT) or the referring website (Web referrer). But they drop every row under 5, and a row is split by device,
OS version, territory and page type. On a small real app, only 6 % of App referrer downloads landed in a Detailed
row (all of them ChatGPT), while App Store Connect on the web named ChatGPT for 98 % of that traffic. So totals
always come from the *Standard* reports (complete), and the Detailed reports are used only to **name** referrers,
with the share of the traffic those names cover. Every count taken from them is a minimum.

Attribution rules (Apple's App Download report documentation): a tap in Safari on a website is a Web referrer
(the last URL of a redirect chain); on iOS, a tap in another browser such as Chrome is an App referrer named after
that browser; on macOS, other browsers count as Web referrers.

## Usage only covers devices that share analytics

Sessions, installs, deletions and crashes come only from users who agreed to share analytics with developers,
often about **one in three**. The report prints the **coverage**: first-time installs seen in usage reports divided
by first-time downloads, over the same UTC days. Rates (retention, deletions) are computed inside that population,
so they are comparable to each other but are a sample, not a census.

## Small numbers

- Under `min_sample` devices (default 20) a rate is printed as "too few".
- Differences between sources are tested with a two-sided **Fisher exact test** (each source vs all others),
  Bonferroni-corrected for the number of tests. Claim a difference only when the report says "significant".

## Crashes

The "App Crashes" report is often absent for small apps (privacy thresholds). "No file received" is **not**
"zero crashes". The report says which one it is.

## Keyword ranks

Ranks come from the public iTunes Search API (top 200, per storefront). They differ from what a given iPhone shows
(personalisation, device, A/B tests) and move daily. Compare snapshots over time, never one value.
The API is rate-limited (roughly 20 calls a minute): `itunes_delay` (seconds between calls) defaults to 1.
