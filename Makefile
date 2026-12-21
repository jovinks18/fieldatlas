PYTHON ?= python3.11
PY = .venv/bin/python
TARGET ?= orthopedic
export INPUT TARGET
.PHONY: setup fetch ingest audit verify shortlist test
setup:
	$(PYTHON) -m venv .venv
	$(PY) -m pip install -r requirements.txt
fetch ingest audit verify shortlist:
	$(PY) -m fieldatlas $@
test:
	$(PY) -m pytest -q

CONFIG ?= config/scoring.toml
EVIDENCE ?= config/evidence.json
export CONFIG EVIDENCE
.PHONY: score intelligence scenarios
score intelligence scenarios:
	$(PY) -m fieldatlas.intelligence $@

export RUN_ID
.PHONY: replay
replay:
	$(PY) -m fieldatlas.intelligence replay

.PHONY: geocode geocode-audit
geocode:
	$(PY) -m fieldatlas.geocode
geocode-audit:
	$(PY) -m fieldatlas.geocode audit

.PHONY: web-setup api web dev build test-e2e
web-setup:
	cd web && npm ci
api:
	$(PY) -m uvicorn fieldatlas.workspace.api:app --host 127.0.0.1 --port 8000
web:
	cd web && npm run dev
dev:
	$(PY) -m fieldatlas.workspace.dev
build:
	cd web && npm run typecheck && npm run build
test-e2e:
	cd web && npm test

.PHONY: research-baseline geocode-recover research-pilot research-report
research-baseline:
	$(PY) -m fieldatlas.research.quality
geocode-recover:
	$(PY) -m fieldatlas.research.quality recover
	$(PY) -m fieldatlas.geocode audit
research-pilot:
	$(PY) -m fieldatlas.research pilot
research-report:
	$(PY) -m fieldatlas.research report

.PHONY: integrations tavily-check discovery-pilot discovery-report provider-usage test-tavily-live
integrations:
	$(PY) -m fieldatlas.discovery settings
tavily-check:
	$(PY) -m fieldatlas.discovery check
discovery-pilot:
	$(PY) -m fieldatlas.discovery pilot
discovery-report:
	$(PY) -m fieldatlas.discovery report
provider-usage:
	$(PY) -m fieldatlas.discovery usage
test-tavily-live:
	@echo "Opt-in Tavily usage validation only, estimated 0 search credits"
	FIELDATLAS_TAVILY_LIVE=1 $(PY) -m pytest -q tests/test_discovery.py -k live_validation

.PHONY: consolidate
consolidate:
	$(PY) -m fieldatlas.research.consolidation_report

.PHONY: markets market-geography market-index market-scores market-report
market-geography:
	$(PY) -m fieldatlas.markets.geography
market-index: market-geography
	$(PY) -m fieldatlas.markets.index
market-scores:
	$(PY) -m fieldatlas.markets.scores
markets: market-index
market-report:
	$(PY) -m fieldatlas.markets.report

.PHONY: roads-setup roads route-benchmark
roads-setup:
	python3.12 -m venv data/road-env
	data/road-env/bin/python -m pip install --only-binary=:all: pyvalhalla==3.9.3
roads:
	data/road-env/bin/python fieldatlas/planning/roads.py build
route-benchmark:
	$(PY) -m fieldatlas.planning.benchmark
