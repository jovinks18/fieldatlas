CREATE OR REPLACE TABLE targets AS
SELECT * FROM (VALUES
    ('orthopedic', 'ORTHOPEDIC SURGERY'),
    ('gastroenterology', 'GASTROENTEROLOGY'),
    ('cardiology', 'CARDIOVASCULAR DISEASE (CARDIOLOGY)')
) AS t(target, target_label);

CREATE OR REPLACE VIEW decisions AS
WITH assessed AS (
    SELECT o.*, t.*, coalesce(s.clinicians, 0) AS target_clinicians,
           concat_ws('|', nullif(o.review_blockers, ''),
               IF(o.observed_clinicians < 3, 'below_3', NULL),
               IF(o.observed_clinicians > 20, 'above_20', NULL),
               IF(s.clinicians IS NULL, 'no_target', NULL)
           ) AS exclusions
    FROM offices o CROSS JOIN targets t
    LEFT JOIN specialty_counts s ON s.org_pac_id = o.org_pac_id
        AND s.adrs_id = o.adrs_id AND s.pri_spec = t.target_label
), by_group AS (
    SELECT *, row_number() OVER (
        PARTITION BY target, org_pac_id
        ORDER BY target_clinicians DESC, observed_clinicians DESC, adrs_id
    ) AS site_rank
    FROM assessed WHERE exclusions = ''
), finalists AS (
    SELECT target, org_pac_id, adrs_id, row_number() OVER (
        PARTITION BY target
        ORDER BY target_clinicians DESC, observed_clinicians DESC, org_pac_id, adrs_id
    ) AS group_rank
    FROM by_group WHERE site_rank = 1
)
SELECT a.*, f.group_rank,
       CASE WHEN exclusions <> '' THEN exclusions
            WHEN f.group_rank IS NULL THEN 'higher_ranked_branch'
            WHEN f.group_rank > 5 THEN 'outside_top_five'
            ELSE 'selected' END AS decision
FROM assessed a LEFT JOIN finalists f USING (target, org_pac_id, adrs_id);

CREATE OR REPLACE VIEW shortlist AS
SELECT group_rank AS rank, * EXCLUDE (group_rank, decision, exclusions),
       format('{} of {} distinct observed clinicians list {} as primary. Best eligible site among {} Houston group locations.',
              target_clinicians, observed_clinicians, target_label, houston_sites) AS evidence,
       format('Does {} operate an outpatient clinic at {}{} and is the referral or authorization lead based there? Confirm suite and visitor policy.',
              facility_name, adr_ln_1, coalesce(' ' || adr_ln_2, '')) AS verification_question
FROM decisions WHERE decision = 'selected';
