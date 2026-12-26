.PHONY: install demo eval crash-test slips test
VENV ?= .venv

install:
	python3 -m venv $(VENV) && $(VENV)/bin/pip install -e ".[dev]"

demo eval crash-test slips:
	$(VENV)/bin/probate-agent $@

test:
	$(VENV)/bin/ruff check . && $(VENV)/bin/ruff format --check . && $(VENV)/bin/pytest -q
