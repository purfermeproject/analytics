-- Built-in login (password hashes) and file storage inside PostgreSQL.
-- Needed for databases created before this version; idempotent on fresh installs.
BEGIN;
ALTER TABLE app_users ADD COLUMN IF NOT EXISTS password_hash VARCHAR(300);
CREATE TABLE IF NOT EXISTS stored_files (
	path VARCHAR(600) NOT NULL,
	data BYTEA NOT NULL,
	content_type VARCHAR(120) NOT NULL,
	size BIGINT NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (path)
);
-- No policies: only the database owner (the backend) can read or write files.
ALTER TABLE stored_files ENABLE ROW LEVEL SECURITY;
COMMIT;
