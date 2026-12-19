PRAGMA journal_mode=WAL;
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS observations (
 seq INTEGER PRIMARY KEY, snapshot TEXT NOT NULL, site_id TEXT NOT NULL, payload TEXT NOT NULL,
 created_at TEXT NOT NULL, previous_scores TEXT NOT NULL, new_scores TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS obs_site ON observations(snapshot,site_id);
CREATE TABLE IF NOT EXISTS lists (id TEXT PRIMARY KEY, name TEXT UNIQUE COLLATE NOCASE, created_at TEXT);
CREATE TABLE IF NOT EXISTS members (
 list_id TEXT REFERENCES lists(id) ON DELETE CASCADE, site_id TEXT, PRIMARY KEY(list_id,site_id)
);
CREATE TABLE IF NOT EXISTS audit (seq INTEGER PRIMARY KEY, created_at TEXT, action TEXT, entity TEXT, payload TEXT);
CREATE TABLE IF NOT EXISTS preferences (name TEXT PRIMARY KEY, value TEXT);
CREATE TRIGGER IF NOT EXISTS preserve_obs BEFORE UPDATE ON observations BEGIN SELECT RAISE(ABORT,'Immutable'); END;
CREATE TRIGGER IF NOT EXISTS keep_obs BEFORE DELETE ON observations BEGIN SELECT RAISE(ABORT,'Immutable'); END;
CREATE TRIGGER IF NOT EXISTS preserve_log BEFORE UPDATE ON audit BEGIN SELECT RAISE(ABORT,'Immutable'); END;
CREATE TRIGGER IF NOT EXISTS keep_log BEFORE DELETE ON audit BEGIN SELECT RAISE(ABORT,'Immutable'); END;
-- Replaceable local query projection. Only the source DuckDB stores authoritative analyses.
CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(id UNINDEXED, contents);
CREATE TABLE IF NOT EXISTS projection (
 id TEXT, specialty TEXT, org TEXT, name TEXT, address TEXT, phone TEXT, observed INTEGER,
 target_count INTEGER, concentration REAL, branches INTEGER, fit REAL, confidence REAL, coverage REAL,
 readiness TEXT, action TEXT, eligible INTEGER, status TEXT, lat REAL, lon REAL, baseline INTEGER,
 focused REAL, expansion REAL, PRIMARY KEY(id,specialty)
);
CREATE INDEX IF NOT EXISTS by_specialty ON projection(specialty,eligible,fit);
CREATE INDEX IF NOT EXISTS by_group ON projection(org);
PRAGMA user_version=1;
COMMIT;
