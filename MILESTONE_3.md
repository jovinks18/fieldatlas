# Fieldatlas · Houston workspace delivery

The [runbook](README.md) starts the app. The [plan](IMPLEMENTATION_PLAN.md) records the pre-implementation review. Results below are measured on the December 17, 2026 CMS release. Generated reports, screenshots and databases remain local.

## Data and application boundaries

- The existing ingestion, SQL and scoring modules produce the source of record in DuckDB. Startup opens it read-only, reads the current release and latest run per specialty, checks eligibility and fit against the engine and closes it. The existing snapshot has 2,467 group-locations, 1,082 organizations, 7,401 evaluations, 119 eligible locations across 47 organizations and 131 briefs. A location key combines the full group PAC ID and CMS address ID. Preserve both as text.
- [Geocoding](fieldatlas/geocode.py) prioritizes 89 eligible building addresses out of 1,172 distinct usable addresses. Census Public_AR_Current batches contain up to 500 addresses. Results are cached by benchmark and normalized street, city, state and ZIP in data/geocodes.sqlite. Failure retries are bounded to three attempts per run. Terminal results, including ties and misses, stay cached. Original suites and site keys remain separate. Hashed provider responses live under data/geocoder_raw. Repeating the completed run needed no requests.
- [Workspace](fieldatlas/workspace/state.py) rebuilds a replaceable SQLite search index and query tables from the analytics and local records. [Migration 001](migrations/001.sql) separates lists, membership, observations, audit and derived tables in data/workspace.sqlite with WAL. Local observations are scoped to the release and location. Saving verifies the last revision, applies explicit supersession, recalculates affected specialties with the original engine and commits before/after scores and the audit event atomically. Triggers reject updates and deletes on observations and audit. Protect the local file and back it up with the app stopped. Browser storage holds sidebar and column preferences.
- [FastAPI](fieldatlas/workspace/api.py) validates input and uses [parameterized SQL](fieldatlas/workspace/queries.py) with allowlisted sorts. [Next.js](web/app/page.tsx) proxies same-origin requests to loopback. Strict TypeScript, Tailwind, native dialogs, TanStack Query and Table, Geist and Lucide support the interface. [MapLibre](web/app/Map.tsx) loads client-side. Nearby markers group at a real member coordinate and expose individual members. Missing tiles or geocodes leave list access intact.

## Coverage and verification

| Population | Total | Matched | Ambiguous | Unmatched | Invalid | Provider error |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| All | 2,467 | 2,157 (87.4%) | 5 | 236 | 69 | 0 |
| Eligible | 119 | 105 (88.2%) | 0 | 14 | 0 | 0 |

[Coverage](outputs/geocoding/coverage.md) and [per-location provenance](outputs/geocoding/locations.csv) include unresolved sites. The default orthopedic view maps 29 of 35. Census street estimates do not establish suite occupancy, vendor access or operating status. Of 119 eligible sites, 111 need research, four require a call, four are on hold and zero are visit-ready. BHS Physicians Network at 17080 Red Oak Dr remains on hold. No practices were contacted.

## API inventory

All paths below use `/api/v1`. [OpenAPI JSON](http://127.0.0.1:8000/openapi.json) and [interactive docs](http://127.0.0.1:8000/docs) are available while the API runs.

| Methods | Paths |
| --- | --- |
| GET | `/health`, `/summary`, `/accounts`, `/verification`, `/map`, `/export.csv` |
| GET | `/accounts/{sid}`, `/accounts/{sid}/brief`, `/accounts/{sid}/scores`, `/accounts/{sid}/evidence`, `/organizations/{org}` |
| POST | `/accounts/{sid}/evidence/preview`, `/accounts/{sid}/evidence` |
| GET | `/scenarios`, `/scenarios/compare` |
| GET, POST | `/lists` |
| PATCH, DELETE | `/lists/{lid}` with `confirm=true` required to delete |
| POST | `/lists/{lid}/accounts` |
| DELETE | `/lists/{lid}/accounts/{sid}` |

Use `specialty=orthopedic|cardiology|gastroenterology|all`, `scope=eligible|all`, `view=locations|organizations`, prefix search `q`, `readiness`, `org`, `site`, `list_id`, `mapped`, `bbox=west,south,east,north` and min_/max_ bounds for fit, confidence, coverage and observed. Use sort, direction, limit (1–5000) and offset for pages. Map and CSV return the full filtered set. Combined specialties choose the best matching eligible evaluation per location before queue filtering. Organization view takes one representative site per group. Strategy compares one specialty at a time with left and right set to baseline, fit, focused or expansion.

## Checks and performance

All 33 prior and 17 new pytest cases passed in 2.20 s. Starlette warns about future TestClient support for httpx. All six Playwright tests passed in 41.1 s against the real snapshot with temporary workflow state. Source verification checked 36,437 Houston rows. All eight original output checksums matched. Browser timing on a warmed development server was 1.035 s to the list and 2.390 s to visible interactive markers, excluding complete tile rendering.

FastAPI TestClient with fresh temporary state took 563 ms to start. After one warmup, 20 sequential requests per endpoint yielded these in-process times, including serialization and excluding browser/network overhead.

| Request | Median ms | p95 ms |
| --- | ---: | ---: |
| Default accounts | 2.82 | 4.39 |
| Accounts, all candidates, first 50 | 32.71 | 52.44 |
| Default map | 2.56 | 3.46 |
| UT Physicians detail | 3.36 | 4.12 |
| Scenario comparison | 2.62 | 6.79 |
| All specialties and candidates on map, 1,323,475 bytes | 48.22 | 72.12 |

## Browser captures

| Page | 1440 × 900 | 1280 × 800 | 1024 × 768 | 390 × 844 |
| --- | --- | --- | --- | --- |
| territory | [1440](outputs/screenshots/territory.png) | [1280](outputs/screenshots/territory-1280.png) | [1024](outputs/screenshots/territory-1024.png) | [390](outputs/screenshots/territory-390.png) |
| accounts | [1440](outputs/screenshots/accounts.png) | [1280](outputs/screenshots/accounts-1280.png) | [1024](outputs/screenshots/accounts-1024.png) | [390](outputs/screenshots/accounts-390.png) |
| verification | [1440](outputs/screenshots/verification.png) | [1280](outputs/screenshots/verification-1280.png) | [1024](outputs/screenshots/verification-1024.png) | [390](outputs/screenshots/verification-390.png) |
| strategy | [1440](outputs/screenshots/strategy.png) | [1280](outputs/screenshots/strategy-1280.png) | [1024](outputs/screenshots/strategy-1024.png) | [390](outputs/screenshots/strategy-390.png) |
| saved-lists | [1440](outputs/screenshots/saved-lists.png) | [1280](outputs/screenshots/saved-lists-1280.png) | [1024](outputs/screenshots/saved-lists-1024.png) | [390](outputs/screenshots/saved-lists-390.png) |

[Account detail](outputs/screenshots/account-detail.png) · [Verification form](outputs/screenshots/record-evidence.png) · [Isolated list detail](outputs/screenshots/list-detail.png) · [Mobile map](outputs/screenshots/mobile-map.png)

## Operating limits and next milestone

Single trusted local operator and one API process. Restart after refreshing inputs. Cache entries have no automatic expiration. Specialty-specific eligibility depends on observed Medicare records. The map cannot resolve unit-level accuracy. Wide tables scroll horizontally. Filtering and map rendering are sized for Houston. A release change may change site keys and requires checking saved memberships and evidence again. Re-run snapshot-specific browser expectations against the retained release.

Recommended next milestone is a supervised data-quality pilot. Investigate the 14 unmapped eligible sites and four conflicts, measure evidence age and resolution rates, and review account identity across releases before expanding coverage.
