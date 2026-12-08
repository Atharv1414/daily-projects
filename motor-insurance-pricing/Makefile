.PHONY: install test lint format run data clean
PY ?= python3

install:
	$(PY) -m pip install -e ".[dev]"

test:
	pytest -q

lint:
	ruff check . && ruff format --check .

format:
	ruff format . && ruff check . --fix

run:
	motor-pricing run --out reports

data:
	motor-pricing data --out data

clean:
	rm -rf .pytest_cache .ruff_cache .hypothesis data
