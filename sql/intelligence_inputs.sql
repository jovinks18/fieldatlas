-- Equal NPI rosters within the same group and ZIP at different streets warrant review.
-- Never merge these offices or disclose the roster in a brief.
WITH rosters AS (
    SELECT org_pac_id, adrs_id, list(npi ORDER BY npi) AS roster
    FROM office_clinicians GROUP BY ALL
), facts AS (
    SELECT d.*, count(DISTINCT adr_ln_1) OVER
        (PARTITION BY org_pac_id, zip_code, roster) > 1 AS roster_collision
    FROM decisions d JOIN rosters USING (org_pac_id, adrs_id)
    WHERE target = ?
)
SELECT * FROM facts ORDER BY org_pac_id, adrs_id;
