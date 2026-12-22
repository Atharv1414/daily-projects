.PHONY: build test run recall filters churn format format-check clean
CLANG_FORMAT ?= /tmp/daily-projects-venv/bin/clang-format
SOURCES := $(shell find include src apps tests -name '*.cpp' -o -name '*.hpp')

build:
	cmake --preset release && cmake --build --preset release

test:
	cmake --preset dev && cmake --build --preset dev && ctest --preset dev

run: build
	./build/release/pvs search --max-price 120 --in-stock

recall: build
	./build/release/pvs recall

filters: build
	./build/release/pvs filters

churn: build
	./build/release/pvs churn

format:
	$(CLANG_FORMAT) -i $(SOURCES)

format-check:
	$(CLANG_FORMAT) --dry-run --Werror $(SOURCES)

clean:
	rm -rf build
