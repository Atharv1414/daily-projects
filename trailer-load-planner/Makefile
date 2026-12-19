.PHONY: build test demo bench format format-check clean
CLANG_FORMAT ?= /tmp/daily-projects-venv/bin/clang-format
SOURCES := $(shell find include src apps tests -name '*.cpp' -o -name '*.hpp')

build:
	cmake --preset release && cmake --build --preset release

test:
	cmake --preset dev && cmake --build --preset dev && ctest --preset dev

demo: build
	./build/release/tlp generate --seed 2026 --drops 5 --fill 1.05 --out build/manifest.csv
	./build/release/tlp plan build/manifest.csv --svg docs/load-plan.svg --csv build/plan.csv

bench: build
	./build/release/tlp bench

format:
	$(CLANG_FORMAT) -i $(SOURCES)

format-check:
	$(CLANG_FORMAT) --dry-run --Werror $(SOURCES)

clean:
	rm -rf build
