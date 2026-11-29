# Hosting Pur' Ferme Analytics on PostgreSQL (no Supabase needed)

The app needs three things: a **PostgreSQL database**, the **backend** (Python API) and the **website**.
Login is built in (email + password) and original report files are stored inside PostgreSQL,
so nothing else is required.

Pick **Option A** (managed, mostly clicks), **Option B** (one server with Docker) or **Option C** (everything on Vercel).

---

## Option A — Neon (PostgreSQL) + Render (backend) + Vercel (website)

### 1. PostgreSQL
Any PostgreSQL 14+ works. Free, permanent option: **neon.tech** → New project → region **Asia Pacific (Singapore)**
or the closest to India → copy the **connection string** (`postgresql://…?sslmode=require`).
(Render's own PostgreSQL also works, but its free database expires after 30 days.)

You don't create tables yourself — the backend does it on first start.

### 2. Backend on Render
1. render.com → sign in with GitHub → **New → Blueprint** → choose the `analytics` repository and the branch
   `claude/purferme-analytics-app-mihn52` (or `main` after merging). Render reads `render.yaml`.
2. Fill in:
   - `DATABASE_URL` — the connection string from step 1 (paste it as given)
   - `ADMIN_EMAIL` — your email (your first login)
   - `ADMIN_PASSWORD` — a first password (at least 10 characters; change it after signing in)
   - `CORS_ORIGINS` — put `https://example.com` for now; you'll update it in step 4
3. Deploy. Check `https://<your-service>.onrender.com/api/health` → `{"status":"ok","auth_mode":"local","storage":"database"}`.

### 3. Website on Vercel
1. vercel.com → **Add New → Project** → import `analytics` (same branch). **Root Directory: `frontend`**.
2. Environment variables:
   - `NEXT_PUBLIC_API_URL` = `https://<your-service>.onrender.com`
   - `NEXT_PUBLIC_AUTH_MODE` = `local`
3. Deploy and copy the site URL.

### 4. Connect
Render → service → **Environment** → `CORS_ORIGINS` = your Vercel URL → Save (redeploys).
Open the Vercel URL → sign in with `ADMIN_EMAIL` / `ADMIN_PASSWORD` → **Settings → My password** to change it.
Add colleagues in **Settings → Users & roles → Add user** (a temporary password is shown once).

---

## Option B — one server (VPS) with Docker
Any Linux server (e.g. AWS Lightsail, DigitalOcean, Hostinger VPS; 2 GB RAM is enough) with Docker installed:

```bash
git clone -b claude/purferme-analytics-app-mihn52 https://github.com/purfermeproject/analytics.git
cd analytics
cp .env.production.example .env      # then edit .env: passwords, your domain/IP
docker compose -f docker-compose.prod.yml up -d --build
```

This runs PostgreSQL, the backend and the website on the same machine (data stays in the `pgdata` volume).
Put a domain + HTTPS in front with e.g. Caddy or Nginx (see the comment in `docker-compose.prod.yml`).

---

## Option C — everything on Vercel (website + backend + Neon PostgreSQL)

Two Vercel projects from the same repository: one for the backend (Python function), one for the website.

**Limits to know:** each upload can be at most ~4.5 MB (upload reports one by one or split big ZIPs);
each request can run up to 60 s. Vercel's free Hobby plan is for non-commercial use — a business tool officially needs Pro.

### 1. Backend project
1. vercel.com → **Add New → Project** → import `analytics`, branch `claude/purferme-analytics-app-mihn52` (or `main`).
2. **Root Directory: `backend`**. Framework preset: *Other*. Leave build settings empty (`vercel.json` handles it).
3. Before deploying, open the project's **Storage** tab → **Create Database → Neon (Postgres)** → region Singapore → connect it.
   This adds `DATABASE_URL` automatically.
4. **Settings → Environment Variables** (Production):

   | Name | Value |
   |---|---|
   | `AUTH_MODE` | `local` |
   | `STORAGE_BACKEND` | `database` |
   | `RUN_MIGRATIONS` | `true` |
   | `AUTO_CREATE_TABLES` | `false` |
   | `ENVIRONMENT` | `production` |
   | `SHEETS_AUTO_SYNC` | `false` (set `true` after the Google Sheets setup below) |
   | `MAX_UPLOAD_BYTES` | `4000000` |
   | `APP_SECRET_KEY` | a long random value (e.g. from `python -c "import secrets;print(secrets.token_urlsafe(48))"`) |
   | `ADMIN_EMAIL` | your email (first login) |
   | `ADMIN_PASSWORD` | a first password (10+ chars, upper + lower case + a digit) |
   | `CORS_ORIGINS` | `https://example.com` for now — updated in step 3 |

5. Deploy (or **Redeploy** after adding variables). Check `https://<backend>.vercel.app/api/health`
   → `{"status":"ok","auth_mode":"local","storage":"database"}`. The first request creates the tables.

### 2. Website project
1. **Add New → Project** → import `analytics` again (same branch). **Root Directory: `frontend`** (Next.js is detected).
2. Environment variables: `NEXT_PUBLIC_API_URL` = `https://<backend>.vercel.app`, `NEXT_PUBLIC_AUTH_MODE` = `local`.
3. Deploy and copy the site URL.

### 3. Connect
Backend project → **Settings → Environment Variables** → `CORS_ORIGINS` = the website URL → **Redeploy**.
Open the website → sign in with `ADMIN_EMAIL` / `ADMIN_PASSWORD` → **Settings → My password** to change it.

Never put `DATABASE_URL`, `APP_SECRET_KEY` or `ADMIN_PASSWORD` in the website project.

---

## Google Sheets copy of your data (optional, recommended)

The app keeps its data in PostgreSQL and writes a **Google Sheet** copy automatically after every import,
recharge or wallet change. Tabs include **Ad Spend & Wallet** (month × platform: spend, GST, recharged,
wallet balance, clicks, orders, revenue, ROAS), **Recharges** (every top-up with date and payment mode),
**Master Advertising Data**, **Master Sales Data**, monthly/weekly/daily performance and import history.
The sheet is rewritten on each sync — make changes in the app, not in the sheet.

1. **Google Cloud project:** console.cloud.google.com → create a project → **APIs & Services → Library** →
   enable **Google Sheets API**.
2. **Service account:** **IAM & Admin → Service Accounts → Create** (any name, no roles needed) → open it →
   **Keys → Add key → JSON**. A `.json` file downloads. Keep it private.
3. **Spreadsheet:** create a new Google Sheet (e.g. "Pur' Ferme Data") → **Share** → paste the service
   account's email (`…@….iam.gserviceaccount.com`, shown in the JSON as `client_email`) → **Editor**.
4. **Vercel → backend project → Settings → Environment Variables:**
   - `GOOGLE_SERVICE_ACCOUNT_JSON` = the **entire contents** of the `.json` file (open it in Notepad, copy all)
   - `GOOGLE_SHEETS_SPREADSHEET_ID` = the long ID in the sheet's URL, between `/d/` and `/edit`
   - `SHEETS_AUTO_SYNC` = `true`
   Then **Redeploy**.
5. In the app: **Settings → Google Sheets → Sync now**. The tabs appear in your sheet within a few seconds.

## After hosting
- The hosted app starts empty: upload your reports (Upload Reports → Import all ready reports) and add recharges.
- **Free Render sleeps** after ~15 minutes idle; the first page then takes up to a minute (paid plan ~$7/month stays awake).
- **Backups**: Neon keeps point-in-time history (free tier: short window). For Option B, schedule
  `docker compose -f docker-compose.prod.yml exec db pg_dump -U purferme purferme > backup.sql`.
- **Updates**: pushes to the deployed branch redeploy Render and Vercel automatically (Option B: `git pull` and the
  `docker compose … up -d --build` command again). Database changes are applied automatically on start.
- Keep `DATABASE_URL`, `APP_SECRET_KEY` and `ADMIN_PASSWORD` secret — never put them in Vercel or in the code.

## Moving existing data into the hosted database

Data you entered while running the app on your computer (recharges, wallets, imports) can be copied into any
database without deleting or overwriting anything already there. Running it twice copies nothing twice.

```bash
cd backend
# check first (writes nothing), then copy
DATABASE_URL="<target database connection string>" python scripts/copy_old_data.py data/purferme.db --check
DATABASE_URL="<target database connection string>" python scripts/copy_old_data.py data/purferme.db --files storage
```
