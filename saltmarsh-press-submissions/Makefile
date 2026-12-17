.PHONY: install api web test contract e2e lint screenshots
VENV ?= .venv

install:
	python3 -m venv $(VENV) && $(VENV)/bin/pip install -e "api[dev]"
	cd web && npm ci

api:            ## in-memory API with eighteen months of invented submissions on :8000
	cd api && ../$(VENV)/bin/saltmarsh serve

web:            ## Vite dev server on :5173, proxying /api to :8000
	cd web && npm run dev

contract:       ## re-record contract/examples.json from the seeded API
	cd api && ../$(VENV)/bin/saltmarsh export-contract

lint:
	cd api && ../$(VENV)/bin/ruff check . && ../$(VENV)/bin/ruff format --check .
	cd web && npm run lint

test: lint
	cd api && ../$(VENV)/bin/pytest -q
	cd web && npm test && npm run build

e2e:
	cd web && npm run e2e

screenshots:
	cd web && SCREENSHOTS=1 npx playwright test -g screenshots --project desktop
