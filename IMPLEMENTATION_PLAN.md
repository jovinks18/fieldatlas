# Milestone 3 implementation plan

## Starting point
Read the product brief, ingestion and scoring runbooks, Python, SQL, TOML, dated evidence, tests and delivery outputs. Read-only inspection of the current DuckDB found 2,467 offices, 1,082 groups, 7,401 evaluations, 119 distinct eligible locations, 47 eligible organizations and 131 briefs. All 33 existing tests passed. No existing Git repository was present.

## Delivery sequence
1. Add locked dependencies and an isolated SQLite store with a versioned migration. Preserve the DuckDB schema, scoring code hashes and original files. Read the current snapshot and latest matching scoring runs without opening a writer. Build a replaceable searchable projection for the application, keyed by full group and address IDs. Separate local evidence, lists, history and preferences from analytical data.
2. Follow the [Census batch documentation](https://geocoding.geo.census.gov/geocoder/Geocoding_Services_API.html). Send unique normalized public building addresses only, eligible first, then all remaining usable streets. Cache by benchmark and building, retain raw responses, validate coordinates and publish coverage. Keep failures explicit.
3. Add a loopback FastAPI API with Pydantic models, allowlisted SQL queries, CSV, map bounds, strategy comparison, list management and audited evidence preview and save. Re-evaluate with the existing engine on changes. Never modify historical scores.
4. Build a Next.js App Router workspace with shared controls, URL filters, TanStack Query and Table, and a dynamically loaded MapLibre split view with attributed OpenFreeMap tiles. Include branch details, verification, strategy comparison, persistent lists and mobile layouts. Default to eligible orthopedic sites.
5. Test service boundaries and database isolation with pytest. Exercise real browser interactions with Playwright against an isolated local state file. Capture and inspect all screens, four viewports, production build and measurements. Document commands, limitations and external dependencies. Keep routing, outreach, authentication, LLMs and deployment out of scope.
