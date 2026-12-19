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
