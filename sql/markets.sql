-- Membership is unique within each geographic level. Suppress cross-state joins.
CREATE OR REPLACE TABLE membership AS
WITH linked AS (
 SELECT id, state, city, left(zip_code,5) AS z, county,metro,cs,place,ps
 FROM sites LEFT JOIN crosswalk ON zip=left(zip_code,5)
)
SELECT id, unnest(['state:'||state,'postal:'||state||':'||city,
  IF(regexp_full_match(z,'[0-9]{5}'),'zip:'||z,NULL),
  IF(cs=state,'county:'||county,NULL),IF(cs=state,'metro:'||metro,NULL),
  IF(ps=state,'city:'||place,NULL)]) AS key
FROM linked;
DELETE FROM membership WHERE key IS NULL;
INSERT INTO geography
 SELECT DISTINCT 'postal:'||state||':'||city,'postal',city||', '||state,state,NULL,'' FROM localities WHERE city IS NOT NULL;
INSERT INTO geography
 SELECT DISTINCT 'zip:'||zip,'zip',zip,NULL,NULL,'' FROM localities ANTI JOIN geography ON 'zip:'||zip=key WHERE regexp_full_match(zip,'[0-9]{5}');

CREATE OR REPLACE TABLE markets AS
 SELECT g.*,count(m.id) AS offices FROM geography g LEFT JOIN membership m USING(key)
 WHERE key IN (SELECT 'zip:'||zip FROM localities UNION SELECT 'postal:'||state||':'||city FROM localities
 UNION SELECT 'state:'||state FROM localities UNION SELECT key FROM membership)
 GROUP BY ALL;

-- The location, not the specialty row, is the unit even if several specialties qualify.
CREATE OR REPLACE TABLE measures AS
WITH eligible AS (
 SELECT * FROM qualifying UNION ALL
 SELECT id,'all',max(fit) FROM qualifying GROUP BY id
), accounts AS (
 SELECT e.id,e.specialty,e.fit>=cutoff AS high,s.org_pac_id,
  (regexp_full_match(coalesce(phone,''),'[0-9]{10}')::int +
   regexp_full_match(zip_code,'[0-9]{5}([0-9]{4})?')::int +
   (coalesce(ln_2_sprs,'')<>'Y')::int +
   (NOT contains(quality_flags,'missing_specialty'))::int)/4.0 AS complete
 FROM eligible e JOIN sites s USING(id) CROSS JOIN threshold
), by_group AS (
 SELECT key,specialty,org_pac_id,count(*) n,sum(high::int) AS high_n,sum(complete) AS completeness
 FROM accounts JOIN membership USING(id) GROUP BY ALL
)
SELECT key,specialty,count(*) AS orgs,sum(n)::int AS eligible,sum(high_n)::int AS high_count,
 sum(if(n>1,n,0))::int AS multi,sum(completeness)/sum(n) AS complete
FROM by_group GROUP BY ALL;

CREATE OR REPLACE TABLE normalized AS
WITH inputs AS (
 SELECT m.*,g.kind,100*eligible/area AS density,
  sum(high_count) over peer /sum(eligible) over peer AS mean_fit,
  sum(multi) over peer /sum(eligible) over peer AS mean_multi,
  sum(complete*eligible) over peer /sum(eligible) over peer AS mean_complete
 FROM measures m JOIN markets g USING(key)
 WHERE area>0 WINDOW peer AS (PARTITION BY kind,specialty)
), factors AS (
 SELECT *,ln(1+eligible)/max(ln(1+eligible)) over peer AS volume,
  (high_count+prior*mean_fit)/(eligible+prior) AS concentration,
  least(1,ln(1+density)/quantile_cont(ln(1+density),0.99) over peer) AS compactness,
  (multi+prior*mean_multi)/(eligible+prior) AS expansion,
  (complete*eligible+prior*mean_complete)/(eligible+prior) AS quality
 FROM inputs CROSS JOIN threshold WINDOW peer AS (PARTITION BY kind,specialty)
)
SELECT key,specialty,density,volume,concentration,compactness,expansion,quality FROM factors;
DROP TABLE geography;
DROP TABLE crosswalk;
DROP TABLE qualifying;
