# Installation and deployment

## Local development

See the README quick start. The defaults are SQLite, `AUTH_MODE=dev` (no login, local admin) and local file storage. `docker compose up --build` runs the same stack on PostgreSQL, with the migrations applied automatically.

## Production on Supabase

### 1. Supabase project
1. Create a project (Mumbai `ap-south-1` region recommended).
2. **Database:** run `supabase/migrations/0001_schema.sql`, then `0002_rls_and_storage.sql`, either in the SQL editor or with `supabase db push`. Migration `0002` creates the private `raw-reports` storage bucket.
3. **Auth:** enable Email (password and/or magic link). Under URL configuration, add your frontend URL. Turn off open sign-ups if only invited staff should have access, and invite users from the Supabase dashboard.
4. Collect these values:
   - project URL
   - anon key (frontend)
   - service-role key (backend only)
   - database connection string (Session pooler or direct connection, `postgresql+psycopg://...`)
   - optionally, the legacy JWT secret. Without it, JWKS verification is used.

### 2. Backend (any container host: Render, Railway, Fly.io, Cloud Run, a VM)
Build `backend/Dockerfile` and set these environment variables (see `backend/.env.example`):

```
ENVIRONMENT=production
DATABASE_URL=postgresql+psycopg://postgres.<ref>:<password>@aws-0-ap-south-1.pooler.supabase.com:5432/postgres
AUTO_CREATE_TABLES=false
AUTH_MODE=supabase
SUPABASE_URL=https://<ref>.supabase.co
SUPABASE_SERVICE_ROLE_KEY=<service role key>
ADMIN_EMAILS=founder@purferme.in
STORAGE_BACKEND=supabase
CORS_ORIGINS=https://analytics.purferme.in
CUSTOMER_HASH_SALT=<long random string>
GOOGLE_SERVICE_ACCOUNT_JSON=<one-line JSON>   # optional
```

The app refuses to start with `AUTH_MODE=dev` when `ENVIRONMENT=production`. Run a single worker, or several behind a load balancer; the API is stateless.

### 3. Frontend (Vercel, or `frontend/Dockerfile`)
```
NEXT_PUBLIC_API_URL=https://api.analytics.purferme.in
NEXT_PUBLIC_SUPABASE_URL=https://<ref>.supabase.co
NEXT_PUBLIC_SUPABASE_ANON_KEY=<anon key>
```

### 4. First sign-in
Addresses listed in `ADMIN_EMAILS` become administrators when they first sign in. If `ADMIN_EMAILS` is empty, the very first user becomes the administrator. Everyone else starts as **management** (read-only) until an administrator assigns a role in Settings → Users.

## Security checklist
- [ ] Secrets are only in backend environment variables. The frontend gets only the anon key and the API URL.
- [ ] `AUTH_MODE=supabase` and `ENVIRONMENT=production`.
- [ ] RLS migration applied (every table has RLS on, and `anon`/`authenticated` cannot write).
- [ ] `raw-reports` bucket is private.
- [ ] CORS limited to the frontend origin.
- [ ] Upload limits reviewed (`MAX_UPLOAD_BYTES`, ZIP limits).
- [ ] `CUSTOMER_HASH_SALT` set to a unique secret value. Customer emails are never stored in plain text.
- [ ] HTTPS enforced by the host or proxy.

## Backups and retention
- **Database:** Supabase takes daily backups (retention depends on plan; point-in-time recovery is an add-on). For extra safety, schedule `pg_dump` to separate storage.
- **Original files:** kept in the `raw-reports` bucket. An administrator can purge files older than N days (minimum 30) in Settings → Data retention. Processed data and import history are kept.
- **Audit log:** purge entries older than N days (minimum 90) in Settings → Data retention.

## Upgrading the schema
1. Change `backend/app/models.py`.
2. Run `python backend/scripts/generate_schema_sql.py`. This regenerates `0001_schema.sql`, which is useful for fresh installs and review.
3. For an existing production database, add an incremental `000N_<change>.sql` migration (`ALTER TABLE ...`) and apply it before deploying the new backend.
