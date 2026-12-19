BEGIN IMMEDIATE;
CREATE TABLE integration_settings(
 provider TEXT PRIMARY KEY, config TEXT NOT NULL DEFAULT '{}', credential_id TEXT,
 status TEXT, validated TEXT, last_search TEXT, balance INTEGER, balance_time REAL,
 retry_after REAL, error TEXT);
INSERT INTO integration_settings(provider) VALUES('tavily');
CREATE TABLE discovery_batches(
 id TEXT PRIMARY KEY, snapshot TEXT NOT NULL, created TEXT NOT NULL, ceiling INTEGER NOT NULL,
 blind INTEGER NOT NULL, fingerprint TEXT NOT NULL);
CREATE TABLE discovery_runs(
 job TEXT PRIMARY KEY REFERENCES research_jobs(id), batch TEXT NOT NULL REFERENCES discovery_batches(id),
 stage TEXT NOT NULL, remaining TEXT, domain TEXT, updated TEXT NOT NULL);
CREATE TABLE provider_usage(
 id TEXT PRIMARY KEY, provider TEXT NOT NULL, operation TEXT NOT NULL,
 job TEXT REFERENCES research_jobs(id), org TEXT, site TEXT, requested TEXT NOT NULL,
 epoch REAL NOT NULL, status TEXT NOT NULL, latency_ms INTEGER,
 estimated INTEGER NOT NULL, actual INTEGER, usd REAL NOT NULL, pricing TEXT NOT NULL,
 cached INTEGER NOT NULL, retry INTEGER NOT NULL, external_id TEXT, http_code INTEGER);
CREATE INDEX usage_clock ON provider_usage(provider,epoch);
CREATE INDEX usage_job ON provider_usage(job);
CREATE TABLE discovery_queries(
 id TEXT PRIMARY KEY, job TEXT NOT NULL REFERENCES discovery_runs(job), intent TEXT NOT NULL,
 query TEXT NOT NULL, domain TEXT, created TEXT NOT NULL, status TEXT NOT NULL,
 UNIQUE(job,query,domain));
CREATE TABLE discovery_attempts(usage_id TEXT PRIMARY KEY REFERENCES provider_usage(id), query_id TEXT REFERENCES discovery_queries(id));
CREATE TABLE discovery_results(
 id TEXT PRIMARY KEY, query_id TEXT NOT NULL REFERENCES discovery_queries(id), url TEXT NOT NULL,
 canonical TEXT NOT NULL, title TEXT, domain TEXT, provider_rank INTEGER, provider_score REAL,
 classification TEXT NOT NULL, assessment TEXT NOT NULL, disposition TEXT NOT NULL,
 source TEXT REFERENCES research_sources(id));
CREATE INDEX discovery_domain ON discovery_results(domain);
CREATE TABLE discovery_cache(k TEXT PRIMARY KEY, expires REAL NOT NULL, payload TEXT NOT NULL);
CREATE TABLE discovery_reviews(
 seq INTEGER PRIMARY KEY, result TEXT NOT NULL REFERENCES discovery_results(id),
 decision TEXT NOT NULL CHECK(decision IN ('REJECT','FLAG')), created TEXT NOT NULL);
CREATE TRIGGER protect_discovery_update BEFORE UPDATE ON discovery_reviews BEGIN SELECT RAISE(ABORT,'Immutable'); END;
CREATE TRIGGER protect_discovery_delete BEFORE DELETE ON discovery_reviews BEGIN SELECT RAISE(ABORT,'Immutable'); END;
PRAGMA user_version=3;
COMMIT;
