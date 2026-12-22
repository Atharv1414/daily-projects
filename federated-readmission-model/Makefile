PYTHON ?= python

.PHONY: test lint compare attack secure figures

test:
	$(PYTHON) -m pytest -q

lint:
	ruff check . && ruff format --check .

compare:
	fedreadmit compare --out reports

attack:
	fedreadmit attack

secure:
	fedreadmit secure

figures: compare
	fedreadmit figures
