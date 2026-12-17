.PHONY: build test run compare events bench format format-check clean
CLANG_FORMAT ?= /tmp/daily-projects-venv/bin/clang-format
SOURCES := $(shell find include src apps tests -name '*.cpp' -o -name '*.hpp')

build:
	cmake --preset release && cmake --build --preset release

test:
	cmake --preset dev && cmake --build --preset dev && ctest --preset dev

run: build
	./build/release/catloss run --years 100000

compare: build
	./build/release/catloss compare --years 100000

events: build
	./build/release/catloss events

bench: build
	./build/release/catloss bench

format:
	$(CLANG_FORMAT) -i $(SOURCES)

format-check:
	$(CLANG_FORMAT) --dry-run --Werror $(SOURCES)

clean:
	rm -rf build
