.PHONY: build test simulate bench show format format-check clean
CLANG_FORMAT ?= /tmp/daily-projects-venv/bin/clang-format
SOURCES := $(shell find include src apps tests -name '*.cpp' -o -name '*.hpp')

build:
	cmake --preset release && cmake --build --preset release

test:
	cmake --preset dev && cmake --build --preset dev && ctest --preset dev

simulate: build
	./build/release/rte simulate

bench: build
	./build/release/rte bench

show: build
	./build/release/rte show 81.2.64.9 91.210.0.9 8.8.8.8 10.1.1.1

format:
	$(CLANG_FORMAT) -i $(SOURCES)

format-check:
	$(CLANG_FORMAT) --dry-run --Werror $(SOURCES)

clean:
	rm -rf build
