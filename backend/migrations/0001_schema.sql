-- Pur' Ferme Analytics — core schema (PostgreSQL / Supabase)
-- GENERATED from backend/app/models.py by backend/scripts/generate_schema_sql.py. Do not edit by hand.

BEGIN;

CREATE TABLE IF NOT EXISTS app_settings (
	key VARCHAR(100) NOT NULL,
	value JSONB,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	updated_by VARCHAR(320),
	PRIMARY KEY (key)
);

CREATE TABLE IF NOT EXISTS app_users (
	id UUID NOT NULL,
	email VARCHAR(320) NOT NULL,
	full_name VARCHAR(200),
	role VARCHAR(20) NOT NULL,
	is_active BOOLEAN NOT NULL,
	password_hash VARCHAR(300),
	last_seen_at TIMESTAMP WITH TIME ZONE,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (email)
);

CREATE TABLE IF NOT EXISTS audit_logs (
	id BIGSERIAL NOT NULL,
	user_id UUID,
	user_email VARCHAR(320),
	action VARCHAR(80) NOT NULL,
	entity VARCHAR(80),
	entity_id VARCHAR(80),
	details JSONB,
	ip_address VARCHAR(64),
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id)
);

CREATE INDEX IF NOT EXISTS ix_audit_logs_created_at ON audit_logs (created_at);

CREATE INDEX IF NOT EXISTS ix_audit_logs_user_id ON audit_logs (user_id);

CREATE TABLE IF NOT EXISTS campaign_channel_rules (
	id BIGSERIAL NOT NULL,
	ad_platform VARCHAR(40) NOT NULL,
	match_type VARCHAR(20) NOT NULL,
	pattern VARCHAR(300) NOT NULL,
	sales_channel VARCHAR(40) NOT NULL,
	priority INTEGER NOT NULL,
	is_active BOOLEAN NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS events (
	id BIGSERIAL NOT NULL,
	name VARCHAR(200) NOT NULL,
	start_date DATE NOT NULL,
	end_date DATE,
	city VARCHAR(120),
	venue VARCHAR(200),
	event_type VARCHAR(60),
	status VARCHAR(20) NOT NULL,
	sales_amount NUMERIC(18, 4),
	orders NUMERIC(18, 4),
	notes TEXT,
	created_by VARCHAR(320),
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id)
);

CREATE INDEX IF NOT EXISTS ix_events_start_date ON events (start_date);

CREATE TABLE IF NOT EXISTS performance_targets (
	id BIGSERIAL NOT NULL,
	ad_platform VARCHAR(40) NOT NULL,
	target_roas NUMERIC(18, 4),
	max_acos NUMERIC(18, 4),
	min_ctr NUMERIC(18, 4),
	min_cvr NUMERIC(18, 4),
	max_cpc NUMERIC(18, 4),
	min_spend_for_evaluation NUMERIC(18, 4),
	roas_decline_pct NUMERIC(18, 4),
	cpc_increase_pct NUMERIC(18, 4),
	scale_roas_multiplier NUMERIC(18, 4),
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (ad_platform)
);

CREATE TABLE IF NOT EXISTS platform_accounts (
	id BIGSERIAL NOT NULL,
	platform VARCHAR(40) NOT NULL,
	account_id VARCHAR(120) NOT NULL,
	account_name VARCHAR(200),
	currency VARCHAR(3) NOT NULL,
	is_active BOOLEAN NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_platform_account UNIQUE (platform, account_id)
);

CREATE TABLE IF NOT EXISTS products (
	id BIGSERIAL NOT NULL,
	internal_sku VARCHAR(80) NOT NULL,
	name VARCHAR(300) NOT NULL,
	category VARCHAR(80),
	weight_grams NUMERIC(18, 4),
	pack_size INTEGER,
	mrp NUMERIC(18, 4),
	cogs NUMERIC(18, 4),
	gst_rate NUMERIC(18, 4),
	is_bundle BOOLEAN NOT NULL,
	status VARCHAR(20) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (internal_sku)
);

CREATE INDEX IF NOT EXISTS ix_products_category ON products (category);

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

CREATE INDEX IF NOT EXISTS ix_recharges_ad_platform ON recharges (ad_platform);

CREATE INDEX IF NOT EXISTS ix_recharges_recharge_date ON recharges (recharge_date);

CREATE TABLE IF NOT EXISTS report_templates (
	id BIGSERIAL NOT NULL,
	key VARCHAR(120) NOT NULL,
	name VARCHAR(200) NOT NULL,
	source_platform VARCHAR(40) NOT NULL,
	dataset VARCHAR(40) NOT NULL,
	granularity VARCHAR(40) NOT NULL,
	verification VARCHAR(20) NOT NULL,
	is_builtin BOOLEAN NOT NULL,
	is_active BOOLEAN NOT NULL,
	version INTEGER NOT NULL,
	definition JSONB NOT NULL,
	created_by VARCHAR(320),
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (key)
);

CREATE INDEX IF NOT EXISTS ix_report_templates_source_platform ON report_templates (source_platform);

CREATE TABLE IF NOT EXISTS sheet_sync_runs (
	id BIGSERIAL NOT NULL,
	spreadsheet_id VARCHAR(200),
	trigger VARCHAR(20) NOT NULL,
	status VARCHAR(20) NOT NULL,
	attempts INTEGER NOT NULL,
	tabs JSONB,
	error TEXT,
	started_at TIMESTAMP WITH TIME ZONE NOT NULL,
	finished_at TIMESTAMP WITH TIME ZONE,
	PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS stored_files (
	path VARCHAR(600) NOT NULL,
	data BYTEA NOT NULL,
	content_type VARCHAR(120) NOT NULL,
	size BIGINT NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (path)
);

CREATE TABLE IF NOT EXISTS upload_batches (
	id UUID NOT NULL,
	original_filename VARCHAR(400) NOT NULL,
	file_size BIGINT NOT NULL,
	checksum VARCHAR(64) NOT NULL,
	storage_path VARCHAR(600),
	uploaded_by VARCHAR(320),
	status VARCHAR(30) NOT NULL,
	error TEXT,
	details JSONB,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id)
);

CREATE INDEX IF NOT EXISTS ix_upload_batches_checksum ON upload_batches (checksum);

CREATE TABLE IF NOT EXISTS ad_performance (
	date DATE NOT NULL,
	ad_platform VARCHAR(40) NOT NULL,
	sales_channel VARCHAR(40),
	account_id VARCHAR(120),
	account_name VARCHAR(200),
	campaign_id VARCHAR(120),
	campaign_name VARCHAR(400),
	campaign_status VARCHAR(40),
	campaign_type VARCHAR(80),
	ad_group_id VARCHAR(120),
	ad_group_name VARCHAR(400),
	ad_id VARCHAR(120),
	ad_name VARCHAR(400),
	keyword VARCHAR(400),
	match_type VARCHAR(40),
	search_term VARCHAR(400),
	targeting_type VARCHAR(80),
	impressions NUMERIC(18, 4),
	clicks NUMERIC(18, 4),
	spend NUMERIC(18, 4),
	attributed_orders NUMERIC(18, 4),
	attributed_units NUMERIC(18, 4),
	attributed_revenue NUMERIC(18, 4),
	new_to_brand_orders NUMERIC(18, 4),
	attribution_window VARCHAR(200),
	id BIGSERIAL NOT NULL,
	record_key VARCHAR(64) NOT NULL,
	source_platform VARCHAR(40) NOT NULL,
	granularity VARCHAR(40) NOT NULL,
	period_start DATE NOT NULL,
	period_end DATE NOT NULL,
	is_daily BOOLEAN NOT NULL,
	currency VARCHAR(3) NOT NULL,
	product_id BIGINT,
	product_ref VARCHAR(200),
	product_ref_type VARCHAR(40),
	product_name_raw VARCHAR(400),
	source_report VARCHAR(400),
	import_id UUID,
	last_import_id UUID,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (record_key),
	FOREIGN KEY(product_id) REFERENCES products (id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS ix_ad_perf_campaign ON ad_performance (ad_platform, campaign_id);

CREATE INDEX IF NOT EXISTS ix_ad_perf_period ON ad_performance (period_start, ad_platform);

CREATE INDEX IF NOT EXISTS ix_ad_performance_last_import_id ON ad_performance (last_import_id);

CREATE TABLE IF NOT EXISTS bundle_components (
	id BIGSERIAL NOT NULL,
	bundle_id BIGINT NOT NULL,
	component_id BIGINT NOT NULL,
	quantity NUMERIC(18, 4) NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_bundle_component UNIQUE (bundle_id, component_id),
	FOREIGN KEY(bundle_id) REFERENCES products (id) ON DELETE CASCADE,
	FOREIGN KEY(component_id) REFERENCES products (id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS ix_bundle_components_bundle_id ON bundle_components (bundle_id);

CREATE TABLE IF NOT EXISTS event_expenses (
	id BIGSERIAL NOT NULL,
	event_id BIGINT NOT NULL,
	expense_date DATE,
	category VARCHAR(60) NOT NULL,
	description VARCHAR(300),
	amount NUMERIC(18, 4) NOT NULL,
	gst_amount NUMERIC(18, 4),
	payment_mode VARCHAR(40),
	paid_by VARCHAR(120) NOT NULL,
	reference VARCHAR(200),
	notes TEXT,
	created_by VARCHAR(320),
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(event_id) REFERENCES events (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_event_expenses_event_id ON event_expenses (event_id);

CREATE TABLE IF NOT EXISTS financial_transactions (
	transaction_date DATE NOT NULL,
	settlement_date DATE,
	platform VARCHAR(40) NOT NULL,
	transaction_id VARCHAR(160),
	transaction_type VARCHAR(120),
	order_id VARCHAR(120),
	sku VARCHAR(200),
	revenue NUMERIC(18, 4),
	product_cost NUMERIC(18, 4),
	marketplace_commission NUMERIC(18, 4),
	shipping_charges NUMERIC(18, 4),
	fulfilment_charges NUMERIC(18, 4),
	packaging_cost NUMERIC(18, 4),
	advertising_cost NUMERIC(18, 4),
	other_deductions NUMERIC(18, 4),
	refunds NUMERIC(18, 4),
	taxes NUMERIC(18, 4),
	settlement_amount NUMERIC(18, 4),
	id BIGSERIAL NOT NULL,
	record_key VARCHAR(64) NOT NULL,
	source_platform VARCHAR(40) NOT NULL,
	granularity VARCHAR(40) NOT NULL,
	period_start DATE NOT NULL,
	period_end DATE NOT NULL,
	is_daily BOOLEAN NOT NULL,
	currency VARCHAR(3) NOT NULL,
	product_id BIGINT,
	product_ref VARCHAR(200),
	product_ref_type VARCHAR(40),
	product_name_raw VARCHAR(400),
	source_report VARCHAR(400),
	import_id UUID,
	last_import_id UUID,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (record_key),
	FOREIGN KEY(product_id) REFERENCES products (id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS ix_fin_period ON financial_transactions (period_start, platform);

CREATE INDEX IF NOT EXISTS ix_financial_transactions_last_import_id ON financial_transactions (last_import_id);

CREATE TABLE IF NOT EXISTS imports (
	id UUID NOT NULL,
	batch_id UUID NOT NULL,
	file_name VARCHAR(400) NOT NULL,
	archive_path VARCHAR(600) NOT NULL,
	sheet_name VARCHAR(200),
	checksum VARCHAR(64) NOT NULL,
	file_size BIGINT NOT NULL,
	storage_path VARCHAR(600),
	source_platform VARCHAR(40),
	report_type VARCHAR(120),
	template_id BIGINT,
	dataset VARCHAR(40),
	granularity VARCHAR(40),
	uploaded_by VARCHAR(320),
	uploaded_at TIMESTAMP WITH TIME ZONE NOT NULL,
	report_start DATE,
	report_end DATE,
	period_override_start DATE,
	period_override_end DATE,
	header_row INTEGER,
	column_overrides JSONB,
	total_records INTEGER NOT NULL,
	inserted_records INTEGER NOT NULL,
	updated_records INTEGER NOT NULL,
	unchanged_records INTEGER NOT NULL,
	skipped_records INTEGER NOT NULL,
	failed_records INTEGER NOT NULL,
	status VARCHAR(30) NOT NULL,
	confidence NUMERIC(18, 4),
	preview JSONB,
	error_details TEXT,
	committed_at TIMESTAMP WITH TIME ZONE,
	rolled_back_at TIMESTAMP WITH TIME ZONE,
	PRIMARY KEY (id),
	FOREIGN KEY(batch_id) REFERENCES upload_batches (id) ON DELETE CASCADE,
	FOREIGN KEY(template_id) REFERENCES report_templates (id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS ix_imports_batch_id ON imports (batch_id);

CREATE INDEX IF NOT EXISTS ix_imports_checksum ON imports (checksum);

CREATE INDEX IF NOT EXISTS ix_imports_source_platform ON imports (source_platform);

CREATE INDEX IF NOT EXISTS ix_imports_status ON imports (status);

CREATE INDEX IF NOT EXISTS ix_imports_uploaded_at ON imports (uploaded_at);

CREATE TABLE IF NOT EXISTS inventory_snapshots (
	snapshot_date DATE NOT NULL,
	platform VARCHAR(40) NOT NULL,
	sku VARCHAR(200),
	warehouse VARCHAR(200),
	city VARCHAR(120),
	available_qty NUMERIC(18, 4),
	reserved_qty NUMERIC(18, 4),
	in_transit_qty NUMERIC(18, 4),
	damaged_qty NUMERIC(18, 4),
	out_of_stock BOOLEAN,
	id BIGSERIAL NOT NULL,
	record_key VARCHAR(64) NOT NULL,
	source_platform VARCHAR(40) NOT NULL,
	granularity VARCHAR(40) NOT NULL,
	period_start DATE NOT NULL,
	period_end DATE NOT NULL,
	is_daily BOOLEAN NOT NULL,
	currency VARCHAR(3) NOT NULL,
	product_id BIGINT,
	product_ref VARCHAR(200),
	product_ref_type VARCHAR(40),
	product_name_raw VARCHAR(400),
	source_report VARCHAR(400),
	import_id UUID,
	last_import_id UUID,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (record_key),
	FOREIGN KEY(product_id) REFERENCES products (id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS ix_inventory_snapshot ON inventory_snapshots (snapshot_date, platform);

CREATE INDEX IF NOT EXISTS ix_inventory_snapshots_last_import_id ON inventory_snapshots (last_import_id);

CREATE TABLE IF NOT EXISTS product_identifiers (
	id BIGSERIAL NOT NULL,
	product_id BIGINT NOT NULL,
	id_type VARCHAR(40) NOT NULL,
	value VARCHAR(200) NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_identifier_type_value UNIQUE (id_type, value),
	FOREIGN KEY(product_id) REFERENCES products (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_product_identifiers_product_id ON product_identifiers (product_id);

CREATE TABLE IF NOT EXISTS sales_performance (
	date DATE NOT NULL,
	platform VARCHAR(40) NOT NULL,
	order_id VARCHAR(120),
	order_line_id VARCHAR(120),
	sku VARCHAR(200),
	order_status VARCHAR(60),
	gross_sales NUMERIC(18, 4),
	discounts NUMERIC(18, 4),
	refunds NUMERIC(18, 4),
	net_sales NUMERIC(18, 4),
	taxes NUMERIC(18, 4),
	shipping_charged NUMERIC(18, 4),
	orders NUMERIC(18, 4),
	units_sold NUMERIC(18, 4),
	returned_units NUMERIC(18, 4),
	cancelled_units NUMERIC(18, 4),
	sessions NUMERIC(18, 4),
	city VARCHAR(120),
	state VARCHAR(120),
	country VARCHAR(80),
	customer_hash VARCHAR(64),
	id BIGSERIAL NOT NULL,
	record_key VARCHAR(64) NOT NULL,
	source_platform VARCHAR(40) NOT NULL,
	granularity VARCHAR(40) NOT NULL,
	period_start DATE NOT NULL,
	period_end DATE NOT NULL,
	is_daily BOOLEAN NOT NULL,
	currency VARCHAR(3) NOT NULL,
	product_id BIGINT,
	product_ref VARCHAR(200),
	product_ref_type VARCHAR(40),
	product_name_raw VARCHAR(400),
	source_report VARCHAR(400),
	import_id UUID,
	last_import_id UUID,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (record_key),
	FOREIGN KEY(product_id) REFERENCES products (id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS ix_sales_performance_last_import_id ON sales_performance (last_import_id);

CREATE INDEX IF NOT EXISTS ix_sales_period ON sales_performance (period_start, platform);

CREATE TABLE IF NOT EXISTS import_errors (
	id BIGSERIAL NOT NULL,
	import_id UUID NOT NULL,
	file_name VARCHAR(400) NOT NULL,
	sheet_name VARCHAR(200),
	row_number INTEGER,
	column_name VARCHAR(200),
	severity VARCHAR(10) NOT NULL,
	reason TEXT NOT NULL,
	raw_value TEXT,
	PRIMARY KEY (id),
	FOREIGN KEY(import_id) REFERENCES imports (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_import_errors_import_id ON import_errors (import_id);

CREATE TABLE IF NOT EXISTS record_changes (
	id BIGSERIAL NOT NULL,
	import_id UUID NOT NULL,
	table_name VARCHAR(60) NOT NULL,
	record_key VARCHAR(64) NOT NULL,
	action VARCHAR(12) NOT NULL,
	previous JSONB,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(import_id) REFERENCES imports (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_record_changes_import_id ON record_changes (import_id);

CREATE INDEX IF NOT EXISTS ix_record_changes_record_key ON record_changes (record_key);

COMMIT;
