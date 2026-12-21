BEGIN IMMEDIATE;
INSERT INTO integration_settings(provider) VALUES ('crm');

CREATE TABLE crm_runs(
 id INTEGER PRIMARY KEY, source TEXT NOT NULL, started TEXT NOT NULL,
 finished TEXT, status TEXT NOT NULL, requests INTEGER DEFAULT 0,
 imported INTEGER DEFAULT 0, unchanged INTEGER DEFAULT 0, archived INTEGER DEFAULT 0,
 error TEXT);
CREATE TABLE crm_watermarks(
 source TEXT NOT NULL, resource TEXT NOT NULL, updated_at TEXT NOT NULL,
 PRIMARY KEY(source,resource)) WITHOUT ROWID;
CREATE TABLE crm_matches(
 source TEXT NOT NULL, resource TEXT NOT NULL, external_id TEXT NOT NULL,
 snapshot TEXT NOT NULL, status TEXT NOT NULL, target TEXT,
 reason TEXT NOT NULL, candidates TEXT NOT NULL,
 PRIMARY KEY(source,resource,external_id)) WITHOUT ROWID;

CREATE TABLE crm_representatives(
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    name TEXT,
    start_date TEXT,
    updated_at TEXT,
    archived INTEGER NOT NULL DEFAULT 0,
    run_id INTEGER NOT NULL REFERENCES crm_runs(id),
    PRIMARY KEY(source,external_id)) WITHOUT ROWID;

CREATE TABLE crm_organizations(
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    name TEXT,
    cms_org_id TEXT,
    phone TEXT,
    owner_id TEXT,
    acquisition_source TEXT,
    updated_at TEXT,
    archived INTEGER NOT NULL DEFAULT 0,
    run_id INTEGER NOT NULL REFERENCES crm_runs(id),
    PRIMARY KEY(source,external_id)) WITHOUT ROWID;

CREATE TABLE crm_locations(
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    name TEXT,
    organization_id TEXT,
    cms_site_id TEXT,
    cms_org_id TEXT,
    address TEXT,
    suite TEXT,
    city TEXT,
    state TEXT,
    zip TEXT,
    phone TEXT,
    owner_id TEXT,
    updated_at TEXT,
    archived INTEGER NOT NULL DEFAULT 0,
    run_id INTEGER NOT NULL REFERENCES crm_runs(id),
    PRIMARY KEY(source,external_id)) WITHOUT ROWID;

CREATE TABLE crm_contacts(
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    name TEXT,
    organization_id TEXT,
    location_id TEXT,
    role TEXT,
    decision_maker INTEGER,
    updated_at TEXT,
    archived INTEGER NOT NULL DEFAULT 0,
    run_id INTEGER NOT NULL REFERENCES crm_runs(id),
    PRIMARY KEY(source,external_id)) WITHOUT ROWID;

CREATE TABLE crm_opportunities(
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    organization_id TEXT,
    location_id TEXT,
    owner_id TEXT,
    stage TEXT,
    opened_at TEXT,
    closed_at TEXT,
    reason_code TEXT,
    acquisition_source TEXT,
    updated_at TEXT,
    archived INTEGER NOT NULL DEFAULT 0,
    stage_class TEXT,
    run_id INTEGER NOT NULL REFERENCES crm_runs(id),
    PRIMARY KEY(source,external_id)) WITHOUT ROWID;

CREATE TABLE crm_stage_history(
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    opportunity_id TEXT,
    stage TEXT,
    occurred_at TEXT,
    updated_at TEXT,
    archived INTEGER NOT NULL DEFAULT 0,
    stage_class TEXT,
    run_id INTEGER NOT NULL REFERENCES crm_runs(id),
    PRIMARY KEY(source,external_id)) WITHOUT ROWID;

CREATE TABLE crm_ownership_history(
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    organization_id TEXT,
    location_id TEXT,
    opportunity_id TEXT,
    owner_id TEXT,
    occurred_at TEXT,
    updated_at TEXT,
    archived INTEGER NOT NULL DEFAULT 0,
    run_id INTEGER NOT NULL REFERENCES crm_runs(id),
    PRIMARY KEY(source,external_id)) WITHOUT ROWID;

CREATE TABLE crm_activities(
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    kind TEXT,
    representative_id TEXT,
    organization_id TEXT,
    location_id TEXT,
    opportunity_id TEXT,
    contact_id TEXT,
    occurred_at TEXT,
    updated_at TEXT,
    archived INTEGER NOT NULL DEFAULT 0,
    run_id INTEGER NOT NULL REFERENCES crm_runs(id),
    PRIMARY KEY(source,external_id)) WITHOUT ROWID;

CREATE TABLE crm_tasks(
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    representative_id TEXT,
    organization_id TEXT,
    location_id TEXT,
    opportunity_id TEXT,
    due_at TEXT,
    completed_at TEXT,
    updated_at TEXT,
    archived INTEGER NOT NULL DEFAULT 0,
    run_id INTEGER NOT NULL REFERENCES crm_runs(id),
    PRIMARY KEY(source,external_id)) WITHOUT ROWID;

CREATE TABLE crm_partners(
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    name TEXT,
    updated_at TEXT,
    archived INTEGER NOT NULL DEFAULT 0,
    run_id INTEGER NOT NULL REFERENCES crm_runs(id),
    PRIMARY KEY(source,external_id)) WITHOUT ROWID;

CREATE TABLE crm_introductions(
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    partner_id TEXT,
    organization_id TEXT,
    opportunity_id TEXT,
    representative_id TEXT,
    occurred_at TEXT,
    updated_at TEXT,
    archived INTEGER NOT NULL DEFAULT 0,
    run_id INTEGER NOT NULL REFERENCES crm_runs(id),
    PRIMARY KEY(source,external_id)) WITHOUT ROWID;

PRAGMA user_version=6;
COMMIT;
