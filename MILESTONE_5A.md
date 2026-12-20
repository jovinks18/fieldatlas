# Fieldatlas 5A · Integration manager and autonomous web discovery

**Update** · [Live validation and pilot results](MILESTONE_5A_LIVE.md) supersede the original offline status below.

At initial delivery, the running API reported NOT_CONFIGURED, no environment or Keychain credential, and macOS Keychain available. No provider request or blind batch was recorded. A real provider test and independent evaluation are still needed before relying on automatic discovery.

[Operator guide](README.md) · [Pre-implementation audit and plan](MILESTONE_5A_PLAN.md) · [Local report](outputs/discovery/report.json) · [Open Integrations](http://127.0.0.1:3000/?page=settings)

## Connect and run

Get a dedicated key from [Tavily](https://app.tavily.com/), set a provider cap and leave overages disabled. In Settings → Integrations select **Connect Tavily**, save to macOS Keychain and **Test connection**. The usage check estimates zero search credits. Save budget and depth. To use the default environment source instead, stop services and use zsh in the project directory.

```zsh
read -rs 'TAVILY_API_KEY?Tavily API key: '
export TAVILY_API_KEY
make tavily-check
make dev
```

Select one or more practices in Accounts or Territory, then **Research accounts**. Choose Tavily, objectives and limits. Review coverage, maximum search credits, pages, cost and available allowance. Authorize and start. The Research sidebar restores job state and progress after navigation. Check search candidates against retrieved pages, open originals and review excerpts before confirming decisions. A source can be flagged or rejected. A rejected result cannot authorize a new acceptance. Earlier decisions remain auditable. New search offers a cache refresh. Manual URLs still work without credentials. See the [README](README.md) for disabling, removing keys, diagnostics and provider extension.

## Architecture and preservation

| Path | Responsibility |
| --- | --- |
| fieldatlas/integrations | Typed search protocol, common result and error types, registry, Tavily HTTP adapter, credentials, atomic usage ledger and local routes |
| fieldatlas/discovery | CMS query generation, URL keys, classification, selection, waterfall, preview, batch identity, provenance, CLI and reports |
| fieldatlas/research | Existing SQLite worker, safe retrieval, parser, branch comparison and proposal review shared with manual jobs |
| migrations/003.sql | Additive settings, batches, runs, usage reservations, queries, attempts, results, cache and immutable source decisions |
| web/app | Integrations, discovery configuration, polling, history and comparison in the existing workspace |
| tests and web/tests | Isolated contract, concurrency, persistence, recovery, security and browser tests |

The existing local FastAPI and Next.js services use the same scoring, geocoding, verification and list infrastructure. A snapshot-bound submission token protects retries and active location uniqueness prevents duplicate work. The worker claims one job at a time. Stages are stored separately from the original job status. Query IDs link to request attempts, provider ranks, internal assessments and chosen URLs. Source IDs lead to final URL, retrieval date, content hash, excerpt, proposal, reviewer decision and verification impact. Search snippets cannot become evidence. No separate job service, model calls, schedules or automated outreach were added.

On the December 17 CMS snapshot, ingestion metadata records 3,646,075 national rows. DuckDB contains 36,437 Houston rows, 3 scoring runs and 131 briefs. The projection contains 2,467 group-locations, 1,082 organizations, 119 eligible locations, 47 eligible organizations and 2,167 mapped locations. The operational database retained 176 pending proposals, 58 workflow signals and 36 discrepancy flags. The BHS Physicians Network phone conflict and existing decision rules remain in place.

After migration, SQLite user version was 3, integrity was OK and foreign-key violations were zero. Pre-change and final SHA-256 values matched for DuckDB (08c1965e8897ea36938bc7266569f066f0d7b89c7a062cefd5710a0418d3f167) and the ordered proposal rows (ec2bf87b0dbf4baa145466e3d07132b9e93f112f46b51b99407e665d7e04444e).

## Provider contract and controls

Reviewed the [Tavily documentation](https://docs.tavily.com/), [Search](https://docs.tavily.com/documentation/api-reference/endpoint/search), [Usage](https://docs.tavily.com/documentation/api-reference/endpoint/usage), [limits](https://docs.tavily.com/documentation/rate-limits), [credits](https://docs.tavily.com/documentation/api-credits), [output storage guidance](https://help.tavily.com/articles/1612400809-storing-caching-retaining-output) and [MCP documentation](https://docs.tavily.com/documentation/mcp). The implementation uses direct server-side HTTPS and HTTPX 0.28.1.

- Bearer authentication for GET /usage and POST /search on api.tavily.com. Environment takes priority over native macOS Keychain. Only a credential fingerprint is persisted in SQLite. There is no plaintext fallback. Key submission uses a local-only raw request and generic errors. Keep this single-user service on loopback.
- The adapter supports basic, fast, ultra-fast and advanced, topic and domain filters, result limits and timeout. Application searches use basic, general, up to five results by default, usage enabled, automatic parameter choice, generated answers, raw content and media disabled. The adapter normalizes URL, title, bounded snippet, position, relevance, reported credits and request ID.
- Basic uses one credit. Version 2026-12-18-paygo estimates $0.008 per credit. Local estimates include uncertain attempts. Reported totals only include returned values. Missing reports stay unknown. Neither measure establishes invoiced cost. The app checks the lower available plan and key allowance, ignores pay-as-you-go allowances and blocks unknown or stale balances. Other software using the account can change actual availability.
- SQLite BEGIN IMMEDIATE reserves before network I/O. Every retry counts against the job, site, batch and UTC period caps. A reserved row becomes a final usage entry or remains conservatively counted after interruption. Default caps are 8 per site daily, 60 per batch, 60 daily and 150 monthly. Two simultaneous provider requests maximum, 120 seconds per site, 12 seconds per API timeout. An in-flight network operation may finish after cancellation or a deadline.
- Local ceilings are 60 searches per minute and 10 usage checks per 10 minutes. Invalid input (400/422), credentials (401/403), quota (432/433) and throttling (429) stop the request. Revalidate after resolving the problem or cooldown. Timeouts and unavailable service, including 434 and 5xx, allow bounded exponential backoff within budget. Partial observations survive failures. The next startup marks interrupted active work partial and resumes eligible queued work.

| Mode | Maximum basic searches per location | Maximum pages | Maximum equivalent |
| --- | ---: | ---: | ---: |
| Quick | 2 | 3 | $0.016 |
| Standard, default | 4 | 6 | $0.032 |
| Deep | 8 | 12 | $0.064 |

## Discovery and matching

1. Check accepted operating names and websites, compatible verified sources, unresolved checks, prior failures, rejected URLs and fresh page evidence. Normal search and page caches are reusable for 24 hours. Explicit refresh bypasses both. The blind cohort bypasses known domains, prior research hints and the search cache. A page cache entry can be used only after its URL is independently returned.
2. Strip legal suffixes for the query while retaining source identifiers. Construct distinct organization, branch, contact and workflow queries from public account fields. Prefer domain restriction once credible. Skip satisfied goals. Stop when enough evidence has been found, no eligible candidates remain or a configured limit intervenes.
3. Score organization identity, branch evidence, authority and intent separately. The ranking weights are 32%, 24%, 28% and 16%, with penalties for earlier failures and conflicting suites. These rule scores have no probability calibration. Preserve provider position separately. Official organization and branch candidates require domain evidence. Health systems, government, professional and third-party directories have distinct authority. Social, media and irrelevant pages are excluded. Unknown pages require corroboration.
4. Canonical keys reconcile scheme, www, fragments, common tracking, slashes and index pages while preserving meaningful parameters. Check redirect destinations against prior retrievals and rejections. HTTP(S) retrieval checks public DNS destinations, pins addresses, restricts redirects, honors robots rules and known site restrictions, bounds content and rejects protected routes. No script execution, form submission, patient access or CAPTCHA bypass.
5. Compare retrieved organization names, normalized street, city, state, ZIP, unit, shared buildings and shared numbers. An approved operating name may provide a second comparison. Preserve probable, organization-only, ambiguous, conflicting and unmatched outcomes. Only confirmed branch results can retain score-bearing checks. Multiple phones or branches block automatic telephone attribution. All proposed observations still require human review. CMS location identifiers stay separate.

## Usage and evaluation

**No live 5A pilot was run.** Zero organizations attempted, zero provider requests, zero credits reserved and $0 estimated spend. There are no provider-reported usage figures, returned URLs, new evidence, measured runtimes, cost per account or accuracy results. The report contains 15 planned organizations, five each in orthopedics, gastroenterology and cardiology, with up to four planned queries each. These plans were generated locally.

With the app stopped, a validated key and permission for **up to 60 basic credits ($0.48 equivalent)**, run

```sh
make tavily-check
make discovery-pilot
make discovery-report
make provider-usage
```

The pilot performs its own balance check and refuses repeat blind batches on this snapshot. The report tracks attempts, query and URL counts, domains, branch matches, pages, proposals, signals, flags, errors, times, estimates, reported consumption and reference domain overlap where available. A verified phone or address source is insufficient to label an official website. Independent domain and branch labels are needed to measure accuracy.

### Three offline account traces

These are real historical **manual** retrievals with newly generated, **unexecuted** query examples. The local JSON contains all four planned queries per account, historical job IDs, source hashes, dates, match reasons, proposal IDs, excerpts and decisions under historical_manual_pages_only. The title-and-URL check has no simulated search ranking or snippet. No search-to-page attribution can be made until a live run.

| CMS account and branch query | Historical source and offline classification | Extraction and human decision |
| --- | --- | --- |
| OrthoLoneStar · 9931529062-TX770241736HO8731XFWYX327 · `"ORTHOLONESTAR" "8731 KATY FWY" Suite 420 HOUSTON TX 77024` | [Fondren Memorial](https://www.fondren.com/locations/memorial/) · Unknown. The page uses another operating name. | A phone matched but the branch address was unresolved among several addresses. Historical identity score 20, uncertain. 18 pending proposals, 6 signals, 5 flags. Verify the legal relationship and suite. |
| CLS Health · 7214962117-TX770896158HO10950PKWY301 · `"CLS HEALTH" "10950 RESOURCE PKWY" Suite A HOUSTON TX 77089` | [Southeast Houston GI](https://cls.health/locations/gastroenterology-southeast-houston) · Official organization candidate from title, domain, city and specialty. | The retrieved street, suite, ZIP and name supported a branch match, score 95. Multiple numbers and another address require review. 21 pending proposals, 6 signals, 3 flags. Check the departmental telephone independently. |
| HBH SECVA Cardiology Associates · 3870966393-TX770896155HO11920BLVD319 · `"HBH SECVA CARDIOLOGY ASSOCIATES" "11920 ASTORIA BLVD" Suite 340 HOUSTON TX 77089` | [Southeast Cardiologist](https://southeastcardio.com/contact/) · Unknown. The title lacks the legal name. | Address and suite agreed. Shared phone and multiple offices leave identity uncertain, score 45. 16 pending proposals, 3 signals, 3 flags. Establish the operating name before assigning branch workflows. |

The prior 15-account manual pilot retrieved 13 pages. Two attempts were blocked. It required choosing URLs before each job. The new workflow generates queries from selected CMS records and presents candidate reasons automatically. Its comparative accuracy, speed and cost remain unmeasured. Known restrictions and robots failures remain binding.

## Validation and screenshots

Baseline passed 75 Python and 7 Chrome tests. Final results were **99 Python passed**, one opt-in live validation skipped, and **8 Playwright passed**. The existing Starlette TestClient dependency emitted one deprecation warning. Strict TypeScript, production Next.js build, dependency checks, SQLite integrity, preservation checks and local API/UI startup passed. Offline contract tests used isolated transports. Browser tests used temporary SQLite state and cached fixtures. The connected and error screenshots show test states only. The actual local Settings page and empty Keychain form were checked in Chrome without submitting a key.

| Workflow | Local screenshots |
| --- | --- |
| Actual unconfigured app | [Integrations](outputs/screenshots/integrations-local.png) · [Empty Keychain form](outputs/screenshots/integrations-connect.png) |
| Isolated settings | [No secure store](outputs/screenshots/integrations-missing.png) · [Mobile](outputs/screenshots/integrations-mobile.png) · [Connected fixture](outputs/screenshots/integrations-fixture.png) · [Authentication error](outputs/screenshots/integrations-error.png) |
| Research limits | [Blocked budget](outputs/screenshots/discovery-budget.png) · [Cost preview](outputs/screenshots/discovery-configuration.png) · [Mobile](outputs/screenshots/discovery-mobile.png) |
| Progress and decisions | [Source and review](outputs/screenshots/discovery-source.png) · [Mobile](outputs/screenshots/discovery-source-mobile.png) · [Account history](outputs/screenshots/discovery-history.png) |

## Remaining work

A human must provide credentials, set limits, authorize research, check publisher permissions, resolve ambiguous identities and approve facts. Retrieval can miss JavaScript-only sites, blocked pages, new aliases and inconsistent address formatting. A cached page may be stale. The local worker is serial and has no distributed scheduling or multi-user authentication. No live Tavily authentication, search, billing validation or Keychain secret write was attempted.

**Recommended next milestone** Run the controlled blind evaluation, label official domains and branches independently, then measure false matches, missed sites and credits per accepted finding before expanding providers or scale.
