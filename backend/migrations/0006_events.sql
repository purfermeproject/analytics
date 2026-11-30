-- Physical events and their charges (entered manually). Idempotent on fresh installs.
BEGIN;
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

CREATE INDEX IF NOT EXISTS ix_events_start_date ON events (start_date);
CREATE INDEX IF NOT EXISTS ix_event_expenses_event_id ON event_expenses (event_id);

-- No policies: only the database owner (the backend) can read or write.
ALTER TABLE events ENABLE ROW LEVEL SECURITY;
ALTER TABLE event_expenses ENABLE ROW LEVEL SECURITY;
COMMIT;
