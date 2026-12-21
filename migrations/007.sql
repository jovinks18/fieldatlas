BEGIN IMMEDIATE;
-- Contract value in integer cents, exactly as recorded by the CRM. Never estimated.
ALTER TABLE crm_opportunities ADD COLUMN amount INTEGER;
ALTER TABLE crm_opportunities ADD COLUMN currency TEXT;

-- Local review preferences. Kept apart from the connector configuration, so
-- changing a threshold never clears a validated connection or its checkpoints.
CREATE TABLE performance_settings(
 source TEXT PRIMARY KEY, config TEXT NOT NULL, updated TEXT NOT NULL) WITHOUT ROWID;

PRAGMA user_version=7;
COMMIT;
