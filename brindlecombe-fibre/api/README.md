# Brindlecombe Fibre API

FastAPI + SQLAlchemy service behind the Brindlecombe Fibre pledge site. See the project
[README](../README.md) for the full write-up.

```bash
pip install -e ".[dev]"
pytest -q                          # SQLite
./scripts/with-mysql.sh pytest -q  # plus the MySQL-only concurrency tests
brindlecombe serve                 # http://127.0.0.1:8000/docs
```
