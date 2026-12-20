-- The incoming partition is either legacy Houston or a state. Group metadata stays local to a CMS postal city.
CREATE OR REPLACE MACRO norm(x) AS
    nullif(upper(trim(regexp_replace(x, '\s+', ' ', 'g'))), '');

CREATE OR REPLACE TABLE records AS
WITH cleaned AS (
    SELECT source_row::BIGINT AS source_row, row_hash,
           norm(npi) AS npi, norm(ind_enrl_id) AS ind_enrl_id,
           norm(org_pac_id) AS org_pac_id, norm(adrs_id) AS adrs_id,
           norm(facility_name) AS facility_name, norm(pri_spec) AS pri_spec,
           norm(adr_ln_1) AS adr_ln_1, norm(adr_ln_2) AS adr_ln_2,
           norm(ln_2_sprs) AS ln_2_sprs, norm(city) AS city, norm(state) AS state,
           norm(zip_code) AS zip_code, norm(phone) AS phone,
           norm(num_org_mem) AS num_org_mem
    FROM incoming
), checked AS (
    SELECT *,
        row_number() OVER (PARTITION BY row_hash ORDER BY source_row) AS copy_no,
        count(DISTINCT row_hash) OVER (
            PARTITION BY npi, ind_enrl_id, org_pac_id, adrs_id
        ) AS versions,
        concat_ws('|',
            IF(npi IS NULL, 'missing_npi', NULL),
            IF(npi IS NOT NULL AND NOT regexp_full_match(npi, '[0-9]{10}'), 'invalid_npi', NULL),
            IF(ind_enrl_id IS NULL, 'missing_enrollment', NULL),
            IF(adrs_id IS NULL, 'missing_address_id', NULL),
            IF(org_pac_id IS NULL, 'missing_group', NULL),
            IF(org_pac_id IS NOT NULL AND NOT regexp_full_match(org_pac_id, '[0-9]{10}'),
               'invalid_group', NULL)
        ) AS key_issues
    FROM cleaned
)
SELECT *, CASE
    WHEN copy_no > 1 THEN 'duplicate'
    WHEN key_issues NOT IN ('', 'missing_group') THEN 'invalid_key'
    WHEN versions > 1 THEN 'conflict'
    WHEN org_pac_id IS NULL THEN 'ungrouped'
    ELSE 'accepted'
END AS disposition
FROM checked;

CREATE OR REPLACE VIEW unresolved AS SELECT * FROM records WHERE disposition = 'ungrouped';
CREATE OR REPLACE VIEW affiliations AS SELECT * FROM records WHERE disposition = 'accepted';
CREATE OR REPLACE VIEW clinicians AS
    SELECT DISTINCT npi FROM records WHERE disposition IN ('accepted','ungrouped');
CREATE OR REPLACE VIEW office_clinicians AS
    SELECT DISTINCT org_pac_id, adrs_id, npi FROM affiliations;

CREATE OR REPLACE TABLE organizations AS
SELECT org_pac_id, city, state,
       IF(count(DISTINCT facility_name) = 1, min(facility_name), NULL) AS facility_name,
       IF(count(DISTINCT num_org_mem) = 1, min(num_org_mem), NULL) AS num_org_mem,
       count(DISTINCT adrs_id) AS houston_sites,
       count(DISTINCT facility_name) > 1 AS name_conflict,
       count(DISTINCT num_org_mem) > 1 AS size_conflict
FROM affiliations GROUP BY org_pac_id,city,state;

CREATE OR REPLACE TABLE locations AS
SELECT adrs_id, count(DISTINCT org_pac_id) AS group_count,
       count(DISTINCT (adr_ln_1, adr_ln_2, ln_2_sprs, zip_code)) > 1 AS address_variants
FROM affiliations GROUP BY adrs_id;

CREATE OR REPLACE VIEW specialty_counts AS
SELECT org_pac_id, adrs_id, pri_spec, count(DISTINCT npi) AS clinicians
FROM affiliations GROUP BY ALL;

CREATE OR REPLACE TABLE offices AS
WITH sites AS (
    SELECT org_pac_id, adrs_id, count(DISTINCT npi) AS observed_clinicians,
           count(*) AS affiliation_count,
           IF(count(DISTINCT phone) = 1, min(phone), NULL) AS phone,
           string_agg(DISTINCT phone, ' | ' ORDER BY phone) AS reported_phones,
           bool_or(NOT regexp_full_match(phone, '[0-9]{10}')) AS check_phone,
           bool_or(ln_2_sprs = 'Y') AS suppressed,
           count(DISTINCT phone) > 1 AS phone_conflict,
           count(DISTINCT (adr_ln_1, adr_ln_2, ln_2_sprs, zip_code)) > 1 AS ambiguous,
           bool_or(pri_spec IS NULL) AS missing_specialty
    FROM affiliations GROUP BY org_pac_id, adrs_id
), representative AS (
    -- Select an intact source address. Never combine pieces across rows.
    SELECT org_pac_id, adrs_id, source_row AS address_source_row,
           adr_ln_1, adr_ln_2, ln_2_sprs, city, state, zip_code
    FROM affiliations
    QUALIFY row_number() OVER (PARTITION BY org_pac_id, adrs_id
        ORDER BY adr_ln_1, adr_ln_2, ln_2_sprs, zip_code, source_row) = 1
), mix AS (
    SELECT org_pac_id, adrs_id,
           string_agg(coalesce(pri_spec, 'UNKNOWN') || ' (' || clinicians || ')',
                      ' | ' ORDER BY pri_spec) AS specialty_mix
    FROM specialty_counts GROUP BY org_pac_id, adrs_id
)
SELECT s.org_pac_id, s.adrs_id, o.facility_name, a.* EXCLUDE (org_pac_id, adrs_id),
       s.phone, s.reported_phones, s.observed_clinicians, s.affiliation_count, m.specialty_mix,
       o.num_org_mem, o.houston_sites, l.group_count, x.sha256 AS source_sha256,
       x.release_date, 'unverified' AS visit_status,
       concat_ws('|',
           IF(o.name_conflict, 'inconsistent_name', NULL),
           IF(o.facility_name IS NULL AND NOT o.name_conflict, 'missing_name', NULL),
           IF(o.size_conflict, 'inconsistent_group_size', NULL),
           IF(s.ambiguous, 'ambiguous_location', NULL),
           IF(l.address_variants, 'address_variants', NULL),
           IF(l.group_count > 1, 'shared_address', NULL),
           IF(a.adr_ln_1 IS NULL, 'missing_street', NULL),
           IF(a.zip_code IS NULL, 'missing_zip', NULL),
           IF(s.suppressed, 'suite_suppressed', NULL),
           IF(s.check_phone, 'check_phone_format', NULL),
           IF(s.phone_conflict, 'multiple_phones', NULL),
           IF(s.phone IS NULL AND NOT s.phone_conflict, 'missing_phone', NULL),
           IF(s.missing_specialty, 'missing_specialty', NULL)
       ) AS quality_flags,
       concat_ws('|',
           IF(o.facility_name IS NULL, 'unresolved_name', NULL),
           IF(a.adr_ln_1 IS NULL, 'missing_street', NULL),
           IF(s.ambiguous, 'ambiguous_location', NULL)
       ) AS review_blockers
FROM sites s JOIN representative a USING (org_pac_id, adrs_id)
JOIN mix m USING (org_pac_id, adrs_id)
JOIN organizations o ON s.org_pac_id=o.org_pac_id AND a.city IS NOT DISTINCT FROM o.city AND a.state IS NOT DISTINCT FROM o.state
JOIN locations l USING (adrs_id)
CROSS JOIN snapshot x;

CREATE OR REPLACE VIEW review AS
WITH flagged AS (
    SELECT r.source_row, concat_ws('|', nullif(r.key_issues,''),
        IF(r.disposition = 'duplicate', 'exact_duplicate', NULL),
        IF(r.disposition = 'conflict', 'conflicting_affiliation', NULL),
        IF(r.adr_ln_1 IS NULL, 'missing_street', NULL),
        IF(r.ln_2_sprs = 'Y', 'suite_suppressed', NULL),
        IF(NOT regexp_full_match(r.phone, '[0-9]{10}'), 'check_phone_format', NULL),
        IF(NOT regexp_full_match(r.zip_code, '[0-9]{5}([0-9]{4})?'), 'check_zip', NULL),
        IF(r.pri_spec IS NULL, 'missing_specialty', NULL),
        IF(r.org_pac_id IS NOT NULL AND r.facility_name IS NULL, 'missing_name', NULL),
        IF(r.disposition = 'accepted', nullif(o.quality_flags,''), NULL)
    ) AS reasons
    FROM records r LEFT JOIN offices o USING (org_pac_id, adrs_id)
)
SELECT i.*, r.disposition, f.reason
FROM (SELECT source_row, unnest(list_distinct(string_split(reasons, '|'))) AS reason
      FROM flagged WHERE reasons <> '') f
JOIN incoming i USING (source_row) JOIN records r USING (source_row);
