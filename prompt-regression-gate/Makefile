.PHONY: install lint test demo benchmark agreement reports

install:
	pip install -e ".[dev]"

lint:
	ruff check . && ruff format --check .

test:
	pytest -q

demo:
	prompt-gate check v1-baseline v2-concise --report reports/gate-v2-concise.md || true
	prompt-gate check v1-baseline v3-reworded --report reports/gate-v3-reworded.md
	prompt-gate check v1-baseline v4-customer-first --report reports/gate-v4-customer-first.md || true

benchmark:
	prompt-gate benchmark
	prompt-gate benchmark --seed 1 --report reports/benchmark-heldout-seed1.md

agreement:
	prompt-gate agreement

reports: demo benchmark agreement
