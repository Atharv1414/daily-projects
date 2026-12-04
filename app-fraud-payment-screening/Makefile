.PHONY: build test format run bench demo

build:
	dotnet restore && dotnet build --no-restore -c Release -warnaserror

test: build
	dotnet test --no-build -c Release

format:
	dotnet format

run:
	dotnet run --project src/Screening.Api

bench:
	dotnet run -c Release --project src/Screening.Bench -- 5000 42

demo:
	./scripts/demo.sh
