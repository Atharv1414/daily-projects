.PHONY: install api web test test-mysql contract e2e lint screenshots
VENV ?= .venv

install:
	python3 -m venv $(VENV) && $(VENV)/bin/pip install -e "api[dev]"
	cd web && npm ci

api:            ## API on :8000 with seeded demo data (SQLite file ashgrove.db)
	cd api && ../$(VENV)/bin/ashgrove serve

web:            ## Vite dev server on :5173, proxying /api to :8000
	cd web && npm run dev

contract:       ## re-record contract/contract.json from the API
	cd api && ../$(VENV)/bin/ashgrove export-contract

lint:
	cd api && ../$(VENV)/bin/ruff check . && ../$(VENV)/bin/ruff format --check .
	cd web && npm run lint

test: lint
	cd api && ../$(VENV)/bin/pytest -q
	cd web && npm test && npm run build

test-mysql:     ## the same API tests plus the MySQL-only ones, on a throwaway server
	cd api && PATH=../$(VENV)/bin:$$PATH ./scripts/with-mysql.sh pytest -q

e2e:
	cd web && npm run e2e

screenshots:
	cd web && SCREENSHOTS=1 npx playwright test -g screenshots --project desktop
