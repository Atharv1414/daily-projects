.PHONY: install api web test test-mysql contract e2e screenshots
VENV ?= .venv
BIN := $(CURDIR)/$(VENV)/bin

install:
	python3 -m venv $(VENV) && $(BIN)/pip install -e "api[dev]"
	cd web && npm ci

api:            ## API on :8000 with a seeded diary (SQLite unless DATABASE_URL is set)
	cd api && $(BIN)/wrenfield serve

web:            ## the site on :5173; uses the API if it is running, and an in-browser demo if not
	cd web && npm run dev

contract:       ## rewrite the shared examples after changing the diary's rules
	cd api && $(BIN)/wrenfield contract ../contract/contract.json

test:
	cd api && $(BIN)/ruff check . && $(BIN)/ruff format --check . && $(BIN)/pytest -q
	cd web && npm run lint && npm test && npm run build

test-mysql:     ## the API tests again on a throwaway MySQL, with the race tests
	cd api && PATH=$(BIN):$$PATH ./scripts/with-mysql.sh pytest -q

e2e:
	cd web && npm run e2e

screenshots:
	cd web && SCREENSHOTS=1 npx playwright test -g screenshots
