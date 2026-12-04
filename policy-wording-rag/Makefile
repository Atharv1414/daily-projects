.PHONY: install lint test eval

install:
	pip install -e ".[dev]"

lint:
	ruff check . && ruff format --check .

test:
	pytest -q

eval:
	policy-rag eval
