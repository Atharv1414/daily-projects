"""Settings, read from the environment so nothing secret lives in the code."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

DEFAULT_MODEL = "claude-sonnet-5-5"
DATA_DIR = Path(__file__).resolve().parents[2] / "data"


@dataclass(frozen=True)
class Settings:
    model: str = field(default_factory=lambda: os.environ.get("AGENT_MODEL", DEFAULT_MODEL))
    max_steps: int = 24
    max_extraction_attempts: int = 3
    # A line is "overcharged" only when it is more than this above the expected charge.
    tolerance: Decimal = Decimal("1.00")
    # Invoices above this need a second approver even when the audit is clean.
    dual_approval_over: Decimal = Decimal("5000.00")
    # USD per million tokens (input, output) used for the cost estimate in traces.
    price_per_mtok: tuple[float, float] = (3.0, 15.0)
    data_dir: Path = DATA_DIR
