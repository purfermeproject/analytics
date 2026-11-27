-- supabase-only (skipped automatically on plain PostgreSQL; RLS protects the Supabase Data API)
-- Pur' Ferme Analytics — row-level security, helper functions and storage bucket.
--
-- The FastAPI backend connects with the database owner role and enforces
-- role-based access itself. RLS is defence in depth: if any table is reached
-- through the Supabase Data API with a user's JWT (anon/authenticated roles),
-- users can only READ what their application role allows, and can never write.

BEGIN;

-- Plain PostgreSQL (local Docker) has no Supabase auth schema: provide a stub so
-- the same policies work everywhere. On Supabase the real auth.uid() is used.
CREATE SCHEMA IF NOT EXISTS auth;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
                 WHERE n.nspname = 'auth' AND p.proname = 'uid') THEN
    EXECUTE $f$CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS
      $b$ SELECT nullif(current_setting('request.jwt.claim.sub', true), '')::uuid $b$ $f$;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
    CREATE ROLE authenticated NOLOGIN;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
    CREATE ROLE anon NOLOGIN;
  END IF;
END $$;

-- Application role of the signed-in user (NULL when unknown or disabled)
CREATE OR REPLACE FUNCTION app_role() RETURNS text
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT role FROM app_users WHERE id = auth.uid() AND is_active
$$;

-- Enable RLS everywhere (no policy = no access for anon/authenticated)
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY[
    'app_settings','app_users','audit_logs','platform_accounts','campaign_channel_rules','performance_targets',
    'products','product_identifiers','bundle_components','report_templates','upload_batches','imports','import_errors',
    'record_changes','ad_performance','sales_performance','inventory_snapshots','financial_transactions','sheet_sync_runs',
    'recharges','stored_files']
  LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON %I FROM anon, authenticated', t);
  END LOOP;
END $$;

-- Read policies mirror backend/app/auth.py PERMISSIONS
DROP POLICY IF EXISTS read_ads ON ad_performance;
CREATE POLICY read_ads ON ad_performance FOR SELECT TO authenticated
  USING (app_role() IN ('admin','marketing','management'));

DROP POLICY IF EXISTS read_sales ON sales_performance;
CREATE POLICY read_sales ON sales_performance FOR SELECT TO authenticated
  USING (app_role() IN ('admin','operations','management'));

DROP POLICY IF EXISTS read_inventory ON inventory_snapshots;
CREATE POLICY read_inventory ON inventory_snapshots FOR SELECT TO authenticated
  USING (app_role() IN ('admin','operations','management'));

DROP POLICY IF EXISTS read_recharges ON recharges;
CREATE POLICY read_recharges ON recharges FOR SELECT TO authenticated
  USING (app_role() IN ('admin','marketing','management'));

DROP POLICY IF EXISTS read_financial ON financial_transactions;
CREATE POLICY read_financial ON financial_transactions FOR SELECT TO authenticated
  USING (app_role() IN ('admin','management'));

DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['products','product_identifiers','bundle_components','app_settings','campaign_channel_rules',
                           'performance_targets','platform_accounts','sheet_sync_runs']
  LOOP
    EXECUTE format('DROP POLICY IF EXISTS read_all_roles ON %I', t);
    EXECUTE format('CREATE POLICY read_all_roles ON %I FOR SELECT TO authenticated USING (app_role() IS NOT NULL)', t);
  END LOOP;
  FOREACH t IN ARRAY ARRAY['report_templates','upload_batches','imports','import_errors']
  LOOP
    EXECUTE format('DROP POLICY IF EXISTS read_importers ON %I', t);
    EXECUTE format('CREATE POLICY read_importers ON %I FOR SELECT TO authenticated USING (app_role() IN (''admin'',''marketing'',''operations''))', t);
  END LOOP;
END $$;

DROP POLICY IF EXISTS read_self_or_admin ON app_users;
CREATE POLICY read_self_or_admin ON app_users FOR SELECT TO authenticated
  USING (id = auth.uid() OR app_role() = 'admin');

DROP POLICY IF EXISTS read_admin ON audit_logs;
CREATE POLICY read_admin ON audit_logs FOR SELECT TO authenticated USING (app_role() = 'admin');

DROP POLICY IF EXISTS read_admin ON record_changes;
CREATE POLICY read_admin ON record_changes FOR SELECT TO authenticated USING (app_role() = 'admin');

-- Private bucket for original uploaded reports (Supabase only). Accessed with the
-- service-role key from the backend; no public or user-level access.
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'storage' AND table_name = 'buckets') THEN
    INSERT INTO storage.buckets (id, name, public) VALUES ('raw-reports', 'raw-reports', false) ON CONFLICT (id) DO NOTHING;
  END IF;
END $$;

COMMIT;
