# Territory allocation and field planning

[Setup and commands](README.md) · [Expansion Planner](outputs/screenshots/expansion-planner.png) · [Day settings](outputs/screenshots/my-day-settings.png) · [Simulated itinerary](outputs/screenshots/my-day.png)

## Houston reconciliation

The 2026-12-17 CMS release has **94 eligible group-locations in common**. The original postal territory contains 119 locations across 47 organizations. Its CMS city is Houston and its state is Texas. The ranked area contains 106 locations across 39 organizations. The difference comes from assigning whole ZIP areas by largest land overlap in the Census 2020 place crosswalk. Neither scope gives exact municipal boundaries.

* Postal only, 25 locations. The unincorporated remainder has the largest overlap in ZIP areas 77049, 77065, 77067, 77069, 77070, 77090 and 77094, accounting for 24 locations. The remaining 77083 location maps to Mission Bend CDP.
* City area only, 12 locations. CMS lists 11 as Kingwood and one as Pearland.
* The union has 131 group-locations. All 131 are in the assigned Houston metro. Combining the two territories counts these sites once.

[All differing IDs and addresses](outputs/planning/houston.json) are also available by expanding Houston scope. Both territory keys remain available.

## Seven new representatives

The default uses postal Houston as existing coverage, all three specialties, at least 20 eligible group-locations and one eligible organization. Each row gets one representative. New organizations exclude groups already counted in Houston or a higher pick.

| Balanced city area | Score | Eligible sites | High fit | Groups | New groups |
|---|---:|---:|---:|---:|---:|
| New York, NY | 73.43 | 407 | 97 | 197 | 197 |
| San Antonio, TX | 69.57 | 112 | 51 | 27 | 25 |
| Philadelphia, PA | 66.37 | 55 | 30 | 20 | 19 |
| Phoenix, AZ | 64.26 | 92 | 39 | 36 | 36 |
| El Paso, TX | 63.06 | 51 | 22 | 16 | 14 |
| Sandy Springs, GA | 62.24 | 22 | 13 | 11 | 11 |
| Dallas, TX | 61.81 | 61 | 26 | 24 | 22 |

Combined coverage reaches **919 sites and 371 distinct CMS groups**, including Houston. Seven repeat group memberships add no extra organizations. Separate branches remain separate locations. CMS identifiers cannot resolve every parent-company relationship.

| Strategy | Additional sites | Additional groups | Ranked city areas |
|---|---:|---:|---|
| Balanced | 800 | 324 | New York, San Antonio, Philadelphia, Phoenix, El Paso, Sandy Springs, Dallas |
| High density | 682 | 284 | New York, Philadelphia, Sandy Springs, San Antonio, Seattle, Louisville, Baltimore |
| Maximum opportunity | 842 | 338 | New York, San Antonio, Phoenix, Philadelphia, Dallas, El Paso, Chicago |
| Regional | 825 | 329 | San Antonio, El Paso, Dallas, Austin, New York, Philadelphia, Phoenix |

[Allocation details](outputs/planning/expansion.json) use the [national scoring model](MILESTONE_5C.md) and [weights](config/markets.toml). Multi-specialty subsets use the best qualifying fit per location and recompute city peers. Regional prioritizes states already represented before other states, ordered by balanced score within each tier. The state filter is a hard limit. Two-specialty results open the existing all-specialties territory view.

Assignment proceeds in rank order. Existing territories are unioned by group-location ID. A pick cannot contain an existing eligible site or share a represented metro with existing coverage or a prior pick. A city with missing metro assignment is flagged and can still qualify by distinct sites. The rule is conservative for cross-state metros. It does not guarantee nonoverlapping drive catchments, equal workloads, maximum total coverage, acquisition speed or revenue.

## Reproducible routing benchmark

[Inputs, coordinates, matrices, orders and schedules](outputs/planning/benchmark.json) · [Summary](outputs/planning/summary.json)

The benchmark used cached Census matches and local Valhalla 3.9.3 auto routing. Houston used the original postal territory. Austin and Seattle used the ranked city areas. The coordinate pool keeps one eligible site per distinct coordinate in stable ID order. With random seed 604 per market, the benchmark sampled up to 20 locations, yielding 20 in Houston, 16 in Austin and 19 in Seattle. It drew 12 days per market without repeating coordinates within a day. Samples across days can overlap. These are simulations with public practice coordinates as endpoints.

Each run used two distinct anchors, seven mandatory 25-minute visits, 08:30–17:30 hours and a 12:00–12:30 fixed break. Six days per market also required full visits inside 09:10–11:00 and 13:20–15:10 windows for the first two sampled locations. No driving leg or service may cross a break. Waiting is allowed.

Commercial order sorts descending by fit. Nearest neighbor takes the shortest directed drive from the current point. Both break ties by ID. The optimizer uses exact subset dynamic programming, retaining nondominated driving and finish times at each subset and last stop. It minimizes total matrix seconds through the destination, then finish time. The app caps the input at 11 stops and reports infeasibility without dropping visits. Road geometry is requested separately for each optimized leg. Matrix costs drive the schedule.

**Medians below use feasible orders only**. Each market cell gives driving minutes, kilometers and feasible days out of 12. Percentage reductions are medians of individual matched feasible pairs, computed as 100 × (baseline − optimized) / baseline. Baselines have different feasible samples. Their medians alone cannot recover these percentages.

| Market | Commercial | Nearest neighbor | Optimized | Time / distance vs commercial | Time / distance vs nearest |
|---|---|---|---|---|---|
| Houston | 191.6 / 273.62 / 8 | 139.4 / 191.99 / 7 | 120.6 / 161.43 / 12 | 30.64% / 32.16% | 10.23% / 7.99% |
| Austin | 73.2 / 95.65 / 10 | 53.1 / 60.87 / 9 | 46.8 / 53.24 / 12 | 37.10% / 44.60% | 11.49% / 3.74% |
| Seattle | 58.7 / 42.62 / 7 | 47.5 / 37.56 / 9 | 39.9 / 28.52 / 12 | 27.95% / 33.23% | 7.99% / 4.35% |
| All 36 days | 74.7 / 96.15 / 25 | 53.6 / 55.62 / 25 | 49.1 / 53.24 / 36 | 33.10% / 34.43% | 10.23% / 4.84% |

Each baseline missed 11 appointment windows. Both ignore deadlines when choosing the next stop, then face the same feasibility checks. Including infeasible orders, the overall medians were 73.65 minutes and 93.06 km for commercial order, 55.09 minutes and 61.60 km for nearest neighbor. Optimized time tied nearest neighbor on Austin trial 2. Optimized distance increased on Austin trial 4 by 0.773 km and Seattle trial 6 by 0.528 km, up to 1.89%. Trial indices start at zero. The optimizer targets time and can choose a longer, faster road.

## Coverage and safeguards

Road data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL. The installed [Texas](https://download.geofabrik.de/north-america/us/texas.html) and [Seattle](https://download.bbbike.org/osm/bbbike/Seattle/) extracts are geographically disjoint. Graph ID `d1c129ef3007c669d6f3b45b` identifies the source hashes and engine version recorded in the benchmark. Building took 341 seconds. Valhalla warned about multiple inputs and flagged 28 possible duplicate local graph elements. No optional time-zone, elevation or administrative database was installed. Use one merged extract for overlapping regions.

Only the installed regions have routing coverage. The model assumes one local clock, static speeds and public road access. No live congestion, parking, check-in delays, entrance verification or field productivity measurements are included. Census coordinates can be street interpolations. Unconnected matrices and missing road coverage fail closed. Map tiles and optional external directions are separate from the local routing engine.

Stop selection persists locally. Schedules are transient. A simulation can include a held account, with the hold visible. The confirmed mode checks every current readiness state on the server, requires attestation and windows, and never changes a record. No live appointments were confirmed. No Tavily searches, paid inference, paid routing, CRM changes or outreach were performed.

## Validation

The targeted market, optimizer, routing and browser checks passed. The full run passed 136 Python tests with the opt-in live Tavily test skipped, and all 11 Playwright tests. TypeScript and the Next.js production build passed. One existing FastAPI test-client deprecation warning remains. After restart, both new pages returned HTTP 200, the default allocation returned 800 additional sites and 324 additional groups, and trial 3 from each market reproduced all three orderings and costs through the local frontend proxy. Each of those seven-stop simulations returned eight road legs. The full offline replay matched all 36 recorded days.
