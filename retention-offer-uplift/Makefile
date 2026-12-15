.PHONY: install test lint run robustness
install:
	pip install -e ".[dev]"
test:
	pytest -q
lint:
	ruff check . && ruff format --check .
run:
	retention-uplift run
robustness:
	retention-uplift robustness
