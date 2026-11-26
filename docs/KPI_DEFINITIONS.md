# KPI definitions

All ratios are computed from **aggregated base values** for the selected period and filters. They are never averages of daily ratios. Missing inputs give *unavailable* (`—`), never 0, and division by zero is also unavailable. Amounts are in INR (Asia/Kolkata dates).

## Advertising

| Metric | Formula |
|---|---|
| CTR | clicks ÷ impressions × 100 |
| CPC | spend ÷ clicks |
| CPM | spend ÷ impressions × 1,000 |
| CVR | attributed orders ÷ clicks × 100 |
| CPO / CPA | spend ÷ attributed orders |
| ROAS | attributed revenue ÷ spend |
| ACOS | spend ÷ attributed revenue × 100 |
| TACOS | spend ÷ total channel revenue × 100 |
| New-to-brand orders | as reported (Amazon), otherwise unavailable |

**Attributed revenue comes from the ad platform. It is never added to sales revenue.** Platforms can claim the same order, and attribution windows differ (Amazon 7d/14d, Meta's attribution setting, Google's conversion settings). For both reasons, the cross-platform "blended ROAS" carries a warning, and **MER** is the main cross-platform efficiency measure.

## Sales

| Metric | Formula |
|---|---|
| Revenue | net sales (or gross sales, set in Settings → revenue basis); falls back to the other when only one is reported |
| AOV | revenue ÷ orders |
| ASP | revenue ÷ units sold |
| Return rate | returned units ÷ units sold × 100 |
| Cancellation rate | cancelled units ÷ units sold × 100 |
| Session conversion | orders ÷ sessions × 100 (only where a sessions report exists) |
| Platform contribution | channel revenue ÷ total revenue × 100 |
| MER | total revenue ÷ total ad spend |

Order-line reports count each order once. Order-level money (taxes, shipping, refunds) sits on the first line only.

## Financial

| Metric | Definition |
|---|---|
| Revenue ex-GST | revenue − reported taxes when prices include GST; otherwise revenue ÷ (1 + GST rate). The rate is the product's GST rate, or the default rate. If no rate is known the figure is **provisional**. |
| Net realised revenue | revenue ex-GST × channel realisation % (e.g. Instamart consumer sales → brand revenue), if configured |
| COGS | units sold × product COGS (Product Master). Coverage below 100% makes the figure **provisional**. |
| Gross profit / margin | realised revenue − COGS; ÷ realised revenue |
| Marketplace fees | absolute sum of commission, fulfilment, shipping, packaging and other deductions from settlement reports, plus optional configured per-order costs |
| Contribution margin | gross profit − fees − ad spend attributed to the channel |
| Break-even ROAS | realised revenue ÷ (gross profit − fees), i.e. 1 ÷ contribution margin before advertising |

Profitability is marked **provisional** whenever COGS, a GST rate, the Instamart realisation % or a required settlement report is missing.

## Inventory

| Metric | Definition |
|---|---|
| Available inventory | latest snapshot on or before the end date, per platform × product (summed across warehouses) |
| Average daily sales | product units sold over the velocity window (default 30 days) ÷ window days |
| Days of cover | available ÷ average daily sales |
| Out-of-stock days | snapshot dates in the window with zero available stock |
| Sell-through | units sold ÷ (units sold + available) × 100 |
| Reorder quantity | max(0, average daily sales × (lead time + safety days) − available − in transit) |
| Alerts | out of stock, or cover below the low-cover threshold |

## Periods

The presets are today, yesterday, last 7/30/90 days, this or last week, month to date, last month, quarter to date or last quarter (Indian FY quarters: Q1 = Apr–Jun), FY to date, last financial year, calendar year to date, last calendar year, and a custom range.

Comparisons can be:
- the previous period of equal length (whole months compare to the previous whole months),
- the same days of the previous month, or
- the same dates last year.

The Growth page also shows DoD, WoW, MoM, QoQ and YoY "to date" comparisons. Trend buckets are day, ISO week, month, FY or calendar quarter, and FY or calendar year. Reports that cover a longer period than a bucket count in totals only. The UI says so.
