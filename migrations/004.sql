BEGIN IMMEDIATE;
INSERT INTO integration_settings(provider) VALUES('openai');
CREATE TABLE brief_runs(
 id TEXT PRIMARY KEY, digest TEXT NOT NULL, provider TEXT NOT NULL,
 model TEXT NOT NULL, started INTEGER NOT NULL, status TEXT NOT NULL,
 inputs INTEGER, cached INTEGER, outputs INTEGER, usd REAL, plan TEXT
);
CREATE UNIQUE INDEX brief_single ON brief_runs(digest,provider,model)
 WHERE status IN ('RUNNING','COMPLETED');
PRAGMA user_version=4;
COMMIT;
