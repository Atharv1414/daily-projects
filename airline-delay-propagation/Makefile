.PHONY: install build lint fix charts seeds clean
VENV ?= .venv

install:
	python3.13 -m venv $(VENV) && $(VENV)/bin/pip install -r requirements.txt matplotlib

build:
	$(VENV)/bin/dbt build --profiles-dir .

lint:
	$(VENV)/bin/sqlfluff lint models tests

fix:
	$(VENV)/bin/sqlfluff fix models tests

charts:
	$(VENV)/bin/python scripts/make_charts.py

seeds:
	python3 scripts/build_seeds.py

clean:
	rm -rf target logs
