.PHONY: install lint test eval demo data

install:
	pip install -e ".[dev]"

lint:
	ruff check . && ruff format --check .

test:
	pytest -q

eval:
	python -m freight_invoice_audit eval --report reports/eval.html --json reports/eval-metrics.json

demo:
	python -m freight_invoice_audit audit data/invoices/INV-002.txt --demo

data:
	python -m freight_invoice_audit generate
