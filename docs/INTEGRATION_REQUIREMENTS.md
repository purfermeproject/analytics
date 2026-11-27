# Remaining integration requirements

The application is complete end to end: upload, processing, database, KPIs, dashboards, Sheets and exports. What remains is **validating each platform's report layout against original files** and supplying **credentials**. Nothing here was guessed silently. Every starter template is marked `unverified` in the app until it has been checked.

## 1. Original sample reports needed

For each report, please provide an original download, unmodified (a short date range is fine; values can be real or redacted, but keep the headers). The app then maps it and marks the template verified (see MAPPING_ENGINE.md).

| Platform | Reports to supply | Current template status |
|---|---|---|
| Amazon Ads | **Campaign Manager export validated** (SP/SB/SD in one file; month from file name or chosen after upload; impressions estimated from clicks ÷ CTR). Also: Sponsored Products campaign, advertised product, targeting, search term reports. | Starter templates from documented headers (both legacy "7 Day Total Sales" and newer "Sales/Purchases" names). **Unverified.** SB/SD not yet templated. |
| Amazon Seller Central | Business Report (by child ASIN, and by date), Manage FBA Inventory, Settlement flat file V2, Returns report | Starter templates. Settlement amount classification (principal, commission, FBA fees, ...) **must be confirmed**. Returns not yet templated. |
| Flipkart Seller Hub | Sales report, Returns report, Settlement / payments report, Inventory listing | **Generic templates.** Column names are not known reliably, so they only match when "Flipkart" is in the path. Returns are detected from "Event Type" text. |
| Flipkart Ads | Flipkart Ads → Reports → campaign report, monthly | **Validated** against an original Oct 2026 report: period from the Start/End Time lines; Views = impressions; orders = Total converted units; revenue = Total Revenue (Rs.). File name must contain 'Flipkart'. |
| Shopify | Orders export (CSV), Sales by product, Sessions over time | Orders export uses the documented column set, with order-level values on the first line. Confirm how discounts appear (Lineitem discount vs Discount Amount) for your store. |
| Meta Ads | Ads Manager exports at campaign / ad set / ad level (Day breakdown optional) | **Campaign template validated** against original monthly exports (Jul–Nov 2026): purchases from Results when the indicator is a pixel purchase, purchase value = Purchase ROAS × spend. Ad set / ad templates still unverified. |
| Google Ads | Campaign / ad group / keyword / search term reports (UI download with the Day segment) | Starter templates. Title lines and "Total:" rows are handled. |
| Swiggy Instamart | Sales report, City performance, Inventory report, Ads report | **Ads campaign report validated** (Jul–Nov 2026 originals: spend = TOTAL_BUDGET_BURNT, orders = TOTAL_CONVERSIONS, revenue = TOTAL_GMV, period from From/To Date). Sales / city / inventory still **generic.** Matches only when "Instamart"/"Swiggy" is in the path. Values are treated as consumer sales (GMV). Set the brand realisation % in Settings. |

## 2. Business inputs needed for accurate profitability
- COGS, GST rate and marketplace identifiers for every product (Product Master, CSV import supported).
- Bundle compositions.
- Instamart brand realisation % (consumer price → invoice to Instamart).
- Shopify payment gateway %, shipping cost per order and packaging cost per order, if not in any report.
- Campaign → sales channel rules for Meta and Google (e.g. campaigns containing "Amazon" → Amazon).
- Performance targets per ad platform, to switch on campaign signals.

## 3. Credentials
| Item | Used for | Where to set |
|---|---|---|
| Supabase URL, anon key, service-role key, DB connection string | Auth, database, storage | Backend env / frontend env |
| Google service account JSON plus a shared spreadsheet | Google Sheets sync | Backend env + Settings |

## 4. Not built (phase 4)
These are **not** implemented and are not shown in the UI as working features:
- Automated platform API pulls: Amazon SP-API / Ads API, Flipkart, Shopify Admin API, Meta Marketing API, Google Ads API. Each needs app registration and OAuth credentials from that platform. Uploads remain the supported path.
- Inventory forecasting, advertising budget recommendations, anomaly detection, automated or emailed management reports.
- Google OAuth (personal account) for Sheets. A service account is supported instead.
- Repeat purchase rate. The data is captured (salted customer hash on Shopify orders), but no KPI is computed from it yet.
- Customer acquisition cost. This needs a new-customer flag per order, which the current reports do not provide.

The architecture already allows these: the processors registry, `report_templates`, `platform_accounts` and the KPI engine are platform-agnostic.
