.PHONY: build test measure format
build:
	cmake --preset release && cmake --build --preset release
test:
	cmake --preset dev && cmake --build --preset dev && ctest --preset dev
measure: build
	./build/release/sifter measure --documents 100000
format:
	find src apps include tests -name '*.?pp' | xargs clang-format -i
