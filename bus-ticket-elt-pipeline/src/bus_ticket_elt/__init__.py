"""Bus Ticket Sales ELT Pipeline: depot ticket exports into a DuckDB star schema.

Data contracts, schema-drift detection, control-total reconciliation, inferred
members for late-arriving stops, and idempotent watermark-based incremental loads.
"""

__version__ = "1.0.0"
