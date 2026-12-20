# Milestone 5C · Nationwide market discovery

[Run locally](README.md) · [Generated comparison and top 20](outputs/markets/report.md) · [Measurements and individual contributions](outputs/markets/results.json)

## National data foundation

The December 17, 2026 [CMS release](https://data.cms.gov/provider-data/sites/default/files/resources/52c3f098d7e56028a298fd297cb0b38d_1796422519/DAC_NationalDownloadableFile.csv) was read from the existing content-addressed archive. Its SHA-256 was `5069ba74f0926e08f838a363a8503db9e9c3ad6466d70484ea01285364914015`. Of 3,646,075 source records, 3,336,608 were accepted affiliations, 309,461 were ungrouped and six had invalid keys. The last two categories supply search vocabulary but cannot identify group practices.

The shared DuckDB index covers 83,899 CMS groups, 263,614 distinct CMS address IDs and 323,432 group-location pairs. It uses 83,374,080 bytes alongside the unchanged 29,634,560-byte legacy DuckDB. DuckDB stages the file with a 1,300 MB memory setting, two threads and state partitions, retaining the original logical source row for each representative address. It reuses the original affiliation, duplicate and quality rules. A cross-partition group-location collision aborts publication. The detailed workspace uses the existing SQLite state, one cache across all markets and the original group ID plus address ID. Cache population is local and independent of research.

The original 2,467 Houston locations matched the national rows across all existing office columns. All 7,401 original specialty projection rows were preserved. The 35 jobs, 1,311 proposals, 127 research sources, 287 discovery results and existing provider ledger matched the backup. There were no pre-existing saved list members. A mixed-state list persisted across restarts in the isolated integration test.

## Geographic interpretation

- A postal city is the CMS city string within its state. ZIP searches retain leading zeroes. The original Houston postal city has 119 distinct eligible locations across specialties, including 35 orthopedics, 40 GI and 56 cardiology locations. Specialty counts overlap.
- A city area is a reproducible catchment of whole Census ZIP Code Tabulation Areas. Each ZCTA goes to the largest land intersection in the [2020 place relationship file](https://www2.census.gov/geo/docs/maps-data/data/rel2020/zcta520/tab20_zcta520_place20_natl.txt). The unincorporated remainder competes with incorporated places and Census-designated places. Ties use the lowest identifier. Unassigned ZIPs, state mismatches and unmatched ZIPs do not enter the place ranking. Density uses the entire land area assigned to that catchment, including areas without practices.
- NYC resolves to the New York place. The index contains sites in Bronx, Kings, New York, Queens and Richmond counties for that area. Borough names also resolve separately to the corresponding county. The CMS postal label New York alone misses other boroughs.
- Counties use the largest intersection in the [2020 county relationship file](https://www2.census.gov/geo/docs/maps-data/data/rel2020/zcta520/tab20_zcta520_county20_natl.txt). Metros group these counties according to [March 2020 Census delineations](https://www2.census.gov/programs-surveys/metro-micro/geographies/reference-files/2020/delineation-files/list1_2020.xls), including multi-state metros. State, county and metro denominators use total county land. The interactive 50-state and DC map uses [US Atlas 3.0.1](https://github.com/topojson/us-atlas), derived from simplified 2017 Census boundaries. Territories are searchable.
- ZIP geography can cross boundaries. Postal ZIPs and ZCTAs differ. Assignment can omit substantial parts of a city, especially near suburbs, and exaggerate concentrations in small catchments. These rankings do not establish municipal counts. Postal cities and ZIPs without matching land have no score. City areas cover 8,411 of the 16,362 eligible sites nationally. Use counties or metros for broader coverage.

## Scoring

Eligibility requires a resolved organization name, a usable street, no ambiguous site address, 3–20 distinct observed clinicians and at least one primary specialty match. The three targets are orthopedic surgery, gastroenterology and cardiovascular disease (cardiology). The combined view counts a group-location once and takes its highest eligible balanced commercial fit. Local branch count in that original account model remains defined within the CMS postal city, even for metro comparisons.

| Scenario | Sites | High fit | Density | Multi-site | Completeness |
|---|---:|---:|---:|---:|---:|
| Balanced | 30 | 25 | 20 | 15 | 10 |
| Concentrated market entry | 15 | 30 | 35 | 10 | 10 |
| Maximum addressable opportunity | 55 | 15 | 10 | 10 | 10 |
| Multi-location expansion | 20 | 20 | 10 | 40 | 10 |

Each peer set contains only scored markets of the same geographic level and specialty nationwide. A state drill-down retains national ranks. The score sums the five factors multiplied by [their configured weights](config/markets.toml). Each factor is bounded between zero and one.

1. Volume uses log(1 + eligible sites) divided by the peer maximum on that scale.
2. High fit is the share of eligible locations with commercial fit of at least 80.
3. Density is eligible sites per 100 land square miles. Log(1 + density) is divided by the peer 99th percentile on that scale and capped at one.
4. Expansion is the share of eligible locations with another eligible branch of the same CMS group in the selected market.
5. Completeness averages four indicators per eligible site, covering a unique ten-digit phone, a valid ZIP format, no suite suppression and no missing specialty.

The three shares use ten prior sites at the site-weighted peer mean to moderate small samples. Scenario weights beyond the requested balanced case and the prior are configurable engineering assumptions. Ties after rounding to two decimals use eligible volume then market key. Map coverage, research, evidence and readiness have zero weight. The score describes relative market characteristics and makes no acquisition or revenue prediction.

## Requested markets

| US rank | Market | Score | Eligible sites | Groups | High fit | Land mi² | Sites / 100 mi² | Multi-site | Complete |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | New York, NY | 73.43 | 407 | 197 | 97 | 293.2 | 138.82 | 273 | 98.0% |
| 4 | Houston, TX | 66.27 | 106 | 39 | 48 | 566.0 | 18.73 | 85 | 96.9% |
| 10 | Dallas, TX | 61.81 | 61 | 24 | 26 | 330.7 | 18.45 | 46 | 96.7% |
| 11 | Seattle, WA | 61.67 | 26 | 11 | 14 | 78.4 | 33.18 | 22 | 96.2% |
| 20 | Chicago, IL | 60.64 | 64 | 25 | 18 | 238.2 | 26.86 | 50 | 97.3% |
| 22 | Atlanta, GA | 60.29 | 34 | 19 | 16 | 122.0 | 27.87 | 25 | 95.6% |
| 24 | Austin, TX | 59.98 | 47 | 18 | 23 | 330.9 | 14.20 | 34 | 92.6% |
| 89 | Los Angeles, CA | 54.27 | 93 | 62 | 13 | 444.7 | 20.91 | 43 | 97.3% |
| 141 | Miami, FL | 51.98 | 20 | 12 | 4 | 40.6 | 49.31 | 10 | 95.0% |
| 152 | San Francisco, CA | 51.70 | 20 | 14 | 5 | 46.0 | 43.47 | 9 | 92.5% |
| 204 | San Diego, CA | 50.31 | 40 | 28 | 9 | 344.8 | 11.60 | 18 | 99.4% |
| 241 | Boston, MA | 49.34 | 17 | 12 | 2 | 46.8 | 36.34 | 9 | 97.1% |

## Top 20 city areas

| US rank | Market | Score | Eligible sites | Groups | High fit | Land mi² | Sites / 100 mi² | Multi-site | Complete |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | New York, NY | 73.43 | 407 | 197 | 97 | 293.2 | 138.82 | 273 | 98.0% |
| 2 | San Antonio, TX | 69.57 | 112 | 27 | 51 | 390.6 | 28.67 | 102 | 96.7% |
| 3 | Philadelphia, PA | 66.37 | 55 | 20 | 30 | 137.5 | 40.00 | 44 | 89.5% |
| 4 | Houston, TX | 66.27 | 106 | 39 | 48 | 566.0 | 18.73 | 85 | 96.9% |
| 5 | Phoenix, AZ | 64.26 | 92 | 36 | 39 | 499.9 | 18.40 | 70 | 97.6% |
| 6 | El Paso, TX | 63.06 | 51 | 16 | 22 | 258.8 | 19.71 | 46 | 98.0% |
| 7 | Olympia Fields, IL | 62.58 | 9 | 3 | 6 | 3.4 | 267.33 | 8 | 86.1% |
| 8 | Sandy Springs, GA | 62.24 | 22 | 11 | 13 | 34.3 | 64.12 | 16 | 93.2% |
| 9 | Santa Rosa, CA | 62.21 | 10 | 3 | 6 | 5.0 | 199.35 | 9 | 97.5% |
| 10 | Dallas, TX | 61.81 | 61 | 24 | 26 | 330.7 | 18.45 | 46 | 96.7% |
| 11 | Seattle, WA | 61.67 | 26 | 11 | 14 | 78.4 | 33.18 | 22 | 96.2% |
| 12 | Great Neck Estates, NY | 61.43 | 18 | 5 | 5 | 2.4 | 756.64 | 14 | 94.4% |
| 13 | Louisville, KY | 61.30 | 30 | 8 | 12 | 57.5 | 52.14 | 25 | 93.3% |
| 14 | Baltimore, MD | 61.16 | 30 | 13 | 16 | 90.3 | 33.23 | 22 | 94.2% |
| 15 | St. Matthews, KY | 61.15 | 13 | 3 | 7 | 11.7 | 110.76 | 12 | 90.4% |
| 16 | Charlotte, NC | 61.13 | 47 | 15 | 22 | 334.3 | 14.06 | 40 | 93.1% |
| 17 | Munster, IN | 61.07 | 18 | 9 | 6 | 7.6 | 237.03 | 12 | 98.6% |
| 18 | Chattanooga, TN | 60.82 | 37 | 10 | 15 | 152.9 | 24.20 | 33 | 94.6% |
| 19 | Webster, TX | 60.75 | 16 | 8 | 8 | 12.2 | 130.73 | 11 | 93.8% |
| 20 | Chicago, IL | 60.64 | 64 | 25 | 18 | 238.2 | 26.86 | 50 | 97.3% |

## Measured local latency

Median milliseconds for 11 warm catalogue calls or the 12 selected territories using a fresh isolated projection cache. Excludes network and rendering.

- Search · 13.09 ms
- Top 20 · 5.66 ms
- 12-market comparison · 6.27 ms
- First territory · 154.84 ms
- Cached territory · 2.74 ms

## Geography coverage

| Level | Searchable | Scored | CMS group-locations | Eligible |
|---|---:|---:|---:|---:|
| city | 2,915 | 1,490 | 174,381 | 8,411 |
| county | 3,122 | 1,949 | 322,624 | 16,327 |
| metro | 392 | 390 | 280,001 | 13,724 |
| postal | 16,987 | 0 | 323,432 | 16,362 |
| state | 56 | 54 | 323,432 | 16,362 |
| zip | 19,771 | 5,754 | 323,432 | 16,362 |

Counts overlap across geographic levels. Search includes ungrouped-only postal labels that may return zero practice locations. The rank table shows up to 50 markets at once. Use the selector to find other locations. Saved and recent markets are local to the browser. Saved account lists remain shared across territories.

## Validation

Every one of the 12 selected territories reconciled eligible sites, distinct groups and high-fit counts with the precomputed aggregates. A separate scope check matched 1,137 eligible sites in California, 371 in the Los Angeles metro, 260 in Los Angeles County, 46 in the Los Angeles postal city and two in ZIP 90210. The first state projection took 2.31 seconds locally.

A single scoped [Census Geocoder](https://geocoding.geo.census.gov/geocoder/) validation covered 26 eligible Seattle sites at 21 normalized streets. It mapped 25 sites. One building returned 98105 for CMS ZIP 98195 and remains unmapped. No automatic nationwide geocoding, live Tavily searches, paid reasoning or routing ran. New territories without cached coordinates default to the list. Only explicitly selected sites go to Census after confirmation.

The regression run passed 125 Python tests with one opt-in provider test skipped, all nine Playwright tests, strict TypeScript and the Next.js production build. Starlette reported a test client deprecation warning. Playwright used an isolated workspace with real CMS records, existing cached geocodes and external research providers disabled. The running application subsequently matched the exported top 20 and returned the same Houston and Seattle counts.

With services stopped, run the following commands for validation.

```sh
FIELDATLAS_TAVILY_LIVE=0 .venv/bin/python -m pytest -q tests/test_markets.py tests/test_workspace.py tests/test_pipeline.py tests/test_research.py tests/test_briefing.py tests/test_discovery.py
make market-report
FIELDATLAS_TAVILY_LIVE=0 FIELDATLAS_ALLOW_PAID_OPENAI=0 make test
NEXT_TELEMETRY_DISABLED=1 FIELDATLAS_ALLOW_PAID_OPENAI=0 make test-e2e
NEXT_TELEMETRY_DISABLED=1 make build
```

[Explorer](outputs/screenshots/market-explorer.png) · [Geographic search](outputs/screenshots/geographic-search.png) · [Comparison](outputs/screenshots/market-comparison.png) · [Seattle](outputs/screenshots/seattle-territory.png) · [Mobile](outputs/screenshots/market-mobile.png)
