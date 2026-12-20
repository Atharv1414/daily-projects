.PHONY: install build lint fix dashboard incremental clean
VENV ?= .venv

install:
	python3.13 -m venv $(VENV) && $(VENV)/bin/pip install -r requirements.txt

build:
	$(VENV)/bin/dbt build --profiles-dir . --full-refresh

lint:
	$(VENV)/bin/sqlfluff lint models tests analyses

fix:
	$(VENV)/bin/sqlfluff fix models tests analyses

dashboard:
	$(VENV)/bin/python scripts/build_dashboard.py

incremental:
	DBT=$(VENV)/bin/dbt PYTHON=$(VENV)/bin/python ./scripts/check_incremental.sh

clean:
	rm -rf target logs
