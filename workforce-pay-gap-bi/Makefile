.PHONY: install build validate gpg dashboard test lint
VENV ?= .venv

install:
	python3 -m venv $(VENV) && $(VENV)/bin/pip install -e ".[dev]"

build:      ## generate data, build the DuckDB warehouse, print sizes and timings
	$(VENV)/bin/wpg build

validate:   ## structural and reconciliation checks (exit 1 on failure)
	$(VENV)/bin/wpg validate

gpg:        ## the statutory gender pay gap report
	$(VENV)/bin/wpg gpg

dashboard:  ## HTML dashboards for two users plus the README charts
	$(VENV)/bin/wpg dashboard --as exec.ceo
	$(VENV)/bin/wpg dashboard --as mgr.calder-park

lint:
	$(VENV)/bin/ruff check . && $(VENV)/bin/ruff format --check .

test: lint
	$(VENV)/bin/pytest -q
