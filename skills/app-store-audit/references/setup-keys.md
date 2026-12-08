# Setup: API keys, vendor number, app id, config

## 1. Create an App Store Connect API key

App Store Connect → **Users and Access** → **Integrations** → **App Store Connect API** → **Team Keys** → **+**.

| Need | Role |
|---|---|
| Sales reports, Analytics Reports (read) | Admin, Finance or Sales |
| Create the ONGOING Analytics Report request (once per app) | Admin |
| Reviews, versions, app list | App Manager is enough |

Two ways:

- **One key** with the Admin role: simplest.
- **Two keys**: an App Manager key for everyday calls (`key_id`) and an Admin key used only to read reports
  (`reports_key_id`). Safer.

Download the `.p8` file (Apple lets you download it **once**) and keep it outside any repository, for example
`~/.appstoreconnect/private_keys/AuthKey_<KEY_ID>.p8` (the default location the scripts look in), then:

```bash
chmod 600 ~/.appstoreconnect/private_keys/AuthKey_*.p8
```

Note the **Key ID** (10 characters) and the **Issuer ID** (a UUID shown above the key list).

## 2. Vendor number

App Store Connect → **Payments and Financial Reports** (or Sales and Trends → Reports): the number at the top
left, 8 digits starting with 8 or 9. Without it, the Sales part is skipped and download totals come from Analytics.

## 3. App id

The numeric **Apple ID** of the app: App Store Connect → the app → **App Information** → Apple ID, or the number
after `id` in the App Store link. `setup` lists the apps your key can see when none is configured.

## 4. Config file

```bash
python3 -I path/to/skills/app-store-audit/scripts/audit.py init
```

writes `~/.config/app-store-audit/config.json` with permissions 600. It never contains a key, only the path to it.

```json
{
  "issuer_id": "00000000-0000-0000-0000-000000000000",
  "key_id": "ABCDE12345",
  "key_path": "~/.appstoreconnect/private_keys/AuthKey_ABCDE12345.p8",
  "reports_key_id": null,
  "reports_key_path": null,
  "vendor_number": "80000000",
  "data_dir": "~/.local/share/app-store-audit",
  "sales_days": 90,
  "min_sample": 20,
  "provisional_days": 2,
  "cohort_days": 30,
  "apps": [
    {
      "app_id": "1234567890",
      "name": "My App",
      "keywords": {"us": ["photo cleaner", "swipe photos"], "fr": ["trier photos"]},
      "rating_storefronts": ["us", "gb", "fr", "de"]
    }
  ]
}
```

| Key | Meaning |
|---|---|
| `key_path`, `reports_key_path` | Optional; default `~/.appstoreconnect/private_keys/AuthKey_<id>.p8`. |
| `reports_key_id` | Optional second key for Sales + Analytics; falls back to `key_id`. |
| `data_dir` | Where reports and data are stored (outside the repo). |
| `sales_days` | Days of Sales reports to keep up to date (1-365). 60+ for the 30-day comparison. |
| `min_sample` | Below this many devices a rate is shown as "too few". |
| `provisional_days` | Newest usage days excluded from comparisons (Apple still revises them). |
| `cohort_days` | Length of the retention / per-source usage window. |
| `apps[].keywords` | Storefront (2-letter code) → keywords to track in the public search top 200. |
| `apps[].rating_storefronts` | Storefronts where rating counts are read. |
| `apps[].analytics_request_id` | Optional; found automatically. |
| `itunes_delay` | Seconds between public search calls (default 1). |

Several apps can share one config: list them in `apps` and pass `--app <id or name>` to `report` and `chart`.

## 5. Environment variables (optional, override the file)

`ASC_ISSUER_ID`, `ASC_KEY_ID`, `ASC_KEY_PATH`, `ASC_REPORTS_KEY_ID`, `ASC_REPORTS_KEY_PATH`,
`ASC_VENDOR_NUMBER`, `ASC_APP_ID` (comma-separated ids), `APP_STORE_AUDIT_DATA` (data folder),
`APP_STORE_AUDIT_CONFIG` (config file path).

## 6. Check

```bash
python3 -I path/to/skills/app-store-audit/scripts/audit.py setup
```

Every line should be `[OK]`. `[TODO] no active ONGOING Analytics Report request` means the one-time request is
missing: `create-request --app <id> --yes` creates it (a write in App Store Connect), and files arrive 1-2 days later.

Typical errors: HTTP 401 = issuer id, key id and `.p8` do not match (or the key was revoked, or the clock is off);
HTTP 403 on Sales or Analytics = the key's role is too low.
