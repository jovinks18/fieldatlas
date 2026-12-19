# Fieldatlas · Milestone 4 delivery

Houston, December 18, 2026 Pacific. [Runbook](README.md) · [Plan](MILESTONE_4_PLAN.md) · [Live workspace](http://127.0.0.1:3000) · [OpenAPI](http://127.0.0.1:8000/docs)

The field team can review 176 pending proposals from 15 attempted organizations. Six pages met the branch matching rule. None of the proposals has been approved or rejected in the live workspace. No practice was contacted. All four existing holds remain open.

## Territory baseline and change

The [baseline](outputs/research/baseline-5069ba74f0926e08f838a363a8503db9e9c3ad6466d70484ea01285364914015.json) precedes Census retries. [Evaluation JSON](outputs/research/evaluation.json) contains the current measurement, review history, individual sources, excerpts, method, hash, timestamps, match reasons, review status and failure details. Local outputs are excluded from Git.

| Measure | Before | After |
| --- | ---: | ---: |
| Eligible group-locations | 119 | 119 |
| Eligible organizations | 47 | 47 |
| All candidates / organizations | 2,467 / 1,082 | 2,467 / 1,082 |
| Eligible mapped | 105 (88.2%) | 107 (89.9%) |
| All mapped | 2,157 (87.4%) | 2,167 (87.8%) |
| Any active external verification | 5 (4.2%) | 5 (4.2%) |
| Verified public address | 5 (4.2%) | 5 (4.2%) |
| Verified business telephone | 4 (3.4%) | 4 (3.4%) |
| Mean weighted evidence coverage | 52.61% | 52.61% |
| Research required | 111 | 111 |
| Unresolved holds | 4 | 4 |
| Call first | 4 | 4 |
| Visit ready | 0 | 0 |

Counts use one representative eligible evaluation per full group and address pair, across specialties. External coverage counts locations with any active external observation, including a conflict. Weighted evidence coverage also includes CMS completeness and identity. Map matches and pending research confer no readiness credit.

## Geocoding recovery

The [Census batch service](https://geocoding.geo.census.gov/geocoder/Geocoding_Services_API.html) received alternate formats for 14 distinct eligible streets. The [retry ledger](outputs/research/recovery.json) contains 67 variants. We expanded street terms and tried city/state or ZIP independently while retaining house numbers. An exact returned street after normalization, Houston, TX, the original ZIP and one consistent point were required. The original address and failed cache record remain intact. The recovered building links apply to all corresponding offices, including eight more outside the eligible cohort. [Coverage and statuses](outputs/geocoding/coverage.md) · [Location records](outputs/geocoding/locations.csv)

**2 of 14 recovered (14.3%).** North Loop abbreviations were material. South Loop service road results with ZIP 77054 were discarded. No missing city, state or ZIP explained this cohort. Suite text was already removed at the building stage. The table records plausible explanations for misses, without attributing an unreported cause to Census. Links for unresolved rows are research leads only. They were not used to assign coordinates or approve evidence.

| CMS street | Result and next check |
| --- | --- |
| 2600 N Loop W | Recovered with expanded directional terms. [Practice location](https://www.oadoc.com/houston-heights-orthopaedic-surgery-houston-tx/) |
| 1900 N Loop W | Recovered with expanded directional terms. CMS unit and clinic text preserved separately. |
| 837 Cypress Creek Pkwy | Expanded parkway failed. Check road alias and address range against [1960 Physician Associates](https://www.1960pa.care/cypress-creek-location). |
| 19002 Park Row | City and ZIP variants failed. Check operating name and suite 207 against [Integrity Cardiology](https://www.integritycardiology.com/contact). |
| 545 Gulfgate Ctr Mall | Center spelling failed. Check mall access street against [CenterWell](https://www.centerwellprimarycare.com/en/locations/houston). |
| 520 Gulfgate Ctr Mall | Same mall, separate building number. Check [Gulfgate Clinic](https://www.kelsey-seybold.com/find-a-location/gulfgate-clinic). |
| 8301 Katy Fwy | Freeway expansion failed. Check frontage road and unit with [Texas Regional Physicians](https://texasregionalphysicians.com/locations/). |
| 1140 Business Ctr Dr | Center and Drive expansion failed. Review street and ZIP against the [Texas project record](https://www.tdlr.texas.gov/TABS/Search/Print/TABS2025008323). No postal correction inferred. |
| 10950 Resource Pkwy | Parkway expansion failed despite a matching [CLS listing](https://cls.health/locations/gastroenterology-southeast-houston). Possible address range limitation. |
| 1708 Red Oak Dr | Possible missing digit. See BHS below. Do not use the 17080 pin. |
| 13009 Gulf Commerce Dr | Expanded Drive failed. Check range and the organization associated with [the listed suite](https://doctors.wellmedhealthcare.com/locations/details/81573). |
| 19926 Northwest Fwy | Check US 290 frontage address against [Northwest Campus](https://www.kelsey-seybold.com/find-a-location/northwest-campus). |
| 22485 Tomball Pkwy | Check highway alias and [suite 2100](https://doctors.wellmedhealthcare.com/locations/details/8701). |
| 18220 Tomball Pkwy | Check TX 249 frontage and [clinic directions](https://warnockmd.com/contact-us/directions-to-our-clinic/tomball/). Distinct from 22485. |

## Research pilot

I used public web discovery to select URLs for [the manifest](config/research_sources.json), then ran the application's manual URL adapter against real public pages. The pilot includes five separate organizations in each specialty, selected for incomplete evidence, commercial fit (71.36–94.20), branch investigation and availability of relevant URLs. It is a purposive sample. Search snippets did not enter the verification ledger.

| Specialty and linked source | CMS branch | Candidate match | Proposals | Flags |
| --- | --- | --- | ---: | ---: |
| Ortho · [OrthoLoneStar / Fondren](https://www.fondren.com/locations/memorial/) | 8731 Katy | Uncertain | 18 | 5 |
| Ortho · [Southwest Orthopedic](https://www.mysurgeon.com/location/tx/houston) | 6560 Fannin | Branch | 14 | 6 |
| Ortho · [Orthopaedic Associates](https://www.oadoc.com/houston-heights-orthopaedic-surgery-houston-tx/) | 2600 N Loop W | Branch | 10 | 0 |
| Ortho · [Texas Regional Physicians](https://texasregionalphysicians.com/locations/) | 8301 Katy | Uncertain | 13 | 4 |
| Ortho · [UT Physicians](https://www.utphysicians.com/clinic/ut-cardiothoracic-and-vascular-surgery-clinic-tmc/) | 6400 Fannin 2850 | Robots HTTP 403 | 0 | 0 |
| GI · [Houston Regional GI](https://www.hrgastro.com/contact-us-gastroenterology-hepatology-sugar-land-humble-kingwood-houston-tx.html) | 1213 Hermann | Uncertain | 11 | 1 |
| GI · [CLS Health](https://cls.health/locations/gastroenterology-southeast-houston) | 10950 Resource | Branch | 21 | 3 |
| GI · [Gastrointestinal Care Consultants](https://giccpa.com/home/contact_us) | 12121 Richmond | Uncertain | 7 | 2 |
| GI · [Digestive and Liver Disease Consultants](https://www.dldcgi.com/digestive-and-liver-disease-center-contact-us) | 275 Lantern Bend | Branch | 18 | 3 |
| GI · [Digestive and Liver Specialists](https://www.gidocs.com/contact-5) | 915 Gessner | Branch | 17 | 5 |
| Cardiology · [HBH SECVA](https://southeastcardio.com/contact/) | 11920 Astoria | Uncertain | 16 | 3 |
| Cardiology · [Baylor](https://www.bcm.edu/healthcare/for-patients/locations/cardiology-fannin-tower) | 6624 Fannin | Uncertain | 18 | 3 |
| Cardiology · [Heart Care Center](https://www.theheartcarecenter.com/locations/houston-tx/) | 13325 Hargrave | Branch | 12 | 1 |
| Cardiology · [CenterWell](https://www.centerwellprimarycare.com/en/locations/houston) | 1910 John Ralston | Directory URL only | 1 | 0 |
| Cardiology · [Cardiovascular Association / Vital](https://vitalheartandvein.com/locations/west-houston/) | 12121 Richmond | Page HTTP 403 | 0 | 0 |

- The collector retrieved 13 pages (86.7%). Twelve yielded content beyond the URL. The original run marked the CenterWell directory completed, although the page yielded no branch facts. Future URL-only results report no supported fields. Six branch candidates and seven uncertain pages include that directory.
- Of 176 pending proposals, 164 came from deterministic page parsing, including 12 titles. Twelve are operator-classified website URLs. There were 27 address strings, 29 phones, 13 suites, 10 operating names, 28 specialty mentions, 15 hours fragments, 25 appointment mentions, two referral references, one affiliation, one recall and one insurance reference. Repetition across structured markup and visible text is possible. No approved or rejected pilot observations. Ten address proposals across six branches qualified for score preview. No phone passed the single-branch, single-number and unshared-line checks.
- Address text agreed on street, city and ZIP on 9/13 retrieved pages (69.2%). A matching number appeared on 6/13 (46.2%). Across all attempted groups these rates are 60% and 40%. These are page overlaps. The 36 discrepancy flags on 11 pages include alternate offices, possible fax lines, extraction mistakes and real discrepancies. There are 58 potential workflow signals, including telephone candidates. No independent reference set was available to measure accuracy.
- The sequential worker took 46.19 seconds total and 2.90 seconds median per job, including failures, excluding discovery and operator review. The original counter recorded 29 HTTP attempts, three HTTP errors including one missing robots file and two blocked jobs. Subsequent counters exclude missing robots files returned as 404 or 410. The separate 6410 Fannin investigation adds one failed robots check. No paid search or LLM requests, zero model tokens and $0 in application API charges. External discovery pricing and a manual timing baseline were unavailable. No productivity or revenue estimate is implied.

### Three account reviews

**Orthopaedic Associates LLP · 0941285928**
At [Houston Heights](https://www.oadoc.com/houston-heights-orthopaedic-surgery-houston-tx/), HTML supports 2600 North Loop West, Suite 100, Houston 77092 and a phone appointment channel. The pilot scored 80/100. The number in CMS appears at other sites. The address awaits approval and telephone attribution is unresolved. In isolated preview, accepting the address moved confidence from 75 to 90 and coverage from 50% to 80%, leaving research required. Explore appointment routing. Who receives a booking request for this particular office?

**CLS Health PLLC · 7214962117**
[The GI office page](https://cls.health/locations/gastroenterology-southeast-houston) contains the 10950 Resource Parkway Suite A address in structured data, the CMS number 346-474-1937, appointment options and coverage guidance. The pilot scored 95/100. Multiple numbers, another address and shared occupancy make automatic phone attribution unsafe. The address remains pending and Census has no usable point. Explore insurance eligibility. How does the team confirm plan coverage before booking?

**Heart Care Center of Northwest Houston PA · 5597736470**
[The Houston location](https://www.theheartcarecenter.com/locations/houston-tx/) supports 13325 Hargrave Road Suite 150, Houston 77070, weekday hours and appointment requests. The pilot scored 100/100, yet the page contained both 281-955-7863 and 281-469-8196. Determine the purpose of each number before approving a branch line. Explore call routing. Which team handles appointment requests submitted online versus by telephone?

All three examples remain research required. The original rule scores are preserved. Following inspection, I capped new multi-number or multi-branch matches at 85, tightened name matching and improved detection of number-sign suites and phone fragments preceding addresses. For example, [GICC](https://giccpa.com/home/contact_us) yielded suite 424 against CMS suite 420. The original match was uncertain. Keep the source and CMS values separate and verify the exact unit. These parser improvements were tested on isolated cases. The recorded pilot was not silently reprocessed.

## Unresolved verification conflicts

**BHS Physicians Network · PAC 7315019593.** The immutable CMS roster comparison found 13 of 13 NPIs in common between 17080 Red Oak Drive (TX770902602HO17080DRXX400) and 1708 Red Oak Drive (TX770902602HO1708XDRXX400). The two IDs differ. Six groups share the former, including anesthesia and imaging organizations. The latter has one group. The ZIP and roster do not establish identity. CMS lists 218-539-2900 at 17080 and 281-539-2900 at 1708. The prior [WellMed observation](https://doctors.wellmedhealthcare.com/locations/details/108130) lists 281-440-6960 for 17080. [TOPS hospital](https://tops-hospital.com/) overlaps the address. The [existing ledger](config/evidence.json) preserves those contradictory checks. I excluded automated retrieval under the [WellMed terms](https://www.wellmedhealthcare.com/terms-of-use/) and [TOPS terms](https://tops-hospital.com/Terms-and-Conditions). Keep 17080 on hold and 1708 unmapped and research required. Obtain a permitted branch-specific source for street digits, suite, outpatient entity and telephone. Require human review before superseding any check.

**Texas Digestive Disease Consultants · 4100 S Shepherd Drive.** CMS has 713-795-4444 and 832-255-5681. [Directory lead](https://doctors.wellmedhealthcare.com/locations/details/107567) and [GI Alliance location](https://gialliance.com/texas-digestive-disease-consultants-houston/) were excluded from automatic retrieval because of source restrictions, including [GI Alliance terms](https://gialliance.com/terms-of-use/). Determine whether one is a central line or an alternate department. Retain both.

**UT Physicians · 6400 Fannin Suite 2850.** CMS lists 713-486-5100 and 713-704-3961. The [surgical clinic lead](https://www.utphysicians.com/clinic/ut-cardiothoracic-and-vascular-surgery-clinic-tmc/) needs a manual service-line check. The collector stopped at robots HTTP 403. Do not infer orthopedic reception from a vascular clinic.

**UT Physicians · 6410 Fannin Suite 500.** CMS lists 713-500-5714, 713-500-6608, 832-325-6516 and 832-325-7111. The [building directory](https://www.utphysicians.com/location/ut-professional-building-tmc/) also returned robots HTTP 403 to the collector. Reconcile the exact department and separate shared scheduling lines. This is one held location across two specialties. CMS multiple-phone flags remain binding under the existing rules even after a single public number is approved.

## Architecture, validation and limits

[Research modules](fieldatlas/research) separate provider discovery, bounded retrieval, structured extraction, entity matching, jobs, review transactions and measurement. [Migration 002](migrations/002.sql) preserves sources, proposed facts and review events separately from verification observations. Jobs use a single loopback worker, atomic claims and an active-site unique index. Review records use immutable triggers, revision checks and the existing scoring transaction. No research action can approve vendor access. The original DuckDB file checksum remained 08c1965e8897ea36938bc7266569f066f0d7b89c7a062cefd5710a0418d3f167.

Manual URLs require no key. [Configuration instructions](README.md) describe the optional Brave and strict JSON model adapters. No credentials were present, so neither paid path was exercised live. Retrieval validates public DNS answers, pins the connection, limits redirects and retries and checks [robots directives](https://www.rfc-editor.org/rfc/rfc9309.html). Site terms still require operator assessment. Cached extraction can last 24 hours. Client-rendered directories, PDFs, protected sources and unrecognized markup leave gaps. No page scripts execute.

**Tests.** 75 pytest cases passed (50 existing and 25 new), plus seven Chrome Playwright tests (six existing and one new). Strict TypeScript and the production Next.js build passed. The original verification command rechecked 36,437 Houston rows. The live smoke check found 16 jobs including the extra held branch, 176 pending proposals, zero live review decisions and zero visit-ready sites. One Starlette TestClient deprecation warning remains.

**Live screenshots.** [Pilot queue](outputs/screenshots/research-pilot.png) · [Comparison](outputs/screenshots/research-cls.png) · [Workflow signal](outputs/screenshots/research-workflow.png) · [BHS investigation](outputs/screenshots/research-bhs.png)

**Isolated test screenshots.** [Start](outputs/screenshots/research-start.png) · [Review](outputs/screenshots/research-review.png) · [Impact preview](outputs/screenshots/research-preview.png) · [Mobile](outputs/screenshots/research-mobile.png). Test decisions exist only in temporary state.

**Recommended next milestone.** Have independent reviewers label branch addresses, suite numbers and business phone roles, then measure extraction precision and recall against that reference. Resolve the four held accounts through documented review and assess whether alternate source licensing is warranted for the remaining twelve address gaps.
