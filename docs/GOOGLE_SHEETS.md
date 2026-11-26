# Google Sheets integration

PostgreSQL remains the source of truth. Google Sheets is a reporting and collaboration copy.

## Setup (service account)

1. In Google Cloud Console, create a project and enable the **Google Sheets API**. The Google Drive API is optional; the app only writes to a spreadsheet you share with it.
2. Create a **service account** and a JSON key.
3. Give the key to the backend only:
   - `GOOGLE_SERVICE_ACCOUNT_JSON='{"type":"service_account",...}'` (one line), or
   - `GOOGLE_SERVICE_ACCOUNT_FILE=/run/secrets/sa.json`
4. Create or choose the master spreadsheet and **share it with the service account email** (Editor).
5. In the app, open **Settings → Google Sheets**, paste the spreadsheet URL or ID, and save.

## Behaviour

- **Tabs created and maintained:** Executive Summary, Daily, Weekly, Monthly, Quarterly and Yearly Performance, Platform, Product, Advertising and Campaign Performance, Profitability, Inventory, Master Sales Data, Master Advertising Data, Product Master, Import History.
- **Batched calls:** each sync makes one metadata call, one `addSheet` batch (only when tabs are missing), one `values:batchClear` and one `values:batchUpdate`.
- **No duplicate rows:** every managed tab is rewritten in full, so a sync is idempotent. Tabs you add yourself are never touched.
- **No formula injection:** values are written with `RAW`, so report text is never evaluated as a formula.
- **When it runs:** automatically in the background after imports and rollbacks (can be switched off), from **Sync now** in Reports or Settings, and from **Retry** after a failure. HTTP 429 and 5xx responses are retried with exponential backoff.
- **Status:** the last run, the last successful run, rows per tab and the full error text appear in Settings (`sheet_sync_runs` table).
- **Size cap:** master data tabs are capped by `SHEETS_MAX_MASTER_ROWS` (default 50,000) to stay well inside Sheets limits. Use exports or the database for full history.

## Connecting a personal Google account (OAuth): not built

Personal-account OAuth is **not implemented**. The service account route covers the requirement without storing user refresh tokens. To add it, you would need an OAuth client (consent screen), a redirect endpoint, encrypted storage for the refresh token, and a `SheetsClient` built from user credentials. The client class already accepts any `google.auth` credentials object.
