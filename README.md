# Fieldatlas · Healthcare market and territory intelligence

## Milestone 8C · Commercial performance

[GTM → Performance](http://127.0.0.1:3000/?page=performance) · [Metric definitions, setup and limitations](MILESTONE_8C.md)

Founder metrics, pipeline exceptions and partner results from synced CRM records. It shows a setup guide until a CRM is connected.

## Milestone 8A · Custom CRM

[Settings → Integrations → Custom CRM](http://127.0.0.1:3000/?page=settings&integration=crm) · [Read-only integration contract and validation checklist](MILESTONE_8A.md)

The connector starts disconnected. Akomi’s API contract and credentials are still required for live validation. Existing CMS workflows run without them.

## Milestone 6 · Territory allocation and field planning

[Expansion Planner](http://127.0.0.1:3000/?page=explorer&planner=1) · [My Day](http://127.0.0.1:3000/?page=day) · [Validation and limitations](MILESTONE_6.md)

This workspace already has the M5C catalog, road graph and geocodes. Start the app with `FIELDATLAS_ALLOW_PAID_OPENAI=0 make dev`. On another machine follow the M5C setup below. Expansion uses that index directly. Routing additionally needs a local [Valhalla](https://valhalla.github.io/valhalla/bindings/python/) graph. These optional commands reproduce the installed coverage with Python 3.12 and a supported pyvalhalla wheel. Run them from the repository root while services are stopped. Reuse existing extracts whenever available. The Seattle URL rolls forward and old Texas snapshots may expire.

```sh
make roads-setup
mkdir -p data/roads
curl -fLsS -o data/roads/texas.osm.pbf https://download.geofabrik.de/north-america/us/texas/texas-261220.osm.pbf
curl -fLsS -o data/roads/seattle.osm.pbf https://download.bbbike.org/osm/bbbike/Seattle/Seattle.osm.pbf
shasum -a 256 data/roads/*.osm.pbf
make roads
FIELDATLAS_ALLOW_PAID_OPENAI=0 make dev
```

Budget at least 10 GB of free build space for these two extracts. The completed tiles occupy about 1.8 GiB here. To cover another market supply a properly merged OSM PBF covering the full drive in `data/roads` and run `make roads`. All files ending in `.osm.pbf` in that folder are included. Avoid overlapping extracts. Each new graph version has its own tile directory and cache namespace. The graph, sources, Python environment and cached matrices stay under ignored `data/`. Local cache entries include calculated geometry. Use public or business endpoints if the machine is shared.

1. Open **Market Explorer → Expansion Planner**. Edit existing markets, minimum sites and organizations, specialties, states and strategy. Expand overlap and Houston scope for the exclusions. Use a row arrow to open Territory.
2. Select practices from Territory, Accounts or a saved list and choose **Add to My Day**. Selection persists in this browser. If needed, geocode explicitly in Territory. Unmapped and excluded offices cannot be routed.
3. Choose start and end practices or coordinates in latitude, longitude order. Enter same-day local hours, optional fixed breaks, service durations, the stop limit and any windows. Simulate first. A confirmed itinerary requires every location to be Visit ready, explicit attestation and every window. Plans never update readiness, book appointments or send messages.
4. Click a numbered pin to focus a stop or a practice name for its brief. External directions send the leg endpoints to Google Maps only when opened. The existing OpenFreeMap basemap uses network access. Routing makes no external API calls.

Use cached eligible, mapped sites in postal Houston and the Austin and Seattle city areas for the benchmark. It needs at least nine distinct coordinates per market. Replay the saved run before generating a new one if your cache has changed. Replay requires only the app environment and the JSON file.

```sh
make route-benchmark
.venv/bin/python -m fieldatlas.planning.benchmark --replay outputs/planning/benchmark.json
.venv/bin/python -m pytest -q tests/test_planning.py tests/test_markets.py
(cd web && npm test -- -g "expansion allocation|my day from accounts")
FIELDATLAS_TAVILY_LIVE=0 FIELDATLAS_ALLOW_PAID_OPENAI=0 FIELDATLAS_NO_KEYCHAIN=1 make test
NEXT_TELEMETRY_DISABLED=1 FIELDATLAS_ALLOW_PAID_OPENAI=0 FIELDATLAS_TAVILY_LIVE=0 make test-e2e
NEXT_TELEMETRY_DISABLED=1 make build
```

Stop the development server before running browser tests or building. Test servers isolate the review database. Road-specific integration checks require the local graph covering Houston.

## Milestone 5C · Nationwide Market Explorer

[Validation, rankings and methodology](MILESTONE_5C.md) · [Open Market Explorer](http://127.0.0.1:3000/) · [Original Houston territory](http://127.0.0.1:3000/?page=territory&market=postal%3ATX%3AHOUSTON&specialty=orthopedic)

The current workspace already has its national index. Start with `make dev`. To upgrade another 5B workspace, stop local services, back up the workspace and geocoding SQLite files and use the existing national CMS release and three scoring runs. Python 3.11, the existing Node environment and Chrome are used as in Milestone 3.

```sh
cd /Users/jovin/Desktop/fieldatlas
make setup
make web-setup
make markets
make market-report
FIELDATLAS_ALLOW_PAID_OPENAI=0 make dev
```

`make markets` downloads missing, checksum-pinned public geographic files into `data/geography` and builds one `data/national.duckdb`. No CMS refresh is necessary. The first build needs network access for missing crosswalks and enough temporary space for staging. For an offline rebuild, retain all four geography files. Use `make market-scores` to recompute market factors after changing the peer prior in [config/markets.toml](config/markets.toml). Weight-only changes take effect on restart. Use `make market-report` with services stopped to reproduce the [local results](outputs/markets/report.md).

1. Use **Search markets** or click a state on the US map. Choose a geographic level and a specialty. The star saves a market in this browser. Recent markets and the selected location persist locally.
2. **Compare** uses the same specialty, scenario and geography for both sides. **Open territory** prepares the detailed practice cache. The original Houston view is the CMS postal city. City areas are ZIP-based approximations.
3. Select up to 100 sites in Territory and confirm **Geocode selected** to send public business addresses to Census. Cached buildings are reused. A new market starts in list view until coordinates exist. Research and paid reasoning have their own independent controls.

## Milestone 5B · Consolidated evidence and account briefs

[Results, example briefs and operating guide](MILESTONE_5B.md) · [Accounts](http://127.0.0.1:3000/?page=accounts) · [Integrations](http://127.0.0.1:3000/?page=settings)

Use the existing 5A workspace with services stopped. Back up the SQLite state before the first run. The upgrade adds local settings and a reasoning ledger. The following commands use existing data and require no provider key.

```sh
cd /Users/jovin/Desktop/fieldatlas
sqlite3 -readonly data/workspace.sqlite ".backup data/workspace-$(date +%Y%m%d-%H%M%S).sqlite"
make consolidate
FIELDATLAS_ALLOW_PAID_OPENAI=0 make dev
```

Open a location in Accounts. Expand **Consolidated findings** to inspect proposal values, source links, branch reasoning and disagreements. Use **Research** for individual decisions. The local report writes `outputs/consolidation/briefs.md` and `briefs.json`. It excludes legacy manual research jobs. The historical setup and live search instructions below are unnecessary for this upgrade.

## Milestone 5A · Integrations and automatic website discovery

[Live validation](MILESTONE_5A_LIVE.md) · [Original delivery report](MILESTONE_5A.md) · [Implementation plan](MILESTONE_5A_PLAN.md) · [Settings](http://127.0.0.1:3000/?page=settings)

Use Python 3.11, Node and Chrome as described below. The existing workspace already has its CMS data. For an empty checkout, follow the data setup under Milestone 3 first, including intelligence and geocoding. Stop local services with Ctrl+C before upgrading, building, running browser tests or using a maintenance command. Keep a backup of data/workspace.sqlite with the services stopped. Schema upgrades apply on opening the workspace.

```sh
cd /Users/jovin/Desktop/fieldatlas
make setup
make web-setup
make integrations
make dev
```

1. Obtain a key in the [Tavily dashboard](https://app.tavily.com/). For best cost control use a dedicated key, set a provider limit and leave overages off. Keep the key out of chat, source files, terminal arguments, browser storage and NEXT_PUBLIC variables.
2. In **Settings → Integrations**, select **Connect Tavily** on Macs with Keychain access and save the key. The backend checks the environment first. If Keychain is unavailable, use the zsh commands below instead. The example environment file documents the names. Fieldatlas does not read it automatically.
3. Select **Test connection**. This checks [usage](https://docs.tavily.com/documentation/api-reference/endpoint/usage) with zero estimated search credits. Discovery requires an enabled, validated connection and a positive allowance checked within 24 hours. Retest when it expires. Unknown allowance blocks search.
4. Save your budget and depth in Settings. Limits include retries. Start with Quick for one account. In Accounts or Territory select locations, choose **Research accounts**, select Tavily, objectives and the per-location limit. Check the maximum cost, authorize and start. No URLs are needed. Manual URLs remain available without a provider.
5. Reopen **Research** for job progress, search history, provider rank, site scores, source links and excerpts. Account details also show discovery history. Flag or reject incorrect sources. Preview individual decisions before confirming. Only eligible checks affect intelligence. Use **New search** and **Refresh sources** when fresh results are needed.
6. **Emergency stop** cancels pending discovery and blocks new requests. An in-flight operation can finish. **Disable** retains credentials. **Remove key** deletes the Keychain entry. For an environment key stop services, run `unset TAVILY_API_KEY`, remove any shell startup export and restart. Revoke compromised keys in Tavily.

Alternative setup in zsh with input hidden, in the same terminal as the API process

```zsh
read -rs 'TAVILY_API_KEY?Tavily API key: '
export TAVILY_API_KEY
make tavily-check
make dev
```

### Optional blind evaluation and diagnostics

Stop the app first. The following status and report commands perform no searches. The last two explicitly call the usage endpoint when a credential is present.

```sh
make integrations
make provider-usage
make discovery-report
make tavily-check
make test-tavily-live
```

**Only run the following pilot with permission to spend up to 60 basic search credits** plus one usage check. Maximum pay-as-you-go equivalent is $0.48 at [documented pricing](https://docs.tavily.com/documentation/api-credits). The command considers plan allowance only. It selects 15 distinct organizations across three specialties and refuses a second blind batch for this snapshot. Check local budgets and current site permissions first.

```sh
make discovery-pilot
make discovery-report
make provider-usage
make dev
```

To reduce the pilot ceiling on an untested release, use `make discovery-pilot PILOT_CREDITS_PER_SITE=3` for up to 45 credits. The variable accepts 1–4. The blind pilot bypasses both search and page caches. Fieldatlas uses the lower of the provider balance and the monthly allowance after local reservations, which can be conservative across key changes.

The [local report](outputs/discovery/report.json) separates unexecuted plans, historical manual pages and live traces. With no key, skip the pilot. For 401 check the credential source and rotate the key. For 429 wait for the cooldown and retest. For 432/433 check plan and key limits. For timeouts or partial results inspect prior queries and usage before retrying. A blocked page stays unresolved. Never bypass access restrictions. Keep one API process running at a time. Interrupted active jobs preserve partial results and require an explicit new search. Queued jobs on the same release resume at startup.

### Engineering checks

```sh
make test
make test-e2e
make build
```

The browser suite uses a temporary SQLite workspace and a cached public-page fixture. Ordinary tests do not spend Tavily credits. The build runs strict TypeScript checks and production compilation. To add a search provider, implement SearchProvider in fieldatlas/integrations/base.py, translate its contracts in a dedicated adapter, register it with versioned pricing and add credential isolation, settings, ledger routing and contract tests before exposing it. Reuse the discovery worker and human review path.

## Milestone 4 · Account research and territory quality

[Delivery report](MILESTONE_4.md) · [Implementation plan](MILESTONE_4_PLAN.md) · [Research source manifest](config/research_sources.json)

This local checkout contains the scored release, geocode cache and live pending research. Open [Fieldatlas](http://127.0.0.1:3000) after `make dev`. If upgrading an older checkout, stop the services and run `make setup` and `make web-setup` first. On a fresh checkout follow Milestone 3 through `make geocode` below, then run the commands here. Use a single local API process and stop it before running the maintenance commands. The operational SQLite migration runs automatically. Use a backup of data/workspace.sqlite made with services stopped if you need to restore the original state.

```sh
make research-baseline
make geocode-recover
make research-pilot
make research-report
make test
make test-e2e
make build
make dev
```

The baseline command writes a first-measurement JSON per CMS hash in outputs/research and refreshes current.json. Run it before recovery or new reviews. Recovery tries equivalent street spellings, retains the original Census result and writes recovery.json. The pilot is optional and tied to the December 17 release. Review URLs and current source terms before using it with another release or after a policy change. The command skips existing pilot jobs, including failures. Use Retry on an individual job to make a separate attempt. The evaluation command creates [evaluation.json](outputs/research/evaluation.json) with source provenance, reviewed decisions, metrics and before/after coverage. Treat the local research outputs as business records and keep them out of version control.

### Operator workflow

1. Open **Research** in the sidebar to see the pilot. Start a new job with **Research account** in a detail panel, **Research** on a selection in Territory, Accounts or Verification, or **Research list** in a saved list.
2. Provide up to five permitted public business URLs, one per line. Each URL applies to each selected site, so use a common directory only when relevant to all. Submit different source categories separately. Confirm the terms allow retrieval. Avoid personal, patient, login, form submission and token-bearing URLs. The maximum is 150 sites per batch. Manual mode works without API keys.
3. Check the branch ID, suite and contact context in the comparison. Match scores are rule scores. A directory may mention several sites and phone numbers. Review each excerpt at the linked source. A job can finish without establishing a branch match. Do not use site-level observations as vendor access or ownership evidence.
4. Add business notes and preview a decision. **Accept** can affect scoring only for a branch-qualified check explicitly shown in the preview. Other accepted facts remain in the research ledger. **Reject** closes the proposal. **Flag** defers it. **Record correction** preserves a suggested value for further review. It cannot edit the CMS address, reroute a pin or retire an existing check. Use Record verification for genuine independently documented supersession. Refresh after concurrent changes.

### Providers and limits

Export overrides from [.env.example](.env.example) in the API shell before startup. Never put credentials in NEXT_PUBLIC variables. The default research path has zero paid requests. It sends only public page GET requests, validates robots and destinations at each hop and caches extracted results for 24 hours. Source category sets priority from 1 for practice to 5 for directory. This is a review aid. The operator must check usage rights and identity. The collector cannot interpret a site's legal terms. It blocks known restricted pilot domains and fails closed on unavailable robots rules except 404/410.

Optional [Brave Search](https://api-dashboard.search.brave.com/documentation/services/web-search) uses BRAVE_SEARCH_API_KEY, RESEARCH_ALLOWED_DOMAINS (comma-separated exact hostnames with approved terms) and RESEARCH_SEARCH_USD (contract price per query). It sends the public organization name and address. Search snippets are discarded. Optional model extraction requires RESEARCH_MODEL_URL (trusted HTTPS chat completions endpoint with strict structured output), RESEARCH_MODEL, RESEARCH_MODEL_KEY and RESEARCH_MODEL_MAX_USD (conservative per-request ceiling). It sends up to 20 short business excerpts, with 800 completion tokens maximum. The model can propose only literal, referenced workflow fields validated locally. It cannot browse, call tools, change scores or approve results. Enable it only where sharing those excerpts is permitted.

Set a request count and USD allowance per site. Each job permits 1–20 requests including robots, redirects, retries and optional providers. The maximum batch reservation is $5, default $0. The displayed amount uses configured reservations, independent of provider invoices. Retry creates a fresh budget. Cancellation prevents further requests and result publication, but an in-flight request may finish. On restart queued jobs resume and interrupted jobs become partial for explicit retry. The test server uses a new temporary SQLite file and replays an isolated cached excerpt, with no live verification writes.

### Research API

Under `/api/v1/research` use GET to list and POST to queue. GET `/{job}` returns sources and comparisons. POST `/{job}/cancel` or `/{job}/retry` controls jobs. POST `/{job}/review/{proposal}` previews a decision. Include `?save=true` to record the reviewed decision with the same verification revision and proposal version. See [interactive request schemas](http://127.0.0.1:8000/docs).

## Milestone 3 · Local territory workspace

This checkout already has the Houston database and geocoding cache. Run `make dev` from the project root and open [Territory](http://127.0.0.1:3000). The [API docs](http://127.0.0.1:8000/docs) run alongside it. Stop both with Ctrl+C. See [architecture, endpoint inventory, measurements and screenshots](MILESTONE_3.md).

For a fresh checkout use Python 3.11 with SQLite FTS5, Make and Node 22 with npm. The tested versions were Python 3.11.7, Node 22.23.1 and npm 10.9.8. Python dependencies are pinned in requirements.txt and npm uses web/package-lock.json. Run in order from the project root.

```sh
make setup
make web-setup
make fetch
make ingest
make verify
make intelligence
make geocode
make geocode-audit
make dev
```

For a new CMS release stop the app and repeat from fetch. Review evidence dates and snapshot hashes first. Alternatively import a retained release as described below. Restart after changing analytics or geocodes. The API reads the latest scoring run for each specialty at startup. The workspace also works without geocoding in list mode. The [environment template](.env.example) lists optional defaults. Export overrides in your shell before starting or building. The Python tools do not load dotfiles.

Use `make api` and `make web` in separate terminals to debug services independently. For a production-mode local check use `make build`, then run `make api` in one terminal and `cd web && npm start` in another. Set API_ORIGIN before building if the API address changes. Keep both services on loopback.

Run checks with the development servers stopped. The browser suite needs the scored December 17 snapshot, geocodes, internet access to the map provider and installed Google Chrome. It starts its own servers on ports 8011 and 3011 with a temporary SQLite file and writes PNGs under outputs/screenshots. For Playwright Chromium instead of installed Chrome, run `(cd web && npx playwright install chromium)` and use `PW_CHANNEL=chromium make test-e2e`.

```sh
make test
make test-e2e
make build
```

### Using the workspace

Territory opens on eligible orthopedic locations. Use Filters to include all candidates and the specialty menu to combine specialties. Search with Cmd/Ctrl+K. Select individual markers or open clusters to see co-located offices. Selections and filters carry between Territory and Accounts. Accounts supports organization and location views. CSV includes all filtered rows. Saved lists store practice IDs across restarts. Saving never changes readiness.

Open a location in Verification to review sources and record a dated business observation. Preview the effect and explicitly identify any older check it replaces. Never enter patient information. Compare strategies for the same specialty in Strategy. Scores represent prioritization assumptions and do not measure conversion probability.

### External services

No paid API key is required. Installation uses PyPI and npm. Fetch downloads public CMS data. Geocoding sends normalized public building addresses, city, state, ZIP5 and batch numbers to the [Census batch service](https://geocoding.geo.census.gov/geocoder/Geocoding_Services_API.html). The audit command reads the local cache without sending requests. The browser requests [OpenFreeMap](https://openfreemap.org/quick_start/) styles and tiles with on-map attribution, which reveals the viewed area and client IP to the provider. No user notes or lists go to those services. Public service uptime is outside local control. Disk use and network transfer are the main resource costs.

## Milestone 1 · Source ingestion and shortlisting

Milestone 1 produces a local, auditable list of offices for a rep to investigate. It uses the [CMS Doctors and Clinicians National Downloadable File](https://data.cms.gov/provider-data/dataset/mj5m-pzi6) and its [data dictionary](https://data.cms.gov/provider-data/sites/default/files/data_dictionaries/physician/DOC_Data_Dictionary.pdf). The 12-month Medicare claims lookback limits coverage. A listing can represent a hospital or a billing relationship. Treat every visit as unverified.

### Run the pipeline locally

Use a POSIX shell, Make and Python 3.11 with venv and pip. Tested on Apple Silicon with Python 3.11.7. Run commands from the project root. The default Python on this Mac is 3.9, so Make explicitly calls python3.11. To override it, use `make setup PYTHON=/opt/anaconda3/bin/python3` or the absolute path to your Python 3.11 interpreter. The virtual environment requires no activation.

```sh
cd /Users/jovin/Desktop/fieldatlas
make setup
make fetch
make ingest
make audit
make shortlist
make verify
make test
```

Only setup and fetch require network access on a fresh install. The current local database is ready to query with `make shortlist`. To refresh it, run `make fetch && make ingest && make verify && make audit && make shortlist`. Run one command at a time. No server, API key, customer data, geocoding or deployment is involved.

**Offline import** after setup works for a local UTF-8 CSV or ZIP with exactly one CSV. Replace the example path and choose one input.

```sh
make ingest INPUT="/absolute/path/to/release.csv"
make ingest INPUT="/absolute/path/to/release.zip"
make verify
make audit
make shortlist
```

INPUT is local to that invocation. A later plain `make ingest` uses the last validated online download. Both audit and shortlist regenerate the entire export set for one target. Their console summaries differ. To compare specialties, run each separately and copy any exports you want to keep before changing targets. The final command restores the default.

```sh
make shortlist TARGET=gastroenterology
make shortlist TARGET=cardiology
make shortlist TARGET=orthopedic
```

## Reading the results

Open [the report](outputs/report.md) for the ranking, first candidate's source trace and pre-visit checks. Import CSV identifiers, phone numbers and ZIP codes as **text** in spreadsheets to preserve leading zeroes. Use DuckDB for exact values. Generated files are ignored by Git.

| Output under `outputs/` | Contents |
| --- | --- |
| [shortlist.csv](outputs/shortlist.csv) | Up to five groups, with rank, site evidence, questions and visit status |
| [offices.csv](outputs/offices.csv) | One row per accepted group and full address ID, including sites outside the size band |
| [decisions.csv](outputs/decisions.csv) | All candidates with exclusion reasons, branch selection or final group rank |
| [trace.csv](outputs/trace.csv) | Each accepted affiliation for rank one with original identifiers, source fields and hashes |
| [review.csv](outputs/review.csv) | One source record and reason per row. A record may have multiple reasons, including office-level flags shared by its members |
| [audit.json](outputs/audit.json) | Manifest, row reconciliation, entity counts, missingness, conflicts, decision totals, specialty counts and eligible cohorts |

The dated [December 18 public address checks](outputs/public-checks-2026-12-18.md) are a separate manual research note for the December 17, 2026 snapshot. They are never read by the ranking code. Check the source hash before using them. Confirm every address, suite, visit policy and decision-maker location independently.

## Rules and data dictionary

Python in `fieldatlas/source.py` resolves the [CMS metadata endpoint](https://data.cms.gov/provider-data/api/1/metastore/schemas/dataset/items/mj5m-pzi6), streams to temporary storage in 1 MiB chunks, hashes the CSV bytes and validates its schema and records. The December 17 release had 31 columns. Header mapping ignores BOM, case and extra whitespace. The CSV reader handles quoted commas and embedded newlines. Only rows matching normalized City/Town = HOUSTON and State = TX enter DuckDB. No suburb or radius expansion is applied.

| Relation or field | Meaning |
| --- | --- |
| `snapshot` | CSV SHA-256, release and full manifest. Local release dates default to `unknown`. The first successful acquisition of identical bytes supplies the immutable origin. ZIP imports additionally record archive hash and member |
| `incoming` | Houston source text, with blanks represented by SQL NULL. `source_row` counts logical data records from 1 after the national header. `row_hash` hashes all parsed source fields joined with NUL before projection. NUL is rejected in source records |
| `records` | Uppercase trimmed values with whitespace collapsed, source ordinal, key issues and exactly one disposition. IDs, phone, ZIP and CMS size remain strings |
| `affiliations` | Accepted NPI + Ind_enrl_ID + org_pac_id + full adrs_id combinations. No clinician names, schools or personal demographics in analytics |
| `unresolved` | Otherwise valid rows with no group. A missing ID establishes neither solo status nor organizational identity |
| `clinicians`, `office_clinicians` | Distinct accepted or unresolved NPIs, and distinct accepted office plus NPI pairs respectively. A clinician can appear at multiple offices |
| `organizations` | Group by CMS PAC ID. Facility Name is a display label. `num_org_mem` is the reported group-wide size. Conflicting names or sizes remain null and flagged |
| `locations`, `offices` | Full grouped address IDs including the last two characters, and unique group plus address pairs. `houston_sites` counts the group's local candidates. `group_count` counts co-located groups. `observed_clinicians` counts site NPIs across enrollments |
| Address and phone | `adr_ln_1`, `adr_ln_2`, `ln_2_sprs`, city, state and ZIP come from one row identified by `address_source_row`. A Y suppression flag leaves the undisclosed unit unknown. `phone` is populated for one distinct nonblank value. `reported_phones` preserves all distinct reported values. Longer numbers are flagged without guessing extensions |
| `specialty_counts` | Distinct accepted NPIs per site and primary specialty. A clinician can have different specialties across enrollments, so specialty counts need not sum to the site total |
| `review`, `decisions`, `shortlist` | Source-level issues, per-target office decisions, and selected locations. Review flags may overlap. Only the dispositions reconcile to Houston intake |

`sql/entities.sql` keeps the first exact parsed copy by source ordinal. Additional copies are duplicates. Missing required identifiers other than group, or NPIs and nonempty PAC IDs outside the ten-digit format, are invalid keys. Distinct versions at the same remaining source key are all quarantined as conflicts, including differences outside the projected fields. Remaining rows are ungrouped or accepted. No affiliation is resolved by fuzzy name, street or phone.

`sql/rank.sql` matches normalized primary labels exactly. Orthopedic maps to `ORTHOPEDIC SURGERY`, gastroenterology to `GASTROENTEROLOGY`, and cardiology to `CARDIOVASCULAR DISEASE (CARDIOLOGY)`. Separate interventional, electrophysiology, heart failure, cardiac surgery and secondary specialty labels do not count toward those targets. Specialty is a hypothesis about referrals or authorizations. It cannot establish workload, buying intent, insurance mix, ownership, headcount or product fit.

The experimental band is 3–20 distinct observed clinicians inclusive and at least one target NPI. An unresolved display name, absent street or conflicting address components within a group-location require review before ranking. Other flags, including shared addresses, missing phones and suppressed units, remain visible. Choose each group's strongest eligible branch by descending target count, descending observed count and ascending full address ID. Order winners by the same counts, then ascending group ID and address ID. Take at most five. No score, assumed office type or travel estimate is added.

## Reproduce and verify

`fieldatlas/pipeline.py` rebuilds a snapshot inside a DuckDB transaction. `fieldatlas/report.py` exports results. `make verify` rechecks hashes, rereads the national file with DuckDB instead of Python's CSV parser, compares all projected Houston fields and ordinals in both directions, and recomputes each ranking with Python sorting using the same accepted rows and review blockers. `make test` runs pytest in isolated temporary directories. To inspect the live database without a separate DuckDB CLI, use [the example queries](sql/examples.sql).

```sh
.venv/bin/python - <<'PY'
from pathlib import Path
from fieldatlas.pipeline import connect
with connect(Path("data"), read_only=True) as db:
    for statement in db.extract_statements(Path("sql/examples.sql").read_text()):
        print(db.execute(statement).fetchall())
PY
```

To check repeatability on macOS with the same downloaded snapshot and default target, compare all generated CSVs. Report and audit timestamps intentionally change.

```sh
make shortlist
shasum -a 256 outputs/*.csv > data/export-checksums.txt
make ingest
make shortlist
shasum -a 256 -c data/export-checksums.txt
du -sh .venv data outputs
```

## Storage and recovery

- Measured locally for December 17, 2026, the CSV was 908,990,004 bytes, the snapshot directory about 890 MiB, the rebuilt database about 16 MiB, exports about 10 MiB and the environment 76 MiB. Allow at least 2 GiB free for a first run and another 1–2 GiB per retained refresh. DuckDB uses two threads and a 512 MB memory setting. The Python scan holds one CSV record at a time.
- `data/sources/<sha256>/` holds the unaltered public CMS release, Houston projection and manifest. Only the raw release retains the original extra public clinician fields. No patient data is requested. Keep this directory local. ZIP processing rejects traversal, absolute paths, symlinks, encryption, excess members and ambiguous CSV choices. The uncompressed limit is 4 GiB across at most 100 entries.
- A failed HTTP request, invalid schema, malformed row, content-length mismatch or empty Houston subset aborts acquisition. Retry `make fetch` from the beginning. An interrupted download cannot replace a validated snapshot. When the server omits content length, transport and CSV validation cannot prove full publisher coverage. SHA-256 identifies the received bytes.
- A failed transaction leaves `data/fieldatlas.duckdb` on the last committed snapshot. Run `make shortlist` to export it again. After an interrupted export, rerun the same target to regenerate all files. Exports are replaced individually. Check the release and hash in the audit before use.
- To restore an earlier retained snapshot, substitute its directory name in `make ingest INPUT="data/sources/<sha256>/release.csv"`, then run `make verify && make shortlist`. If a checksum fails, set aside the damaged snapshot directory and fetch a fresh copy or supply a trusted original. No failed import needs a database reset.

## Milestone 2 · Account intelligence and prioritization

Start from a successfully ingested database. For a fresh installation run the setup, fetch and ingest commands above. No additional packages or network access are needed for scoring. See [scoring methodology](METHODOLOGY.md) for definitions, distributions, policy, ranking and limitations.

```sh
make score
make score TARGET=orthopedic
make score TARGET=gastroenterology
make score TARGET=cardiology
make intelligence
make scenarios
make test
```

Each score command calculates all three commercial scenarios, confidence, readiness and briefs for one specialty. Both intelligence and scenarios rebuild the complete comparison and export bundle for all three. Repeated runs with identical inputs reuse the stored calculation. The original Milestone 1 exports remain separate.

- [Orthopedic results](outputs/intelligence/scoring_report.md) live directly in `outputs/intelligence/`. [Gastroenterology](outputs/intelligence/gastroenterology/scoring_report.md) and [general cardiology](outputs/intelligence/cardiology/scoring_report.md) have named subfolders.
- `account_scores.csv` includes every location, with ranks only for eligible sites. `organization_scores.csv` includes one representative per group, prioritizing eligible sites and retaining unranked excluded groups at the end. `top_commercial.csv` contains the ten highest-fit eligible groups, including any held sites. Check the action before outreach.
- `call_first.csv`, `research_required.csv`, `verification_conflicts.csv` and `visit_ready.csv` partition eligible sites by readiness. The conflict queue includes all holds. `expansion_opportunities.csv` is a separate multi-site organization comparison. Empty queues keep their headers.
- `score_breakdown.csv` has one row per location, dimension and component. `account_briefs.json` has one brief per eligible site. `scenario_comparison.csv`, `baseline_comparison.csv` and `overlap.csv` show rankings and sensitivity. `distributions.json`, `summary.json`, `run.json` and `configuration.json` supply the profiles, totals and provenance.
- Run one command at a time. A scoring transaction rolls back on failure. If export is interrupted, run the same command again. Each file is replaced independently. Keep a copy of a prior export folder if its exact presentation is needed.

### Change a hypothesis

Copy [the TOML configuration](config/scoring.toml) for an experiment. Change the top-level version, then add overrides inside the existing specialty section. For example, these keys inside `[specialties.orthopedic]` test a different preferred size, two target NPIs as the minimum and different balanced weights.

```toml
preferred = [6, 12]
eligibility = {min_site=3, max_site=20, min_target=2}
expansion_cap = 8
balanced = {alignment=30, size=25, concentration=30, expansion=15}
```

```sh
cp config/scoring.toml data/experiment.toml
# Edit data/experiment.toml with the changes above, then run
make score CONFIG=data/experiment.toml TARGET=orthopedic
make score TARGET=orthopedic
```

All weights in each dimension must total 100. Labels must match the existing database. Edit the named scenarios globally to compare different tradeoffs. Unverified evidence credit, missing-data policy, score bands and additional readiness checks are configurable. Core access and conflict gates stay enforced.

### Append a documented observation

Use [the migrated evidence file](config/evidence.json) as the schema. Supply a JSON array of real reviews. Include a unique immutable evidence_id, source_sha256 from the current audit, organization_id, address_id, evidence_type, public source_url and source_name, observed_value, verification_status, checked_at as YYYY-MM-DD, reviewer, notes and supersedes. Use an empty string for supersedes on a new observation. To resolve a discrepancy, name the prior ID in supersedes and include supporting notes. IDs, phones and addresses are strings. Never include patient data.

The supported checks are public_address, telephone, outpatient, vendor_access and unit. Status values are verified, unverified, missing, conflicting, negative and not_applicable. A verified outpatient, vendor_access or unit record requires observed_value equal to "yes" and supporting notes. Use negative for an explicit denial. For a verified public address, confirm the match to the specific CMS site first. A confirmed phone must match the CMS ten-digit number.

```sh
make intelligence EVIDENCE=/absolute/path/to/reviews.json
```

The ledger keeps imported evidence across runs. Removing a file does not withdraw a review. Use a separate database copy for testing new observations. Do not carry observations onto another release without rechecking them.

### Inspect or replay a run

```sh
.venv/bin/python - <<'PY'
from pathlib import Path
from fieldatlas.pipeline import connect
with connect(Path("data"), read_only=True) as db:
    print(db.execute("""SELECT run_id, target, model_version, created_utc, config_hash
                        FROM scoring_runs ORDER BY created_utc""").fetchall())
    print(db.execute("""SELECT run_id, readiness, count(*) FROM readiness_decisions
                        GROUP BY 1,2 ORDER BY 1,2""").fetchall())
PY
make replay RUN_ID=$(.venv/bin/python -c 'import json; print(json.load(open("outputs/intelligence/run.json"))["run_id"])')
```

Replay is read-only. Substitute any earlier run ID from scoring_runs to check historical results with matching scoring code. Join account_scores, score_components, readiness_decisions and account_briefs on run_id, org_pac_id and adrs_id. The scoring_runs evidence_json value records the active reviews for each run. Verification history lives in verification_evidence. All six tables are created by [the intelligence schema](sql/intelligence.sql). The pure business rules are in `fieldatlas/intelligence/model.py`, evidence resolution in `evidence.py`, scoring and briefs in `engine.py`, persistence in `store.py`, and reporting in `analysis.py` and `outputs.py`.
