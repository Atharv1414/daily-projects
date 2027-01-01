.PHONY: install test lint study charts demo
install:
	pip install -e ".[dev]"
test:
	pytest -q
lint:
	ruff check . && ruff format --check .
demo:
	shop-search demo
study:
	pip install -e ".[train]" && shop-search study
charts:
	shop-search charts
