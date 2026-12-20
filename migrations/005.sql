BEGIN IMMEDIATE;
CREATE TABLE territory_sites(market TEXT,id TEXT,PRIMARY KEY(market,id)) WITHOUT ROWID;
CREATE TABLE prepared(market TEXT PRIMARY KEY);
CREATE TABLE locality(id TEXT PRIMARY KEY, city TEXT,state TEXT,zip TEXT);
CREATE INDEX local_city ON locality(city,state);
CREATE INDEX projection_phone ON projection(phone);
PRAGMA user_version=5;
COMMIT;
