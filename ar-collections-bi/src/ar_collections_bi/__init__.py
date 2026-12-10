"""Accounts receivable and collections BI for a UK trade wholesaler.

A seeded synthetic sales ledger is modelled in DuckDB as a star schema with month-end ageing
snapshots. Governed KPIs (DSO, average days delinquent, CEI, ageing) feed a CLI, PNG charts and
an offline interactive credit-control dashboard.
"""

__version__ = "1.0.0"
