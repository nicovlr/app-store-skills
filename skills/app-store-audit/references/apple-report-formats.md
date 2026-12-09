# Apple report formats used by the skill

Column names are Apple's. All files are tab-separated, often gzip-compressed. Only the columns the scripts read
are listed.

## Sales and Trends: `GET /v1/salesReports`

Filters: `filter[frequency]=DAILY`, `filter[reportType]=SALES`, `filter[reportSubType]=SUMMARY`,
`filter[vendorNumber]=<vendor number>`, `filter[reportDate]=YYYY-MM-DD` (a Pacific day). Response: gzip TSV.
Apple keeps daily reports for 365 days; the scripts keep a local copy of every day they fetched.

| Column | Use |
|---|---|
| `Apple Identifier` | App id; filter on it (the file covers all apps of the account). |
| `SKU`, `Parent Identifier` | In-app purchases point to their app's SKU. |
| `Product Type Identifier` | 1 / 1F / 1T / F1 first download, 3* redownload, 7* update, IA* / FI* in-app purchase. |
| `Units` | Count (negative for refunds). |
| `Begin Date` | `MM/DD/YYYY`, Pacific day. |
| `Country Code`, `Device` | Breakdowns. |

## Analytics Reports

Chain: `GET /v1/apps/{id}/analyticsReportRequests` (find the ONGOING one) →
`GET /v1/analyticsReportRequests/{id}/reports` → `GET /v1/analyticsReports/{id}/instances?filter[granularity]=DAILY`
→ `GET /v1/analyticsReportInstances/{id}/segments` → download each segment's pre-signed `url`
(no Authorization header) and check its `checksum` (MD5 of the downloaded bytes).
Creating the request: `POST /v1/analyticsReportRequests` with `accessType: ONGOING` (Admin key, write).

Files are stored as `<data>/<app id>/analytics/<folder>/<processingDate>.tsv`.

### App Downloads Standard → `downloads/`

`Date`, `App Apple Identifier`, `Download Type` (First-time download, Redownload, Restore, ...), `App Version`,
`Device`, `Platform Version`, `Source Type`, `Page Type`, `Pre-Order`, `Territory`, `Counts`.
Each file holds 2 dates; each date is in 2 files.

### App Store Installation and Deletion Standard → `installs/`

`Date`, `App Apple Identifier`, `Event` (Install, Delete), `Download Type` (empty for Delete), `App Version`,
`Device`, `Platform Version`, `Source Type`, `Page Type`, `App Download Date`, `Territory`, `Counts`,
`Unique Devices`. Revised for about 3 days.

### App Sessions Standard → `sessions/`

`Date`, `App Apple Identifier`, `App Version`, `Device`, `Platform Version`, `Source Type`, `Page Type`,
`App Download Date`, `Territory`, `Sessions`, `Total Session Duration` (seconds), `Unique Devices`.
Revised for about 3 days.

### App Downloads Detailed → `downloads-detailed/`

Same columns as Standard plus `Source Info` (referring app bundle id or website), `Campaign`, `Page Title`.
Rows under 5 are dropped. Read by `referrers` for names only.

### App Store Discovery and Engagement Detailed → `discovery-detailed/`

`Date`, `Event` (Impression, Page view, Tap), `Page Type`, `Source Type`, `Source Info`, `Engagement Type`
(Get, Open, ...), `Device`, `Territory`, `Counts`, `Unique Counts`. Rows under 5 are dropped. `referrers` adds up
`Counts` of `Page view` rows per referrer (`Unique Counts` cannot be added across rows).

### App Crashes → `crashes/`

Often no file at all for small apps. When present, the report sums the first column whose name contains "crash";
check the header of the first file you receive.

### Not used (and why)

- App Store Discovery and Engagement *Standard*: impressions and page views use per-row unique counts that cannot be added
  across rows; left out rather than reported wrong.

## Source Type values

`App Store search`, `App Store browse`, `App referrer`, `Web referrer`, `Unavailable`, plus rarer values
(`Institutional purchase`, `Event notification`, ...). `Page Type`: `Product page`, `No page`
(e.g. downloaded straight from search results), `Store sheet` (an in-app App Store sheet), ...

## Public iTunes Search API (no account)

- `https://itunes.apple.com/search?term=...&country=us&entity=software&limit=200`: rank = position of the
  app's `trackId`.
- `https://itunes.apple.com/lookup?id=<app id>&country=us`: `userRatingCount`, `averageUserRating`.

## Public reviews feed (no account)

`https://itunes.apple.com/<country>/rss/customerreviews/page=<1-10>/id=<app id>/sortby=mostrecent/json`: the 500
most recent written reviews per storefront, with `im:rating` and `im:version`. Used by `reviews --store`.

## App metadata (read-only)

`GET /v1/apps/{id}/appInfos` then `GET /v1/appInfos/{id}/appInfoLocalizations` (`locale`, `name`, `subtitle`), and
`GET /v1/apps/{id}/appStoreVersions` then `GET /v1/appStoreVersions/{id}/appStoreVersionLocalizations` (`locale`,
`keywords`, `whatsNew`, `promotionalText`). Used by `keywords lint` and `release-notes`.

## Reviews

`GET /v1/apps/{id}/customerReviews?sort=-createdDate&include=response`: a review has a reply when its
`response` relationship is not empty. Posting a reply: `POST /v1/customerReviewResponses` (write, needs the user's
OK on the exact text).
