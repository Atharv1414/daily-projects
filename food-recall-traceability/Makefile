.PHONY: test bench lint
PG_BIN ?= /opt/homebrew/opt/postgresql@17/bin

test:
	PG_BIN=$(PG_BIN) ./scripts/test.sh

bench:
	PG_BIN=$(PG_BIN) ./scripts/bench.sh

lint:
	sqlfluff lint db tests
