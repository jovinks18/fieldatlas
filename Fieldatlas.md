# Fieldatlas
## Houston field sales planning • Codex build brief

A new rep has one morning in Houston. Which five offices should they investigate, what evidence supports that choice, and what should they verify before driving there?

Build an independent portfolio product. No affiliation with Akomi is implied. Work in the user's repository. Start with milestone 1 only. Preserve unrelated work and follow the repository instructions. Do not copy the prior illustrative prototype, its data or its coordinates. Do not contact practices, upload customer data, deploy or incur charges.

### First customer and hypothesis

The daily user is a field rep. The founder reviews the logic behind the list and learns from outcomes. Start with Houston, Texas addresses in the CMS file, not the entire metro area. Investigate orthopedic surgery first, with gastroenterology and cardiology as comparisons. Match actual specialty labels from the file and document all mappings. The hypothesis is that an office coordinating referrals or authorizations may benefit from automation. A specialty label cannot establish workload, purchase intent or product fit.

The initial test segment is offices with 3–20 distinct observed clinicians and at least one clinician in the target specialty. Keep larger and smaller sites available for comparison. These thresholds are experimental. No verified ownership, headcount, insurance mix, call volume or purchasing authority is assumed.

### Data decisions

1. [CMS Doctors and Clinicians National Downloadable File](https://data.cms.gov/provider-data/dataset/mj5m-pzi6) is the first source. Use [the dictionary](https://data.cms.gov/provider-data/sites/default/files/data_dictionaries/physician/DOC_Data_Dictionary.pdf) and inspect the actual release headers before coding assumptions. This is a Medicare-derived subset with a claims lookback. Never describe results as a census of practices.
2. [NPPES V2 bulk releases](https://download.cms.gov/nppes/NPI_Files.html) are later enrichment. Incorporate active records, alternative business names and non-primary sites. Do not use the [registry search API](https://npiregistry.cms.hhs.gov/registry/help-api) for bulk ingestion. An individual NPI can link a clinician but cannot establish the organization's NPI. Require explicit evidence or reviewed matching. Keep unresolved matches separate.
3. [US Census Geocoder](https://www.census.gov/programs-surveys/geography/technical-documentation/complete-technical-documentation/census-geocoder.html) supports batches of up to 10,000 addresses. Its coordinates are interpolations. Cache source, benchmark, matched address and status. Never plot unmatched records at a fallback point.

## Milestone 1 • Implement a trustworthy office list

Deliver a runnable local data pipeline and a usable CSV before building a web app. Use Python, DuckDB for local persistent analytics, SQL and pytest unless the repository has an equivalent stack. Pin dependencies and document setup. Keep files and generated databases out of version control. No paid service, cloud credential or remote database is required.

### Acquisition and storage

- Inspect the repository first. Briefly state the plan and then implement it in this session. Verify the CMS download link from current catalog metadata using the stable dataset ID. Do not guess a dated URL. Accept a local CSV or ZIP as an alternative. Support a streamed, restart-safe download to a temporary file, validate status and content, then atomically promote it. Bound archive extraction and reject unsafe paths. Never read the entire national file into a Python list.
- Record immutable source metadata including dataset ID, source URL or local origin, release date if available, retrieval time in UTC, SHA-256, header map, and row counts. Use an explicit unknown value when metadata is absent. Keep the last successful snapshot queryable if a refresh fails. Rerunning the same bytes must not multiply rows. Make all IDs, ZIPs and phones strings.
- Inspect and map NPI, Ind_enrl_ID, Org_PAC_ID, adrs_id, Facility Name, Pri_spec, adr_ln_1, adr_ln_2, ln_2_sprs, City/Town, State, ZIP Code, Telephone Number and num_org_mem. Handle BOM, casing, whitespace and quoted commas. Validate the release schema and report missing required fields clearly. Do not silently skip malformed records.
- Filter on normalized city HOUSTON and state TX, retaining the source address. Preserve the full address identifier, including its final two characters. Keep the suite and suite suppression flag. Do not infer an undisclosed suite. Exclude unnecessary personal fields and all patient data.

### Entity model and rules

| Object | Identity within snapshot | Rule |
| --- | --- | --- |
| Source affiliation | NPI, Ind_enrl_ID, Org_PAC_ID, adrs_id | Collapse exact duplicates. Report conflicting rows separately. |
| Group | Org_PAC_ID | Use legal facility name for display only. |
| Office candidate | Org_PAC_ID + full adrs_id | Keep co-located groups distinct. Keep branches of a single group linked. |
| Clinician at office | Office key + NPI | Count once across enrollments. Count distinct NPIs per specialty. |
| Review queue | Source row + reason | Missing group, address ID or NPI, inconsistent labels, ambiguous locations and bad records stay auditable. |

Retain valid ungrouped clinicians in a separate unresolved view. A missing group ID does not prove a solo practice. Keep group-wide num_org_mem separate from observed site count. A candidate location may be a hospital, a billing affiliation or an office unsuitable for walk-ins. Mark visit eligibility unverified until explicitly reviewed. One building with several suites may be one parking stop but is not necessarily one buyer.

### Deliverables and tests

Provide working commands equivalent to the following and run them against a real release if accessible.

~~~sh
make setup
make fetch
make ingest
make audit
make shortlist
make test
~~~

Support an offline path such as make ingest INPUT=/absolute/path/to/release.csv. Document exact commands, required disk space if measured, output locations and recovery instructions in README.md. Supply a concise data dictionary and reproducible queries.

Produce the following outputs.

- offices.csv with one row per group-location, name, public business address, reported business phone where available, group ID, full address ID, observed distinct clinician count, specialty mix, group-wide size when present, source reference, quality flags and verification status.
- shortlist.csv with up to five different groups in the experimental segment. Rank by target-specialty clinician count descending, then observed site count descending, then stable IDs. Select the highest-ranked location per group before applying the limit. Add evidence and a verification question for each selection. Return fewer than five if necessary. Never fill gaps with invented prospects.
- review.csv and audit.json covering record disposition, missing keys, duplicates, group and location totals, specialty distribution, conflicts and reasons a candidate was excluded. Reconcile Houston input rows to mutually exclusive disposition counts. Separate rows from distinct entities.
- A human-readable report with actual run date, release, counts, five candidate explanations where possible, limitations and a trace from one candidate back to its contributing records. Provide a review checklist for confirming a real outpatient office, correct suite, suitable visit policy and decision-maker location against public practice pages.

Test multiple enrollments for one NPI, separate suites, co-located groups, one group across sites, missing identifiers, leading zeroes, blank phones, quoted names, specialty mapping, exact duplicates, conflicting records, case variations, failed refresh, repeat imports and deterministic top-five selection. Small synthetic inputs are permitted exclusively in isolated automated tests. Never load them into product data or present them as real results.

If access is blocked, complete the implementation, run the isolated tests, document the exact blocker and give the one command to rerun with the real file. Do not present the milestone as validated until a real run passes. Finish by reporting changes, tests, real counts if available and remaining gaps. Stop at this boundary.

## Later milestones • Design direction only

1. **Review and map.** Add a FastAPI service and a Next.js/TypeScript interface with MapLibre. Use real geocodes and an authorized tile source with attribution. Show matched, ambiguous and failed addresses separately. Retain a manual review history with evidence URLs. Introduce PostgreSQL/PostGIS when multi-user edits or spatial queries require it.
2. **Plan a route.** Capture rep start, end, time budget, office hours if verified and time per visit. Use a road travel-time matrix from a configured routing service. Compare the chosen route to the original score order for the same stops and constraints. Label modeled time savings as estimates. Never draw simulated streets or claim actual time saved.
3. **Prepare visits.** Show the source-backed account facts, open questions and suggested pitch separately. Generate role-specific briefs only with a configured model. Each factual claim needs a source. Without model access, show the evidence and a clear unavailable state. No patient free text or patient identifiers.
4. **Run the pipeline.** Persist visits, next steps, objections, stage changes and signed dates. Track source attribution and partner introductions separately from accounts. Count signed deals once. Define active partners by introductions during the prior calendar quarter. Track time from rep start to first signature and signed practices per rep.
5. **Validate with users.** Ask a rep to choose five visits without the tool and then on a comparable territory with it. Measure planning time, verified usable offices, duplicate buyer rate and reasons for rejected suggestions. Report measured outcomes only. Before any shared deployment add authentication, tenant isolation, server-side secrets and access tests.

### Discovery questions for the first rep conversation

- Walk me through the last five visits you chose. What made you skip the next office on your list?
- When was the last time a listed address failed you? What would have helped you catch that earlier?
- How do you tell whether a manager at a branch can authorize a pilot?
- Which objection changed your pitch most recently? Where did you record it?
- What would convince you to change tomorrow's route?
