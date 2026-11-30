"""Tiered API Rate Limiter.

Plan-based, cost-weighted rate limiting for a public REST API: five algorithms
(fixed window, sliding log, sliding counter, token bucket, GCRA), atomic multi-rule
checks over in-memory or SQLite state, and a FastAPI integration with standard headers.
"""

__version__ = "1.0.0"
