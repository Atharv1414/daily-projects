.PHONY: install api web test test-mysql e2e contract bench shots
install:
	cd api && pip install -e ".[dev]"
	cd web && npm ci
api:
	cd api && python -m brindlecombe_fibre.cli serve
web:
	cd web && npm run dev
test:
	cd api && ruff check . && ruff format --check . && pytest -q
	cd web && npm run lint && npm test && npm run build
test-mysql:
	cd api && ./scripts/with-mysql.sh pytest -q
e2e:
	cd web && PW_CHANNEL=chrome npm run e2e
contract:
	cd api && python -m brindlecombe_fibre.cli contract
bench:
	cd api && python -m brindlecombe_fibre.cli bench
shots:
	cd web && SHOTS=1 PW_CHANNEL=chrome npx playwright test -g screenshots
