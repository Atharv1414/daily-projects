.PHONY: install demo eval check-tools test
VENV ?= .venv

install:
	python3 -m venv $(VENV) && $(VENV)/bin/pip install -e ".[dev]"

demo eval check-tools:
	$(VENV)/bin/fault-desk $@

test:
	$(VENV)/bin/ruff check . && $(VENV)/bin/ruff format --check . && $(VENV)/bin/pytest -q
