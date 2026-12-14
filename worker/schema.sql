CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY, ip_hash TEXT NOT NULL, mode TEXT NOT NULL, source_url TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('queued','extracting','downloading','zipping','done','error')),
  total INTEGER NOT NULL DEFAULT 0, done INTEGER NOT NULL DEFAULT 0, zip_path TEXT,
  error TEXT, created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS jobs_ip_created ON jobs(ip_hash, created_at);
CREATE INDEX IF NOT EXISTS jobs_updated ON jobs(updated_at);
CREATE TABLE IF NOT EXISTS rate_limits (
  key TEXT NOT NULL, bucket INTEGER NOT NULL, count INTEGER NOT NULL,
  PRIMARY KEY(key,bucket)
);
