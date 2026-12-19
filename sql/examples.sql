-- Run from the project root with the README Python snippet.
SELECT disposition, count(*) AS houston_rows FROM records GROUP BY 1 ORDER BY 1;

SELECT (SELECT count(*) FROM clinicians) AS clinicians,
       (SELECT count(*) FROM organizations) AS organizations,
       (SELECT count(*) FROM locations) AS grouped_address_ids,
       (SELECT count(*) FROM offices) AS group_locations,
       (SELECT count(*) FROM unresolved) AS ungrouped_rows;

SELECT target, count(*) AS eligible_sites, count(DISTINCT org_pac_id) AS eligible_groups
FROM decisions WHERE exclusions = '' GROUP BY 1 ORDER BY 1;

SELECT rank, facility_name, adr_ln_1, adr_ln_2, evidence, verification_question
FROM shortlist WHERE target = 'orthopedic' ORDER BY rank;

SELECT a.source_row, a.npi, a.ind_enrl_id, a.org_pac_id, a.adrs_id, a.pri_spec
FROM affiliations a JOIN shortlist s USING (org_pac_id, adrs_id)
WHERE s.target = 'orthopedic' AND s.rank = 1 ORDER BY a.source_row;

SELECT decision, count(*) AS offices
FROM decisions WHERE target = 'orthopedic' GROUP BY 1 ORDER BY 1;
