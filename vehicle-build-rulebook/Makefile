.PHONY: build test check bench format format-check clean
CLANG_FORMAT ?= clang-format
SOURCES := $(shell find include src apps tests -name '*.cpp' -o -name '*.hpp')

build:
	cmake --preset release && cmake --build --preset release

test:           ## debug build with AddressSanitizer and UBSan
	cmake --preset dev && cmake --build --preset dev && ctest --preset dev

check: build    ## the sample rulebook, with proofs
	./build/release/rulebook check data/harrock_carrier.rules --prove

bench: build
	./build/release/rulebook bench

format:
	$(CLANG_FORMAT) -i $(SOURCES)

format-check:
	$(CLANG_FORMAT) --dry-run --Werror $(SOURCES)

clean:
	rm -rf build
