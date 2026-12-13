.PHONY: install build lint fix charts big clean
VENV ?= .venv

install:
	python3.13 -m venv $(VENV) && $(VENV)/bin/pip install -r requirements.txt pandas matplotlib

build:
	$(VENV)/bin/dbt build --profiles-dir .

lint:
	$(VENV)/bin/sqlfluff lint models tests analyses

fix:
	$(VENV)/bin/sqlfluff fix models tests analyses

charts:
	$(VENV)/bin/python scripts/make_charts.py

big:
	time $(VENV)/bin/dbt build --profiles-dir . --vars '{claim_count: 500000}'

clean:
	rm -rf target logs
