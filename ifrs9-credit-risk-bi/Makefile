.PHONY: install check dashboard test lint
VENV ?= .venv

install:
	python3 -m venv $(VENV) && $(VENV)/bin/pip install -e ".[dev]"

check:          ## build the warehouse in memory and run every control
	$(VENV)/bin/ifrs9 check

dashboard:      ## write reports/<user>.html
	$(VENV)/bin/ifrs9 dashboard

lint:
	$(VENV)/bin/ruff check . && $(VENV)/bin/ruff format --check .

test: lint
	$(VENV)/bin/pytest -q
