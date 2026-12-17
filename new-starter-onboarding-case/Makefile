.PHONY: install build summary test lint
VENV ?= .venv

install:
	python3 -m venv $(VENV) && $(VENV)/bin/pip install -e ".[dev]"

build:      ## run the analysis and regenerate docs/BUSINESS_CASE.md, BACKLOG.md and charts
	$(VENV)/bin/onboarding-case build

summary:
	$(VENV)/bin/onboarding-case summary

lint:
	$(VENV)/bin/ruff check . && $(VENV)/bin/ruff format --check .

test: lint
	$(VENV)/bin/pytest -q
