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
