.PHONY: install demo eval attacks test
VENV ?= .venv

install:
	python3 -m venv $(VENV) && $(VENV)/bin/pip install -e ".[dev]"

demo eval attacks:
	$(VENV)/bin/wage-audit $@

test:
	$(VENV)/bin/ruff check . && $(VENV)/bin/ruff format --check . && $(VENV)/bin/pytest -q
