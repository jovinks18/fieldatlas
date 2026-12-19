BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS research_jobs(
 id TEXT PRIMARY KEY, snapshot TEXT NOT NULL, site TEXT NOT NULL, specialty TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('QUEUED','RUNNING','COMPLETED','PARTIAL','FAILED','CANCELLED')),
 options TEXT NOT NULL, created TEXT NOT NULL, started TEXT, finished TEXT, elapsed REAL,
 total INTEGER DEFAULT 0, done INTEGER DEFAULT 0, requests INTEGER DEFAULT 0, failed INTEGER DEFAULT 0,
 tokens INTEGER DEFAULT 0, cost REAL DEFAULT 0, error TEXT, batch TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS active_site ON research_jobs(site) WHERE status IN ('QUEUED','RUNNING');
CREATE TABLE IF NOT EXISTS research_cache(url TEXT PRIMARY KEY, expires REAL, payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS research_sources(
 id TEXT PRIMARY KEY, job TEXT REFERENCES research_jobs(id), url TEXT NOT NULL, category TEXT,
 metadata TEXT, match_info TEXT, error TEXT, cached INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS proposals(
 id TEXT PRIMARY KEY, source TEXT REFERENCES research_sources(id), field TEXT, value TEXT,
 excerpt TEXT, method TEXT, signal TEXT, conflict TEXT, check_type TEXT, verdict TEXT
);
CREATE INDEX IF NOT EXISTS proposal_source ON proposals(source);
CREATE TABLE IF NOT EXISTS research_reviews(
 seq INTEGER PRIMARY KEY, proposal TEXT REFERENCES proposals(id), decision TEXT, correction TEXT,
 notes TEXT, reviewed TEXT, impact TEXT, revision INTEGER
);
CREATE TRIGGER IF NOT EXISTS review_static BEFORE UPDATE ON research_reviews BEGIN SELECT RAISE(ABORT,'Immutable'); END;
CREATE TRIGGER IF NOT EXISTS review_keep BEFORE DELETE ON research_reviews BEGIN SELECT RAISE(ABORT,'Immutable'); END;
CREATE TRIGGER IF NOT EXISTS fact_static BEFORE UPDATE ON proposals BEGIN SELECT RAISE(ABORT,'Immutable'); END;
CREATE TRIGGER IF NOT EXISTS fact_keep BEFORE DELETE ON proposals BEGIN SELECT RAISE(ABORT,'Immutable'); END;
CREATE TRIGGER IF NOT EXISTS source_static BEFORE UPDATE ON research_sources BEGIN SELECT RAISE(ABORT,'Immutable'); END;
CREATE TRIGGER IF NOT EXISTS source_keep BEFORE DELETE ON research_sources BEGIN SELECT RAISE(ABORT,'Immutable'); END;
PRAGMA user_version=2;
COMMIT;
