"""Settings, overridable with environment variables (PHARMACY_CDC_*)."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, field


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(f"PHARMACY_CDC_{name}")
    if raw is None:
        return default
    value = int(raw)
    if value <= 0:
        raise ValueError(f"PHARMACY_CDC_{name} must be positive, got {value}")
    return value


@dataclass
class Settings:
    poll_size: int = field(default_factory=lambda: _env_int("POLL_SIZE", 2_000))
    chunk_size: int = field(default_factory=lambda: _env_int("CHUNK_SIZE", 1_000))
    apply_batch: int = field(default_factory=lambda: _env_int("APPLY_BATCH", 5_000))
    # Test hook: called between a chunk's SELECT and its high watermark, to simulate writes
    # that race with the snapshot.
    on_chunk_read: Callable[[], None] | None = None
