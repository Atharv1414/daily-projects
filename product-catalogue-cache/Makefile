.PHONY: build test bench compare demo repl format format-check clean
CLANG_FORMAT ?= /tmp/daily-projects-venv/bin/clang-format
SOURCES := $(shell find include src apps tests bench -name '*.cpp' -o -name '*.hpp')

build:
	cmake --preset release && cmake --build --preset release

test:
	cmake --preset dev && cmake --build --preset dev && ctest --preset dev

bench:
	cmake --preset release -DBUILD_BENCHMARKS=ON && cmake --build --preset release
	./build/release/pcc_bench

compare: build
	./build/release/pcc compare --capacity-pct 1
	./build/release/pcc compare --capacity-pct 5

demo: build
	./build/release/pcc demo

repl: build
	./build/release/pcc repl

format:
	$(CLANG_FORMAT) -i $(SOURCES)

format-check:
	$(CLANG_FORMAT) --dry-run --Werror $(SOURCES)

clean:
	rm -rf build
