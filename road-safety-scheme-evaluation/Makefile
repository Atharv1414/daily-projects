.PHONY: install data report validate test lint

install:
	pip install -e ".[dev]"

data:
	road-safety generate

report:
	road-safety report

validate:
	road-safety validate --worlds 200

test:
	pytest -q

lint:
	ruff check . && ruff format --check .
