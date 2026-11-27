# Hosting Pur' Ferme Analytics (Supabase + Render + Vercel)

About 30–45 minutes. You need a GitHub login (the code is in `purfermeproject/analytics`).

## 1. Supabase — database, login, file storage
1. Go to supabase.com → **New project**. Name: `purferme-analytics`, Region: **Mumbai (ap-south-1)**. Save the database password.
2. **SQL Editor → New query**: paste and **Run** each file from the repo, in order:
   `supabase/migrations/0001_schema.sql`, then `0002_rls_and_storage.sql`, then `0003_recharges.sql`.
3. **Authentication → Sign In / Providers → Email**: keep Email enabled. Under **Authentication → Users → Add user → Create new user**
   add your email + a password (tick *Auto confirm*). Add colleagues the same way later.
   Turn **off** "Allow new users to sign up" (Authentication → Sign In / Providers) so only invited people can log in.
4. Note these values (Project Settings):
   - **Project URL** — `https://<ref>.supabase.co` (Settings → API / Data API)
   - **anon / publishable key** and **service_role / secret key** (Settings → API Keys)
   - **Connection string** — top bar **Connect → Session pooler** (port 5432). Replace `postgresql://` with
     `postgresql+psycopg://` and put your database password in it.

## 2. Render — backend API
1. render.com → sign in with GitHub → **New → Blueprint** → select the `analytics` repo and the branch
   `claude/purferme-analytics-app-mihn52` (or `main` after merging). Render reads `render.yaml`.
2. Fill in the variables it asks for:
   - `DATABASE_URL` = the session-pooler string from step 1.4
   - `SUPABASE_URL` = Project URL
   - `SUPABASE_SERVICE_ROLE_KEY` = service_role / secret key (**server only — never put it in Vercel**)
   - `ADMIN_EMAILS` = your email
   - `CORS_ORIGINS` = leave `https://example.com` for now; you'll update it after step 3
3. Deploy. When it is live, open `https://<your-service>.onrender.com/api/health` → you should see `"status":"ok"`.

## 3. Vercel — website
1. vercel.com → sign in with GitHub → **Add New → Project** → import `analytics`, branch as above.
2. **Root Directory**: `frontend`. Framework: Next.js (auto).
3. Environment variables:
   - `NEXT_PUBLIC_API_URL` = `https://<your-service>.onrender.com`
   - `NEXT_PUBLIC_SUPABASE_URL` = Project URL
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY` = anon / publishable key
4. Deploy. Copy the site URL (e.g. `https://purferme-analytics.vercel.app`).

## 4. Connect them
1. Render → your service → **Environment** → set `CORS_ORIGINS` to the Vercel URL → Save (it redeploys).
2. Supabase → **Authentication → URL Configuration** → Site URL = the Vercel URL.
3. Open the Vercel URL, sign in with the user from step 1.3. The email in `ADMIN_EMAILS` becomes Administrator;
   others start as read-only Management until you change their role in Settings → Users & roles.

## 5. Your data
The hosted app starts empty. Upload your reports again (Upload Reports → Import all ready reports) and re-enter
recharges. Original files are stored in Supabase Storage (bucket `raw-reports`, private).

## Notes
- **Free Render sleeps** after ~15 minutes idle; the first request then takes up to a minute. Paid "Starter" (~$7/month) keeps it awake.
- **Backups**: Supabase free tier keeps daily backups for a short period; use Project → Database → Backups, or upgrade for longer retention.
- **Updates**: every push to the deployed branch redeploys Render and Vercel automatically.
- **Never** put `SUPABASE_SERVICE_ROLE_KEY` or `DATABASE_URL` in Vercel or in the code.
