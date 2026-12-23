-- Durable per-call dialogue state. Purged at call end or by the retention job.
CREATE TABLE sessions (
  call_id TEXT PRIMARY KEY, body TEXT NOT NULL, updated_at REAL NOT NULL, closed INTEGER NOT NULL DEFAULT 0
);
-- Transaction ledger. One row per intended business effect.
CREATE TABLE actions (
  id TEXT PRIMARY KEY, tenant TEXT NOT NULL, kind TEXT NOT NULL, object_key TEXT NOT NULL, call_id TEXT NOT NULL,
  digest TEXT NOT NULL, payload TEXT NOT NULL, policy_version TEXT NOT NULL, consent TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('reserved','dispatched','confirmed','rejected','unknown','manual')),
  reference TEXT, result TEXT, reason TEXT, attempts INTEGER NOT NULL DEFAULT 0, owner TEXT,
  recovery_deadline REAL, created_at REAL NOT NULL, updated_at REAL NOT NULL
);
-- Two sessions contend on the business object, not on the session.
CREATE UNIQUE INDEX one_live_effect ON actions (tenant, kind, object_key)
  WHERE status IN ('reserved','dispatched','confirmed','unknown','manual');
CREATE INDEX actions_by_call ON actions (call_id);
CREATE TABLE webhook_events (event_key TEXT PRIMARY KEY, call_id TEXT NOT NULL, rank INTEGER NOT NULL, received_at REAL NOT NULL);
CREATE TABLE call_status (call_id TEXT PRIMARY KEY, status TEXT NOT NULL, rank INTEGER NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE contact_requests (subject TEXT PRIMARY KEY, call_id TEXT NOT NULL, status TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE audit (seq INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, call_ref TEXT NOT NULL, event TEXT NOT NULL, detail TEXT NOT NULL);
CREATE TABLE flags (name TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at REAL NOT NULL);
