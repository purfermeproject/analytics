# Pur’ Ferme Analytics

Business intelligence and reporting for **Purferme Project Private Limited**. You upload the original reports from Amazon, Flipkart, Shopify, Swiggy Instamart, Meta Ads and Google Ads. The app then:

**Upload ZIP files → identify & process reports → update PostgreSQL and Google Sheets → view business performance**

| Layer | Technology |
|---|---|
| Frontend | Next.js 15 (App Router, TypeScript), Tailwind CSS, shadcn-style components, Recharts, SWR |
| Backend | Python, FastAPI, Pandas, OpenPyXL/xlrd, Pydantic, SQLAlchemy 2 |
| Data | PostgreSQL via Supabase (source of truth), Supabase Storage (original reports), Supabase Auth, row-level security |
| Integrations | Google Sheets API v4 (service account); platform APIs planned for phase 4 |

## What works today

| Area | Status |
|---|---|
| ZIP / CSV / XLS / XLSX upload, multiple files, drag and drop, progress, nested folders and ZIPs | ✅ |
| Upload hardening: ZIP bombs, path traversal, symlinks, nesting, size and member limits | ✅ |
| Report identification from columns, sheet names, file/folder names and preamble metadata | ✅ |
| Configurable templates (JSON), with 26 starter templates across 8 report sources | ✅ (**unverified**, see below) |
| Manual column mapping for unknown reports, saved as a reusable template | ✅ |
| Preview before import: platform, report type, period, mapped and unmapped columns, new/updated/duplicate rows, missing products, row-level errors | ✅ |
| Upserts by deterministic record keys; overlapping periods update rather than duplicate; blanks never overwrite values | ✅ |
| Range-report supersede and conflict detection; file checksum duplicate detection | ✅ |
| Audit trail, safe rollback, atomic commits (a failed import leaves data untouched) | ✅ |
| KPI engine: advertising, sales, financial and inventory metrics, ratios computed from aggregates | ✅ |
| Granularity-safe totals (campaign, search-term, product and order-line levels never summed together) | ✅ |
| Attribution separation (actual sales vs attributed revenue), MER, campaign → channel rules | ✅ |
| Dashboards: all 15 sections, global filters, comparisons, Indian FY, light/dark mode, mobile layout | ✅ |
| Profitability with GST handling, realisation %, settlement fees, provisional flags | ✅ |
| Inventory cover, sell-through, out-of-stock days, reorder quantities, alerts | ✅ |
| Google Sheets sync (16 tabs, batched, idempotent, retry, status) | ✅ (needs a service account) |
| Exports: Excel, CSV, PDF, consolidated monthly report | ✅ |
| Supabase Auth, 4 roles, RBAC on every API route, RLS policies, audit log, retention controls | ✅ |
| Automated platform API pulls, forecasting, anomaly detection, email reports (phase 4) | ⏳ Not built. The UI does not show placeholders for these. |

> **Important: the platform templates are starting points, not verified schemas.** They were written from publicly documented column names. None has been checked against an original file from your accounts, so they are labelled `unverified` in the app. The Flipkart and Instamart templates are generic and only match when the platform name is in the file or ZIP path. See [docs/INTEGRATION_REQUIREMENTS.md](docs/INTEGRATION_REQUIREMENTS.md) for the samples needed to verify each one.

## Quick start (local, no external services)

```bash
# Backend (SQLite, login disabled, local file storage)
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
python scripts/load_sample_data.py      # optional: SYNTHETIC demo data (Oct 2026)
uvicorn app.main:app --reload --port 8000
```

```bash
# Frontend
cd frontend
cp .env.example .env.local
npm install
npm run dev                              # http://localhost:3000
```

The demo data covers October 2026. In the date filter, choose **Custom range → 1–31 Oct 2026**. API docs are at http://localhost:8000/api/docs.

### Full stack with Docker (PostgreSQL + API + web)

```bash
docker compose up --build
docker compose exec backend python scripts/load_sample_data.py   # optional demo data
```

## Repository layout

```
backend/
  app/
    main.py                FastAPI app, startup seeding
    config.py              environment configuration
    models.py              relational schema (SQLAlchemy)
    auth.py                Supabase JWT verification, roles & permission matrix, audit
    platforms.py           sources, sales channels, ad platforms, identifier types
    ingestion/             safe_zip · readers · templates (identification) · parse (mapping engine)
                           normalize · datasets (standard fields) · pipeline (preview/commit/rollback)
                           processors/ (amazon, flipkart, shopify, meta, google_ads, instamart)
    templates/*.json       starter report templates
    kpi/                   metrics (formulas) · periods (FY, comparisons) · data (loading, granularity) · analytics
    sheets/                Google Sheets client and sync
    exports/ reports.py    Excel/CSV/PDF builders and shared report tables
    api/                   REST endpoints
    samples.py             SYNTHETIC sample-data generator (tests and demos only)
  scripts/                 generate_schema_sql.py · load_sample_data.py
  tests/                   112 unit and integration tests
frontend/src/
  app/                     one route per sidebar section (+ /imports/[id], /platforms/[key], /login)
  components/              shell (sidebar, RBAC), filter bar, charts, data table, UI primitives
  lib/                     API client, filters (URL state), Supabase auth, formatting
backend/migrations/       0001_schema.sql (generated) · 0002_rls_and_storage.sql
sample_data/               SYNTHETIC SAMPLE_*.zip files (not original platform reports)
docs/                      architecture, ERD, mapping engine, KPIs, Sheets, deployment, integration requirements
```

## Tests

```bash
cd backend
python -m pytest -q                                   # SQLite
TEST_DATABASE_URL=postgresql+psycopg://user:pw@localhost/purferme_test python -m pytest -q   # PostgreSQL + migrations
```

The tests cover ZIP safety, value parsing, report identification, platform processors, duplicate prevention, overlapping and historical updates, blank-value protection, rollback and its conflicts, failure atomicity, manual mapping, KPI formulas, granularity and attribution rules, period logic, profitability, inventory, filters, the API end to end, exports, RBAC, Sheets sync batching and idempotency, and migration drift. All of them use synthetic data.

## Documentation

- [Architecture, ERD, API and frontend structure](docs/ARCHITECTURE.md)
- [Mapping engine and adding platforms](docs/MAPPING_ENGINE.md)
- [KPI definitions and calculation rules](docs/KPI_DEFINITIONS.md)
- [Google Sheets integration](docs/GOOGLE_SHEETS.md)
- [**Hosting step by step (all on Vercel, Render + Vercel, or one server with Docker)**](docs/HOSTING.md)
- [Deployment (Supabase, hosting, security, backups)](docs/DEPLOYMENT.md)
- [Remaining integration requirements](docs/INTEGRATION_REQUIREMENTS.md)
