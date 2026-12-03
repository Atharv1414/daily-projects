# Wendlecombe Food Bank API

FastAPI + MongoDB service behind the Wendlecombe Food Bank site: idempotent donation intake,
first-expiry-first-out stock allocation with conditional updates, referral vouchers with a
coordinator review rule, parcel packing with compensating rollback, and weekly impact figures.

```bash
pip install -e ".[dev]"
wfb serve            # in-memory (mongomock) with twelve weeks of seeded history
MONGO_URL=mongodb://localhost:27017 WFB_VOLUNTEER_TOKENS=... WFB_COORDINATOR_TOKENS=... wfb serve
pytest -q            # real-MongoDB tests run when MONGO_URL is set
```

See the project [README](../README.md) and [architecture notes](../docs/ARCHITECTURE.md).
