-- All intelligence data is historical and independent of replaceable M1 tables.
CREATE TABLE IF NOT EXISTS verification_evidence (
 evidence_id VARCHAR PRIMARY KEY, organization_id VARCHAR, address_id VARCHAR,
 evidence_type VARCHAR, source_url VARCHAR, source_name VARCHAR, observed_value VARCHAR,
 verification_status VARCHAR, checked_at VARCHAR, reviewer VARCHAR, notes VARCHAR,
 source_sha256 VARCHAR, supersedes VARCHAR
);
CREATE TABLE IF NOT EXISTS scoring_runs (
 run_id VARCHAR PRIMARY KEY, created_utc VARCHAR, target VARCHAR, model_version VARCHAR,
 engine_hash VARCHAR, source_sha256 VARCHAR, config_hash VARCHAR, config_json JSON,
 evidence_json JSON, facts_hash VARCHAR, source_json JSON
);
CREATE TABLE IF NOT EXISTS account_scores (
 run_id VARCHAR, org_pac_id VARCHAR, adrs_id VARCHAR, eligible BOOLEAN,
 commercial_fit DOUBLE, concentration_fit DOUBLE, expansion_fit DOUBLE,
 confidence DOUBLE, coverage DOUBLE, observed_quality DOUBLE, facts JSON,
 PRIMARY KEY (run_id,org_pac_id,adrs_id)
);
CREATE TABLE IF NOT EXISTS score_components (
 run_id VARCHAR, org_pac_id VARCHAR, adrs_id VARCHAR, dimension VARCHAR, component VARCHAR,
 status VARCHAR, factor DOUBLE, weight DOUBLE, points DOUBLE, explanation VARCHAR,
 PRIMARY KEY (run_id,org_pac_id,adrs_id,dimension,component)
);
CREATE TABLE IF NOT EXISTS readiness_decisions (
 run_id VARCHAR, org_pac_id VARCHAR, adrs_id VARCHAR, readiness VARCHAR, reason VARCHAR,
 checks JSON, risks JSON, PRIMARY KEY (run_id,org_pac_id,adrs_id)
);
CREATE TABLE IF NOT EXISTS account_briefs (
 run_id VARCHAR, org_pac_id VARCHAR, adrs_id VARCHAR, brief JSON,
 PRIMARY KEY (run_id,org_pac_id,adrs_id)
);
