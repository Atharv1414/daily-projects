# Steepside Cargo Co-op API

FastAPI service for the invented Steepside cargo-bike courier: quotes, slots, idempotent bookings, rider dispatch with `SKIP LOCKED`, tracking and window-function stats. See the [project README](../README.md) and [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md).

```bash
pip install -e ".[dev]" && steepside serve     # http://127.0.0.1:8000/docs
pytest -q                                      # SQLite
./scripts/with-mysql.sh pytest -q              # MySQL 8.4
```
