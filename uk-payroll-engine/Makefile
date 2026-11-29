.PHONY: build test format run bench

build:
	dotnet restore && dotnet build --no-restore -c Release -warnaserror

test: build
	dotnet test --no-build -c Release

format:
	dotnet format

run:
	dotnet run --project src/Payroll.Api

bench:
	dotnet run -c Release --project src/Payroll.Bench -- 2000 42
