# Report mapping engine

## Template format

Templates live in `backend/app/templates/*.json` (built-in) and in the `report_templates` table (built-in plus user-created). For example:

```json
{
  "key": "google_ads_campaign",
  "name": "Google Ads – Campaign report",
  "source_platform": "google_ads",            // see app/platforms.py SOURCE_PLATFORMS
  "dataset": "ad_performance",                // ad_performance | sales_performance | inventory_snapshots | financial_transactions
  "granularity": "campaign",                  // see app/ingestion/datasets.py GRANULARITIES
  "verification": "unverified",               // unverified | verified | user
  "identify": {
    "filename_patterns": ["campaign"],        // regex on the full path (zip/folder/file)
    "sheet_patterns": [],                      // regex on worksheet name
    "signature_headers": ["re:^impr$", "re:^cost$"],
    "exclude_headers": ["ad group", "search term"],   // presence disqualifies
    "require_path_keyword": false,            // true = platform name must be in the path
    "min_score": 0.55
  },
  "columns": {                                 // standard field -> aliases in priority order
    "date": ["Day", "Date"],
    "spend": ["Cost"],
    "attributed_revenue": ["Conv. value", "re:conversion value"]
  },
  "required_fields": ["campaign_name", "spend"],
  "key_fields": ["account_id", "campaign_id|campaign_name"],   // "a|b" = first non-empty
  "constants": {"ad_platform": "google_ads"},
  "date_mode": "range",                        // daily | range | snapshot
  "options": {
    "dayfirst": true, "date_formats": [], "skip_row_patterns": ["^total\\b"],
    "product_ref_type": null, "key_includes_period": true,
    "derive_net_sales": true, "derive_gross_from_unit_price": false, "aggregate_duplicate_keys": false
  }
}
```

**Header matching** ignores case, punctuation and whitespace, and `₹` is read as `inr`. For example, `"Amount spent (INR)"` matches `amount spent inr`. An alias that starts with `re:` is a regular expression applied to the normalised header. Exact aliases are tried before regex aliases, and each source column is used at most once.

## Identification

For each worksheet and each template, the engine:

1. Scans the first 40 rows for the header row that matches the most template columns. This handles title and date-range lines above the header.
2. Disqualifies the template if a required field is missing, an exclude header is present, or `require_path_keyword` is set and the platform name is not in the path.
3. Otherwise scores it: `0.40 + 0.25·coverage + 0.20·signature + 0.07·file-name + 0.03·sheet-name + 0.05·platform-name-in-path`.
4. Picks the best score at or above `min_score`. If the top two differ by less than 0.02, the import is marked **needs review** (ambiguous) and the user chooses.

A file that matches no template becomes **needs mapping**. A worksheet without tabular data (such as a README) is listed as ignored.

## Processing a matched report

`ingestion/parse.py` works through these steps:

1. Collect the data rows. Fully blank rows are dropped. Total/summary rows and repeated header rows are recorded as **skipped**, with the reason.
2. Parse each mapped column by its field type:
   - Indian number formats, `₹`/`Rs.`/`INR`, `(negative)`, `%`
   - day-first dates, Excel serial dates, and time-zone-aware timestamps converted to Asia/Kolkata
   - booleans and IDs, including Excel's `="00123"`
3. Apply template constants.
4. Hash customer references with a salt; the raw values are dropped.
5. Run the platform processor hook (`ingestion/processors/*`).
6. Resolve the period: a per-row date, per-row start/end columns, a period detected from the preamble or file name, or a manual override.
7. Derive missing values: gross sales from unit price, net sales, and out-of-stock from quantity.
8. Convert currencies to INR. This needs a configured rate; without one the row errors.
9. Validate: required fields, non-negative counts, clicks greater than impressions (warning), and rows with no metrics.
10. Build a deterministic `record_key` from dataset, source, granularity, key fields and period. Duplicates within the file are skipped if identical and flagged as errors if they conflict.

## Manual mapping

When a report is not recognised, the import page has **Map columns**. You pick the header row, platform, data type, reporting level and date mode, then the column for each standard field and the unique-key fields. The engine saves this as a `user` template whose aliases are the exact headers, and reapplies it to the import. Later uploads with the same layout are identified automatically.

## Validating against original reports (to do for each platform)

1. Upload the original report.
2. On the import page, check **Column mapping**, **Not used** and **Not found**, plus the standardised sample.
3. If something is wrong, edit the template JSON in **Data Mapping** (adjust aliases or key fields) or choose **Map columns manually**.
4. Mark the template **verified**. Verified built-ins are never overwritten by code updates.

## Adding a platform (e.g. Blinkit, Zepto, Meesho)

1. Add the source to `SOURCE_PLATFORMS` (and `SALES_CHANNELS` / `AD_PLATFORMS` / `IDENTIFIER_TYPES`) in `app/platforms.py`.
2. Add a processor in `app/ingestion/processors/` (subclass `BaseProcessor`; `path_keywords` and an optional `transform`) and register it in `processors/__init__.py`.
3. Add template JSON in `app/templates/<platform>.json`, built from an original sample.
4. Add a colour in `frontend/src/lib/utils.ts` `ENTITY_COLOR`.

No database migration is needed.
