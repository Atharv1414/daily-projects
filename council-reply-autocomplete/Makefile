PY ?= python

install:
	$(PY) -m pip install -e ".[dev]"

install-train:
	$(PY) -m pip install -e ".[dev,train]"

train:
	reply-autocomplete train

evaluate:
	reply-autocomplete evaluate

demo:
	reply-autocomplete demo

test:
	$(PY) -m pytest -q

lint:
	ruff check . && ruff format --check .

.PHONY: install install-train train evaluate demo test lint
