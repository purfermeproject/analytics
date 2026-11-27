-- supabase-only (skipped automatically on plain PostgreSQL; RLS protects the Supabase Data API)
-- Upgrade for databases created before the recharges table existed.
-- (Fresh installs already get the table from 0001 and RLS from 0002; every statement here is idempotent.)
BEGIN;
CREATE TABLE IF NOT EXISTS recharges (
	id BIGSERIAL NOT NULL,
	recharge_date DATE NOT NULL,
	ad_platform VARCHAR(40) NOT NULL,
	amount NUMERIC(18, 4) NOT NULL,
	payment_mode VARCHAR(40),
	reference VARCHAR(200),
	notes TEXT,
	created_by VARCHAR(320),
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id)
);
CREATE INDEX IF NOT EXISTS ix_recharges_recharge_date ON recharges (recharge_date);
CREATE INDEX IF NOT EXISTS ix_recharges_ad_platform ON recharges (ad_platform);
ALTER TABLE recharges ENABLE ROW LEVEL SECURITY;
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON recharges FROM anon, authenticated;
DROP POLICY IF EXISTS read_recharges ON recharges;
CREATE POLICY read_recharges ON recharges FOR SELECT TO authenticated
  USING (app_role() IN ('admin','marketing','management'));
COMMIT;
