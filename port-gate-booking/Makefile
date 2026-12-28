.PHONY: build test demo simulate bugs bench

build:
	dotnet build -c Release

test:
	dotnet test -c Release

demo simulate bugs bench: build
	dotnet run -c Release --no-build --project src/Quayside.Cli -- $@
