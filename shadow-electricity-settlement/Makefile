DBT = .venv/bin/dbt
export DBT_SEND_ANONYMOUS_USAGE_STATS = false
export PATH := $(CURDIR)/.venv/bin:$(PATH)

.PHONY: install build lint incremental claims charts

install:
	python3.13 -m venv .venv
	.venv/bin/pip install -r requirements.txt matplotlib

build:
	$(DBT) build --profiles-dir .

lint:
	.venv/bin/sqlfluff lint models tests analyses

incremental:
	./scripts/check_incremental.sh

claims:
	$(DBT) show --profiles-dir . --select claims_worth_sending --limit 50

charts:
	.venv/bin/python scripts/charts.py
