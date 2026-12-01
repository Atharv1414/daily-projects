.PHONY: install test lint simulate clean

install:
	pip install -e ".[dev]"

test:
	pytest -q

lint:
	ruff check . && ruff format --check .

simulate:
	ae-mlops simulate --reports reports

clean:
	rm -rf artifacts .pytest_cache .ruff_cache
