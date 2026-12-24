.PHONY: install build summary test lint
install:
	pip install -e ".[dev]"

build:          ## regenerate docs/BUSINESS_CASE.md, docs/BACKLOG.md and docs/charts/
	failure-demand build

summary:
	failure-demand summary

test: lint
	pytest -q

lint:
	ruff check . && ruff format --check .
