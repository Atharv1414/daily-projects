PY ?= python

install:
	$(PY) -m pip install -e ".[dev]"

install-train:
	$(PY) -m pip install -e ".[dev,train]"

experiment:
	repair-dpo run

demo:
	repair-dpo demo

test:
	$(PY) -m pytest -q

lint:
	ruff check . && ruff format --check .

.PHONY: install install-train experiment demo test lint
