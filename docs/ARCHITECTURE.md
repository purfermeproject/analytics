# Architecture

## 1. System architecture

```mermaid
flowchart LR
  U[User browser<br/>Next.js app] -- Supabase Auth (anon key) --> SA[(Supabase Auth)]
  U -- HTTPS + JWT --> API[FastAPI backend]
  API -- verify JWT (JWKS / secret) --> SA
  API -- SQLAlchemy --> PG[(PostgreSQL<br/>Supabase)]
  API -- service-role key --> ST[(Supabase Storage<br/>raw-reports bucket)]
  API -- service account --> GS[Google Sheets API]
  subgraph Backend
    API --> ING[Ingestion pipeline]
    API --> KPI[KPI / analytics engine]
    API --> EXP[Exports]
    API --> SYNC[Sheets sync]
  end
```

- **The browser never holds secrets.** It uses only the Supabase anon key, and only to sign in. All data goes through the API with the user's JWT.
- **PostgreSQL is the source of truth.** Google Sheets is a reporting layer that is rewritten from the database on every sync.
- **Original files are kept unchanged** in storage, separate from processed data. The archive and each extracted file are both stored, so an import can be re-previewed or audited later.

### Ingestion flow

```mermaid
sequenceDiagram
  participant B as Browser
  participant A as API /api/uploads
  participant Z as safe_zip
  participant R as readers
  participant T as templates.identify
  participant P as parse + processor
  participant D as PostgreSQL
  B->>A: multipart upload (ZIP/CSV/XLSX)
  A->>A: store original (Storage)
  A->>Z: extract with limits (bomb/traversal/symlink/nesting)
  Z-->>A: report files (+ ignored list)
  loop each file / worksheet
    A->>R: read raw grid (no header assumption)
    A->>T: score all templates (headers, sheet, path, signatures)
    A->>P: map → parse types → platform hook → derive → validate → keys
    A->>D: compare keys → preview (new/updated/unchanged, conflicts, errors)
  end
  B->>A: approve (commit)
  A->>D: single transaction: supersede, upsert (no blank overwrite), audit rows
  A-->>B: summary; background Google Sheets sync
```

## 2. Entity-relationship diagram

```mermaid
erDiagram
  products ||--o{ product_identifiers : "has marketplace IDs"
  products ||--o{ bundle_components : "bundle of"
  products ||--o{ bundle_components : "component in"
  products ||--o{ ad_performance : "product_id (nullable)"
  products ||--o{ sales_performance : "product_id"
  products ||--o{ inventory_snapshots : "product_id"
  products ||--o{ financial_transactions : "product_id"
  upload_batches ||--o{ imports : contains
  report_templates ||--o{ imports : "identified as"
  imports ||--o{ import_errors : "row errors"
  imports ||--o{ record_changes : "audit / rollback"
  imports ||..o{ ad_performance : "import_id / last_import_id"
  imports ||..o{ sales_performance : ""
  app_users ||..o{ audit_logs : ""

  products { bigint id PK; text internal_sku UK; text name; text category; numeric weight_grams; int pack_size; numeric mrp; numeric cogs; numeric gst_rate; bool is_bundle; text status }
  product_identifiers { bigint id PK; bigint product_id FK; text id_type; text value }
  bundle_components { bigint bundle_id FK; bigint component_id FK; numeric quantity }
  ad_performance { bigint id PK; text record_key UK; text granularity; date period_start; date period_end; bool is_daily; text ad_platform; text sales_channel; text account_id; text campaign_id; text ad_group_id; text ad_id; text keyword; text search_term; numeric impressions; numeric clicks; numeric spend; numeric attributed_orders; numeric attributed_revenue; text attribution_window }
  sales_performance { bigint id PK; text record_key UK; text granularity; date period_start; date period_end; text platform; text order_id; text order_line_id; text sku; numeric gross_sales; numeric discounts; numeric refunds; numeric net_sales; numeric taxes; numeric orders; numeric units_sold; numeric returned_units; numeric cancelled_units; text city; text state; text customer_hash }
  inventory_snapshots { bigint id PK; text record_key UK; date snapshot_date; text platform; text warehouse; numeric available_qty; numeric reserved_qty; numeric in_transit_qty; numeric damaged_qty; bool out_of_stock }
  financial_transactions { bigint id PK; text record_key UK; date transaction_date; date settlement_date; text platform; text transaction_id; text order_id; numeric revenue; numeric marketplace_commission; numeric fulfilment_charges; numeric shipping_charges; numeric other_deductions; numeric refunds; numeric taxes; numeric settlement_amount }
  report_templates { bigint id PK; text key UK; text source_platform; text dataset; text granularity; text verification; jsonb definition }
  upload_batches { uuid id PK; text original_filename; text checksum; text storage_path; jsonb details }
  imports { uuid id PK; uuid batch_id FK; text file_name; text sheet_name; text checksum; text source_platform; text report_type; date report_start; date report_end; int total_records; int inserted_records; int updated_records; int skipped_records; int failed_records; text status; jsonb preview }
  import_errors { bigint id PK; uuid import_id FK; int row_number; text column_name; text severity; text reason }
  record_changes { bigint id PK; uuid import_id FK; text table_name; text record_key; text action; jsonb previous }
  app_users { uuid id PK; text email UK; text role; bool is_active }
```

Supporting tables: `platform_accounts`, `campaign_channel_rules`, `performance_targets`, `app_settings`, `audit_logs` and `sheet_sync_runs`. All fact tables share the same columns: `source_platform`, `granularity`, `period_start/end`, `is_daily`, `currency`, `product_id/ref/ref_type`, `source_report`, `import_id`, `last_import_id` and timestamps.

**Data granularity.** Every fact row carries `granularity`. Analytics always choose **one** level per platform/account and per day or period, using the priority order in `ingestion/datasets.py` (for ads: campaign > ad group > ad > product > keyword > search term). Daily rows take precedence over range rows covering the same days. This makes it impossible to add campaign totals and search-term totals for the same activity.

**Range reports.** Some reports only state a period, such as a monthly Business Report. They are stored with `period_start..period_end` and `is_daily=false`. They count in totals for windows that fully contain them, but not in daily trends. A longer report covering the same scope supersedes shorter ones, and partial overlaps need explicit confirmation.

## 3. Database schema & migrations

- `supabase/migrations/0001_schema.sql` is **generated** from `backend/app/models.py` by `python backend/scripts/generate_schema_sql.py`. A test fails if the two drift apart.
- `supabase/migrations/0002_rls_and_storage.sql` enables RLS on every table and adds read policies that mirror the backend permission matrix (with no write policies for `anon` or `authenticated`). It also adds the `app_role()` helper, an `auth.uid()` stub for plain PostgreSQL and the private `raw-reports` bucket.
- For local SQLite development, set `AUTO_CREATE_TABLES=true` and the tables are created from the ORM.

## 4. Backend API (FastAPI)

The interactive OpenAPI docs are at `/api/docs`. Every route needs authentication and a permission from `auth.PERMISSIONS`.

| Area | Endpoints |
|---|---|
| Identity | `GET /api/me` |
| Upload & imports | `POST /api/uploads` (multipart, `auto_commit`), `GET /api/uploads/{batch}/original`, `GET /api/imports`, `GET /api/imports/{id}`, `GET /api/imports/{id}/raw`, `GET /api/imports/{id}/errors.csv`, `POST /api/imports/{id}/commit` (`force_duplicate`, `replace_overlapping`), `POST /api/imports/commit-batch`, `POST /api/imports/{id}/reject`, `POST /api/imports/{id}/rollback`, `POST /api/imports/{id}/template`, `POST /api/imports/{id}/period`, `POST /api/imports/{id}/mapping`, `GET /api/mapping/fields` |
| Templates | `GET /api/templates`, `GET/PUT /api/templates/{id}` |
| Analytics | `GET /api/analytics/{overview,sales,advertising,platforms,platforms/{key},products,campaigns,profitability,inventory,growth,freshness,filters}`. Common query parameters: `period` (preset) or `start`/`end`, `channels`, `ad_platforms`, `products`, `categories`, `compare`, `grain`, `level`, `by` |
| Products | `GET/POST /api/products`, `PUT/DELETE /api/products/{id}`, `POST /api/products/import` (CSV), `POST /api/products/relink`, `GET /api/products/unmapped` |
| Settings | `GET /api/settings`, `PUT /api/settings/{key}`, `GET/POST/PUT/DELETE /api/channel-rules`, `GET /api/performance-targets`, `PUT /api/performance-targets/{ad_platform}` |
| Sheets | `GET /api/sheets/status`, `PUT /api/sheets/config`, `POST /api/sheets/sync?retry=` |
| Exports | `GET /api/exports/{platform,monthly,weekly,daily,product,campaign,advertising,profitability,inventory,import_history}?format=xlsx\|csv\|pdf`, `GET /api/exports/monthly-consolidated?month=YYYY-MM&format=xlsx\|pdf` |
| Admin | `GET /api/users`, `PUT /api/users/{id}`, `GET /api/audit-logs`, `POST /api/admin/purge-raw-files`, `POST /api/admin/purge-audit-logs` |

## 5. Frontend structure

- `app/layout.tsx` + `providers.tsx` set up the theme (light/dark), toasts and the `AppShell`. The shell handles the auth gate, the collapsible sidebar and the role-aware navigation.
- The global `FilterBar` (period preset or custom range, comparison mode, channels, category, product) keeps its state in the URL, so views can be shared and filters carry across pages.
- There is one route per section: `/`, `/upload`, `/sales`, `/advertising`, `/platforms`, `/platforms/[key]`, `/products`, `/campaigns`, `/profitability`, `/inventory`, `/growth`, `/reports`, `/imports`, `/imports/[id]`, `/product-master`, `/data-mapping`, `/settings` and `/login`.
- Charts (`components/charts.tsx`) follow these rules: one y-axis per chart, fixed colours per entity, 2px lines, crosshair tooltips, and a legend whenever there are two or more series. Missing values render as `—` and never as zero.
