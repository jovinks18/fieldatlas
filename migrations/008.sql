BEGIN IMMEDIATE;
-- One rep request to the practice agent. Picks are proposals until approved.
CREATE TABLE agent_runs(
 id TEXT PRIMARY KEY, snapshot TEXT NOT NULL, market TEXT NOT NULL, request TEXT NOT NULL,
 model TEXT NOT NULL, searches INTEGER NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('RUNNING','READY','APPROVED','FAILED','CANCELLED')),
 created TEXT NOT NULL, finished TEXT, error TEXT, result TEXT, list_id TEXT,
 calls INTEGER NOT NULL DEFAULT 0, inputs INTEGER NOT NULL DEFAULT 0, outputs INTEGER NOT NULL DEFAULT 0);
CREATE UNIQUE INDEX agent_single ON agent_runs(status) WHERE status='RUNNING';
CREATE INDEX agent_market ON agent_runs(market,created);
CREATE TABLE agent_steps(
 seq INTEGER PRIMARY KEY, run TEXT NOT NULL REFERENCES agent_runs(id),
 kind TEXT NOT NULL, text TEXT NOT NULL, created TEXT NOT NULL);
CREATE INDEX agent_step_run ON agent_steps(run);
-- Links each search credit to its run, so a run cannot pass its own limit.
CREATE TABLE agent_searches(
 usage_id TEXT PRIMARY KEY REFERENCES provider_usage(id), run TEXT NOT NULL REFERENCES agent_runs(id));
CREATE INDEX agent_search_run ON agent_searches(run);
PRAGMA user_version=8;
COMMIT;
