# Market numbers: sources and method

Every figure in the main README, where it comes from, and how to check it. Checked on 2026-12-09.

## How many photo cleaners are there?

**1,770 apps** whose name says they clean photos, videos, storage or a phone, found in 13 App Store
storefronts on 2026-12-09. 917 of them were released in 2026 (first release date as Apple reports it).

How it was counted ([`tools/count_apps.py`](../../tools/count_apps.py), public iTunes Search API, no account):

1. 8 English searches (`photo cleaner`, `clean photos`, `camera roll cleaner`, `delete photos`,
   `duplicate photos`, `storage cleaner`, `phone cleaner`, `swipe photos`) in 13 storefronts (US, UK, Canada,
   Australia, India, France, Germany, Spain, Italy, Brazil, Mexico, Japan, Korea), plus 2 searches in the local
   language in each non-English storefront. 120 calls, up to 200 results each.
2. Results merged by App Store id: 3,269 distinct apps answered at least one search.
3. App names read two ways:
   - **1,991** have a cleaning word in their name (clean, declutter, nettoyer, aufräumen, limpiar, 整理, 정리...)
     or a delete/duplicate word next to a photo or video word.
   - **1,770**, the figure quoted, also say *what* they clean: photos, videos, gallery, storage, space or
     phone. Names about speakers, mail, removing objects or watermarks from a photo, or recovering deleted photos
     are left out. "Boost Cleaner" alone is not counted.

Both are **lower bounds**: Apple returns at most 200 results per search, apps with other names are missed,
and only 13 storefronts were searched. The list of apps is in [`photo-cleaners.csv`](photo-cleaners.csv)
(public App Store data only: id, name, seller, release date), the totals in
[`photo-cleaners.json`](photo-cleaners.json). Rerun it with `python3 -I tools/count_apps.py --out
docs/market/photo-cleaners.csv` (10 to 30 minutes: Apple allows about 20 calls a minute and slows down busy clients).

## The App Store

| Figure | Source |
|---|---|
| 2,172,472 apps on the App Store; 9,100,620 app submissions reviewed in 2025, 2,093,244 rejected (23 %) | [Apple, 2025 App Store Transparency Report](https://www.apple.com/legal/app-store/transparency/2025/) |
| 557,000 new iOS apps released in 2025, up 24 % from 448,000 in 2024 | [Appfigures, December 5, 2025](https://appfigures.com/resources/insights/20251205/2-the-app-store-just-logged-its-biggest-release-year-in-nearly-a-decade) |

## AI assistants as a source of traffic

| Figure | Source |
|---|---|
| AI assistants send 0.60 % of website traffic, search engines 26.57 % (November 2026 data) | [Ahrefs, AI vs Search traffic benchmark](https://ahrefs.com/benchmarks/ai-vs-search) |
| 37.6 % of the sources ChatGPT cites when it recommends mobile apps are App Store pages (125,000+ answers, US, May 2026) | [AppTweak](https://www.apptweak.com/en/aso-blog/which-sources-do-ai-search-engines-cite-when-recommending-mobile-apps) |
| 46 % of the apps ChatGPT recommended were still recommended two months later, 85 % for an App Store top 10 | [AppTweak, December 2, 2026](https://www.apptweak.com/en/aso-blog/stability-chatgpt-app-recommendations) |

These are website and search studies; none measures App Store downloads. For one app's own downloads, the only
source is App Store Connect's Detailed analytics reports, which is what the `ai-referrals` skill reads.

## Skills for app developers

On 2026-12-09, none of the 10 most-starred GitHub repositories under the topics `claude-skills` and
`agent-skills` was aimed at app developers. The most-starred App Store skill repositories then were
[appeeky/aso-skills](https://github.com/appeeky/aso-skills) (about 2,400 stars, data from a paid API),
[rorkai/app-store-connect-cli-skills](https://github.com/rorkai/app-store-connect-cli-skills) (about 1,200) and
[rshankras/claude-code-apple-skills](https://github.com/rshankras/claude-code-apple-skills) (about 900).
Star counts move every day: check the links.
