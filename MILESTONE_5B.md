# Milestone 5B · Evidence consolidation and account intelligence

The [existing workspace](README.md) supplied 1,135 proposals from 76 saved discovery sources across 15 group-locations in the December 17, 2026 CMS release. One more site had no proposals. The 176 earlier manual proposals remain in Research. This evaluation used no new searches, ingestion, paid inference or practice outreach.

## Review workload

| Evidence | Proposals | Findings |
| --- | ---: | ---: |
| Address | 299 | 182 |
| Suite | 157 | 109 |
| Telephone | 176 | 118 |
| Website | 11 | 11 |
| Appointment | 77 | 41 |
| Insurance | 16 | 10 |
| Referral | 4 | 3 |
| Recall | 1 | 1 |
| Specialty | 207 | 85 |
| Page title | 66 | 56 |
| Operating name | 84 | 43 |
| Hours | 27 | 22 |
| Affiliation | 10 | 7 |
| **Total** | **1,135** | **688** |

Grouping removed 447 repeat items from the first review pass (39.4%). All 1,135 underlying decisions remain pending. Time savings were not measured. The 382 original conflict flags remain visible across 269 findings. Many discrepancies concern other branches. They do not mean the selected branch is incorrect.

The grouping key includes the CMS location, field, normalized value and applicable context. It keeps suites with their addresses, preserves phone extensions, strips URL tracking while keeping meaningful paths and query parameters, separates appointment channels and retains negative wording. Workflow mentions from unresolved sources remain separated by domain. Original IDs, quotes, methods, decisions, retrieval times, source URLs and matching reasons remain available in the expanded rows and JSON.

Purpose clues include six scheduling numbers and one insurance inquiry number. Five have a CMS business line label and three a shared CMS line label. One has overlapping labels. The other 104 have unknown purpose. A same-page excerpt must contain the number to supply contextual evidence. A scheduling clue from an unrelated office remains in its original context.

## Identity and branch attribution

Five historical records had a confirmed-branch label. The 5A review rule already discounted the Super Doctors profile, leaving four effective pages at four locations. Reassessment now matches eight pages at five locations. [Heart Care Center of Northwest Houston](https://www.theheartcarecenter.com/locations/) adds four pages with title, street, ZIP, Suite 150 and a unique matching CMS number. The new match is provisional. This measures coverage, without a labeled accuracy benchmark.

Directory checks take precedence over known domains. They examine host, title and retrieved destination. The corpus contains 42 directory source records. An unfamiliar listing can still evade the rules. Shared lines alone cannot identify a branch. Only reviewed aliases from practice or location sources within the same CMS organization and release can supplement legal-name matching. Conflicting suites remain unresolved. Multi-office workflow observations are kept at organization scope. Evidence from rejected or flagged sources is retained for review and excluded from hypotheses.

## Three local briefs

These are condensed from [all account briefs](outputs/consolidation/briefs.md). The [structured export](outputs/consolidation/briefs.json) includes source and proposal IDs. The reports are generated locally with `make consolidate` and excluded from Git. CMS references use the [saved national file](https://data.cms.gov/provider-data/sites/default/files/resources/52c3f098d7e56028a298fd297cb0b38d_1796422519/DAC_NationalDownloadableFile.csv) and the group-location identifiers in that export.

### Mark Provenzano MD PA · 41 proposals → 26 findings

CMS lists five orthopedic clinicians out of five at this location. Existing verification supports [950 Campbell Road and 713-464-0077](https://www.orthopedicsports.com/). A pending [health-system appointment mention](https://oakbendmedcenter.org/doctors/provenzano-mark-p-md/) suggests asking a scheduling manager about callbacks and [Akomi Patient calls](https://www.akomi.com/product/calls). The cue is organization-wide and may concern imaging. Four findings carry discrepancies. The saved action is remote qualification first, with outpatient status and vendor access still to check before visiting.

1. How are appointment requests assigned and followed up?
2. Where do unanswered calls go during peak hours?
3. Which decisions are made locally and which are centralized?

### CLS Health · 90 proposals → 54 findings

CMS lists two gastroenterology clinicians out of three at 10950 Resource Parkway, Suite A. No business facts have been independently verified in the workspace. The saved [location page](https://cls.health/locations/gastroenterology-southeast-houston) mentions booking and coverage verification. Treat both as organization-level hypotheses for a scheduling manager. Consider [Patient calls](https://www.akomi.com/product/calls) and [Insurance and prior authorization](https://www.akomi.com/product/insurance) only if discovery confirms a need. Review the 21 discrepancies and confirm location and phone before calling.

1. How are appointment requests assigned and followed up?
2. When does the team verify coverage and handle exceptions?
3. Which decisions are made locally and which are centralized?

### BHS Physicians Network · 75 proposals → 39 findings

CMS lists eight orthopedic clinicians out of 13. [WellMed](https://doctors.wellmedhealthcare.com/locations/details/108130) supports 17080 Red Oak Drive, but its 281-440-6960 conflicts with the CMS value 218-539-2900. A [hospital listing](https://tops-hospital.com/) leaves outpatient identity uncertain. Keep HOLD and reconcile the number before outreach. The brief defers product fit and suggests a practice administrator for later identity checks. Eighteen findings carry discrepancies.

1. How is this office identified in the scheduling system?
2. Which decisions are made locally and which are centralized?
3. Which handoff takes the most staff time?

## Reasoning and safeguards

The Account brief and Consolidated findings sections use the existing account drawer. The default renderer uses current verification history for facts. It uses appropriately scoped evidence to suggest questions, buyer roles and potential [calls](https://www.akomi.com/product/calls), [insurance](https://www.akomi.com/product/insurance), [referral](https://www.akomi.com/product/referrals) or [recall](https://www.akomi.com/product/back) workflows. Only four of these 15 locations have eligible opportunities. The others defer product fit. No account brief writes to verification, research review or scoring tables.

Settings → Integrations supports one optional reasoning provider. Save an OpenAI key in the separate macOS Keychain service or set `OPENAI_API_KEY` in the API environment. An environment value takes precedence. Key presence does not establish provider validity. Saving, viewing and changing model selection never call the provider. To set an environment key without printing it in zsh, use the following commands.

```zsh
read -rs 'OPENAI_API_KEY?OpenAI key: '
export OPENAI_API_KEY
FIELDATLAS_ALLOW_PAID_OPENAI=0 make dev
```

Stop with Ctrl+C. Use `unset OPENAI_API_KEY` to clear the shell variable or remove the local Keychain entry in Settings. Only after separate spending authorization, starting with `FIELDATLAS_ALLOW_PAID_OPENAI=1 make dev` makes the paid control available. Each request also requires a positive account-specific confirmation, a matching model snapshot and current evidence digest. No inference is triggered by starting the app.

The [Responses API](https://developers.openai.com/api/docs/quickstart) uses [strict structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs) with storage disabled. Only public specialty, clinician counts and consolidated workflow categories with scope and supporting URL counts are sent alongside fixed instructions and question options. No practice names, patient details, contact values, quotes, links, reviewer notes, review decisions or account IDs are sent. The model selects a supported primary workflow and two other questions. Local code maps those choices to a cited brief. It cannot write new factual prose. Unsupported selections, refusals and malformed output retain the local brief.

The cache key includes a local evidence digest, prompt version, provider and pinned model. SQLite reserves one request at a time per key. There are no automatic retries. Unknown costs remain visible for interrupted calls. Estimated standard USD per million input, cached input and output tokens follow the model pages for [GPT-5.4 mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini) (0.75, 0.075, 4.50) and [GPT-5.4](https://developers.openai.com/api/docs/models/gpt-5.4) (2.50, 0.25, 15). These estimates exclude special billing arrangements. Live inference, actual provider charges and model quality remain untested.

## Reproduction and checks

With local services stopped and existing Python and web dependencies installed, run the following commands from the repository root. No provider credentials are required. The browser suite uses isolated fixtures.

```sh
FIELDATLAS_TAVILY_LIVE=0 .venv/bin/python -m pytest -q tests/test_briefing.py tests/test_discovery.py tests/test_research.py
make consolidate
FIELDATLAS_TAVILY_LIVE=0 FIELDATLAS_ALLOW_PAID_OPENAI=0 make test
NEXT_TELEMETRY_DISABLED=1 FIELDATLAS_ALLOW_PAID_OPENAI=0 make test-e2e
NEXT_TELEMETRY_DISABLED=1 make build
```

The full run passed 119 Python tests with one opt-in Tavily check skipped, all eight Playwright tests, strict TypeScript and the Next.js production build. Starlette emitted a test-client deprecation warning. All 15 proxied account responses matched their exported evidence digests. Each discovery proposal appeared exactly once. All citation keys resolved to local records with source URLs. No external source was re-fetched. Pre-upgrade and post-upgrade checksums matched for proposals and for the location, specialty, readiness, coverage and confidence projection. The production reasoning ledger remained empty.
