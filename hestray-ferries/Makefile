.PHONY: install api web test test-mysql e2e contract measure
install:
	cd api && pip install -e ".[dev]"
	cd web && npm ci
api:
	cd api && hestray seed && hestray serve
web:
	cd web && npm run dev
test:
	cd api && ruff check . && ruff format --check . && pytest -q
	cd web && npm run lint && npm test && npm run build
test-mysql:
	cd api && ./scripts/with-mysql.sh pytest -q
e2e:
	cd web && npm run e2e
contract:
	cd api && hestray contract
measure:
	cd api && hestray measure
