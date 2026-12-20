# Fieldatlas 5A live validation · December 19, 2026 Pacific

**Fieldatlas accessed Tavily directly and discovered the target branch. Portfolio coverage is still too uneven for unattended qualification.** The backend authenticated with macOS Keychain, ran the searches, fetched public pages, persisted proposals and reopened them in the UI. No manually supplied URL, Codex search, MCP connection or outside enrichment was used.

[Live query, source and proposal traces](outputs/discovery/live/traces.json) · [15-account report](outputs/discovery/report.json) · [Original pilot output](outputs/discovery/live/pilot-as-run.json) · [Ranking retest](outputs/discovery/live/ranking-regression.json)

## Spending and evidence

The backend returned CONNECTED and 1,000 plan credits at startup. All 59 basic searches returned individual one-credit receipts with distinct request IDs. The usage endpoint still reported zero aggregate usage and zero pay-as-you-go usage on recheck. That discrepancy is unresolved. The local estimate uses the lower of the provider allowance and the allowance after local reservations. The final UI showed 941 estimated remaining and one of 60 local credits available. The estimated price equivalent is $0.472. Actual billing remains unverified. No overages were enabled.

| Run | Credits | Pages | Pending proposals | Signal rows | Conflict flags | Worker seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Orthopaedic Associates original | 4 | 4 | 49 | 25 | 12 | 21.5 |
| Orthopaedic Associates retest | 4 | 6 | 53 | 12 | 3 | 28.1 |
| Blind pilot | 45 | 55 | 904 | 196 | 334 | 279.6 |
| Two follow-up tests | 6 | 11 | 129 | 41 | 33 | 34.2 |
| Total | 59 | 76 | 1,135 | 274 | 382 | 363.3 |

Page totals count successful research source records across jobs, including repeats. A separate diagnostic re-ranked retained Tavily results and fetched one additional page without a new search or a production write. Proposal and signal counts include repeated text and conflicting directory entries. All 1,135 new proposals remain pending alongside 176 unchanged prior proposals. No one was contacted, no form was submitted and no decision was recorded.

## Orthopaedic Associates LLP

The target was CMS site 0941285928-TX770928915HO2600XWXXX401, the Houston Heights branch assessed in Milestone 4. The Katy branch had a pre-existing verified source, so it was excluded. Both Standard jobs used all objectives, four basic requests, six maximum pages and refresh enabled. Neither had an accepted domain or seed for the selected branch. A prior failed URL initially carried a ranking penalty on refresh. That bug was removed. Historical URLs were never supplied to Tavily.

The following are the actual queries, each used on both runs. Each domain list shows distinct hosts retained after URL and privacy checks. Filtered positions cannot be reconstructed. In the retest the first query was unrestricted apart from publisher exclusions. Only after fresh retrieval did the engine restrict later searches to oadoc.com.

| Search | Initial retained domains | Retest retained domains |
| --- | --- | --- |
| `"ORTHOPAEDIC ASSOCIATES" HOUSTON TX orthopedics official website` | instagram.com, facebook.com, oadoc.com | instagram.com, facebook.com, oadoc.com |
| `"ORTHOPAEDIC ASSOCIATES" "2600 N LOOP W" Suite 100 HOUSTON TX 77092` | oadoc.com, facebook.com, usearch.com, vitals.com | oadoc.com |
| `"ORTHOPAEDIC ASSOCIATES" 2600 N LOOP W 7136506900 appointments contact` | facebook.com, usearch.com, orthoassociates.net, oaidocs.com, orthoassociates.com | oadoc.com |
| `"ORTHOPAEDIC ASSOCIATES" HOUSTON TX orthopedics referral form refer a patient` | txortho.com, txosa.com, scribd.com, texaschildrens.org | oadoc.com |

The first run found the [homepage](https://www.oadoc.com/) at rank 5. A generic name and abbreviated domain left it below the official threshold. The slashless Contact URL returned 404 and a directory failed the robots redirect check. The engine retrieved namesakes in Maine and Florida plus an unrelated referral form. Their observations remain in the original job for audit. Do not attribute them to Houston.

The retest retrieved the homepage, [practice information](https://www.oadoc.com/orthopaedic-associates-llp-orthopaedic-surgery-houston-tx/), [About](https://www.oadoc.com/about-us-orthopaedic-surgery-houston-tx/), [team](https://www.oadoc.com/meet-our-team-orthopaedic-surgery-houston-tx/), [patient information](https://www.oadoc.com/patient-info-orthopaedic-surgery-houston-tx/) and an unrelated medication page on the same host. The last page should be disregarded. A subsequent fix excludes script/config paths and boosts actual title and path intent over footer mentions.

| Objective | Finding |
| --- | --- |
| Website | oadoc.com matched the independent Milestone 4 domain. The homepage title, exact branch and appointment invitation supported identification. |
| Branch and address | The page listed 2600 N Loop West, Suite 100, Houston, TX 77092. Street, suite and ZIP agreed with CMS. This was a branch match on a multi-office page. The dedicated branch URL was not rediscovered. |
| Telephone | The automated job left the number unresolved. The ranking regression used only the four saved retest response sets, checked their ranks and URLs against the job and fetched the newly preferred [contact page](https://www.oadoc.com/contact-orthopaedic-surgery-houston-tx/) through Fieldatlas. It matched (713) 650-6900 and Suite 100. Shared CMS phone and multiple locations prevent direct-line attribution. |
| Appointment channels | The homepage offered an appointment request. The corrected contact result offered phone and online requests. No submission or booking was attempted. |
| Referrals | No supported branch instructions. The original third-party referral form belongs to another organization. |
| Insurance | No attributable process or payer evidence. The Standard budget ended after the referral query, before a dedicated insurance search. |
| Workflow opportunity | Investigate how staff route phone and online requests among branches and prevent duplicate follow-up. The retest produced nine appointment and three call signals. These repeated cues do not establish demand. |

## Blind 15-organization pilot

The existing cohort selector chose five organizations per specialty. Seven were absent from the prior 15-organization manual pilot, and eight selected sites were new to that pilot. The application used three basic credits per location in Standard mode, bypassed previous sources and caches, and compared references after discovery. The pilot took 279.7 seconds wall time, with a median of 18.3 seconds per location. There were 221 retained results across 55 domains, 87 attempted pages and 55 successful retrievals.

**Domain** describes the result of the original pilot. A reference match means a returned domain matched a prior manual source for that organization. It does not certify site ownership. **Branch** reflects the current authority safeguard. Probable includes directory evidence and never implies approval. Counts are from the original pilot, excluding follow-ups. All rows are partial except the failed Memorial Hermann job.

| Organization | Discovered website or lead | Official domain assessment | Branch | Pages | Proposals | Signals | Credits | Seconds | Remaining issue |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| BHS Physicians Network | opennpi.com | Directory only | Unresolved | 4 | 75 | 10 | 3 | 16.0 | Red Oak address ambiguity and prior phone hold |
| OrthoLoneStar | ortholonestar.com | Candidate, prior Fondren domain missed | Conflict | 2 | 34 | 3 | 3 | 17.9 | Official pages returned 403, conflicting suites |
| UT Physicians | utphysicians.com | Reference hit | Conflict | 1 | 23 | 0 | 3 | 8.3 | Robots blocked official retrieval, reference was another branch |
| Mark Provenzano MD | oakbendmedcenter.org | Health system | Matched | 3 | 41 | 12 | 3 | 22.3 | Affiliation does not establish ownership |
| Southwest Orthopedic Group | mysurgeon.com | Reference hit | Probable | 5 | 79 | 20 | 3 | 18.3 | Directory misclassified as hospital, corrected |
| Texas Digestive Disease Consultants | tddctx.com | Unconfirmed in pilot | Probable | 4 | 48 | 17 | 3 | 22.9 | Acronym missed, see retest |
| Houston Regional Gastroenterology Institute | hrgastro.com | Reference hit | Unresolved | 3 | 39 | 1 | 3 | 11.8 | Reference returned but not selected, directory conflicts |
| TMH Physician Associates | opennpi.com | Directory only | Conflict | 6 | 105 | 21 | 3 | 21.3 | Many unrelated clinicians and suites |
| Memorial Hermann Medical Group | memorialhermann.org | Unconfirmed | None | 0 | 0 | 0 | 3 | 7.8 | Robots redirect, unsupported content and 403 |
| CLS Health | cls.health | Reference hit and official candidate | Matched | 5 | 90 | 41 | 3 | 19.0 | Multiple phone numbers and secondary pages |
| HBH SECVA Cardiology Associates | southeastcardio.com | Reference hit | Conflict | 6 | 106 | 10 | 3 | 25.8 | Brand differs, ambiguous offices |
| Baylor College of Medicine | bcm.edu | Reference hit | Unresolved | 4 | 78 | 27 | 3 | 12.8 | Directory sources outranked official pages |
| Houston Cardiovascular Associates | houstoncardiovascular.com | Candidate | Conflict | 2 | 32 | 7 | 3 | 31.2 | 403 and robots restrictions |
| Specialty Associates of West Houston | npino.com | Directory only | Probable | 5 | 104 | 10 | 3 | 14.2 | Shared building and directory duplication |
| Heart Care Center of Northwest Houston | theheartcarecenter.com | Reference hit | Probable | 5 | 50 | 17 | 3 | 29.9 | Generic brand, official status unresolved |

### Comparison and failure analysis

The [Milestone 4 pilot](MILESTONE_4.md) started with 15 human-selected URLs. It retrieved 13 pages, generated 176 proposals, 58 signals and 36 flags, with six preliminary branch matches in 46.2 worker seconds. That excludes human sourcing time. The new 15-account run retrieved more pages and produced many more conflicts. The older branch test did not require the new authority gate. Different cohorts, budgets and methods preclude a direct accuracy or productivity claim.

Seven of eight overlapping organizations returned a historical domain. Only CLS Health returned the exact prior source URL after stripping trailing slashes. The original classifier nominated three official domains, but only CLS Health reached a retained official website proposal. There are too few independent labels for an accuracy estimate. Among 32 failed page attempts, 12 returned 403, 15 failed robots checks, and one each encountered an empty page, 202, restricted content, unsupported content or a duplicate redirect. No restriction was bypassed.

The original summary counted every job containing an error as failed. The corrected summary separates 14 partial jobs and one failure. The original three branch confirmations included a professional profile misread as a hospital. Two remain after correcting authority. All original source rows and decisions were preserved. The UI counts jobs with issues separately from proposals.

### Targeted retests outside the pilot

- Texas Digestive Disease Consultants now requires matching initials in both title and regional hostname alongside the expanded name. [The Houston page](https://tddctx.com/texas-digestive-disease-consultants-houston-tx) matched 4100 S Shepherd Dr. Six pages, 52 proposals, 21 signal rows, three credits, 21.3 seconds. Telephone, insurance and referral questions remain.
- Southwest Orthopedic Group now treats the Super Doctors clinic profile as a professional directory. Five pages, 77 proposals, 20 signal rows, three credits, 12.9 seconds. No confirmed branch. Both new and historical directory observations are prevented from becoming score-bearing checks.

## Browser and regression checks

Live Playwright used the local application. It checked Settings, selected the real account, submitted Standard research, observed polling, checked source link targets against the API, inspected pending excerpts and reloaded the job. The persisted count matched the backend with 18 candidates and 53 proposals. No review was submitted. Two follow-ups were enqueued through the application API and viewed in the browser. The final usage check ran via Settings.

[Connection](outputs/discovery/live/01-connection.png) · [Selection](outputs/discovery/live/02-selection.png) · [Configuration](outputs/discovery/live/retest/03-standard.png) · [Progress](outputs/discovery/live/retest/04-progress.png) · [Queries](outputs/discovery/live/retest/06-queries.png) · [Website](outputs/discovery/live/retest/07-website.png) · [Evidence](outputs/discovery/live/retest/08-evidence.png) · [Refresh](outputs/discovery/live/retest/09-reloaded.png) · [Batch](outputs/discovery/live/11-pilot.png) · [Retest](outputs/discovery/live/12-followup.png) · [Final balance](outputs/discovery/live/14-balance.png) · [Receipts](outputs/discovery/live/15-usage.png)

107 ordinary Python tests passed. The opt-in live validation passed separately. Eight isolated Playwright regressions passed. SQLite integrity and foreign keys passed. The original proposal digest and analytical DuckDB digest matched the pre-run values. The Starlette TestClient deprecation warning remains. This report records Milestone 5A only.
