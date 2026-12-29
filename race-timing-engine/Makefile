.PHONY: build test run audit bench archive format format-check clean
CLANG_FORMAT ?= /tmp/daily-projects-venv/bin/clang-format
SOURCES := $(shell find include src apps tests -name '*.cpp' -o -name '*.hpp')

build:
	cmake --preset release && cmake --build --preset release

test:
	cmake --preset dev && cmake --build --preset dev && ctest --preset dev

run: build
	./build/release/marshgate time

audit: build
	./build/release/marshgate audit

bench: build
	./build/release/marshgate bench

archive: build
	./build/release/marshgate archive

format:
	$(CLANG_FORMAT) -i $(SOURCES)

format-check:
	$(CLANG_FORMAT) --dry-run --Werror $(SOURCES)

clean:
	rm -rf build
