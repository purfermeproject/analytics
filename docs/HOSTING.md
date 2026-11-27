# Hosting Pur' Ferme Analytics on PostgreSQL (no Supabase needed)

The app needs three things: a **PostgreSQL database**, the **backend** (Python API) and the **website**.
Login is built in (email + password) and original report files are stored inside PostgreSQL,
so nothing else is required.

Pick **Option A** (managed, mostly clicks) or **Option B** (one server with Docker).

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

## After hosting
- The hosted app starts empty: upload your reports (Upload Reports → Import all ready reports) and add recharges.
- **Free Render sleeps** after ~15 minutes idle; the first page then takes up to a minute (paid plan ~$7/month stays awake).
- **Backups**: Neon keeps point-in-time history (free tier: short window). For Option B, schedule
  `docker compose -f docker-compose.prod.yml exec db pg_dump -U purferme purferme > backup.sql`.
- **Updates**: pushes to the deployed branch redeploy Render and Vercel automatically (Option B: `git pull` and the
  `docker compose … up -d --build` command again). Database changes are applied automatically on start.
- Keep `DATABASE_URL`, `APP_SECRET_KEY` and `ADMIN_PASSWORD` secret — never put them in Vercel or in the code.
