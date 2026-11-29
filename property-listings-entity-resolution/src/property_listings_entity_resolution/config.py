"""Settings, read from the environment with sensible defaults (prefix PLER_)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from .models import Source


def _env(name: str, default: str) -> str:
    return os.environ.get(f"PLER_{name}", default)


@dataclass(frozen=True)
class Settings:
    warehouse: Path = field(
        default_factory=lambda: Path(_env("WAREHOUSE", "data/warehouse.duckdb"))
    )
    feeds_dir: Path = field(default_factory=lambda: Path(_env("FEEDS", "data/feeds")))
    # Match weights are log2 odds; above this is a match, between the two goes to review.
    # 14.0 was chosen on the validation seed (7), never on the test seed the README reports.
    match_threshold: float = field(default_factory=lambda: float(_env("MATCH_THRESHOLD", "14.0")))
    review_threshold: float = field(default_factory=lambda: float(_env("REVIEW_THRESHOLD", "3.0")))
    em_iterations: int = field(default_factory=lambda: int(_env("EM_ITERATIONS", "30")))
    # Blocks bigger than this are skipped and logged: one bad key must not cause an O(n^2) blow-up.
    max_block_size: int = field(default_factory=lambda: int(_env("MAX_BLOCK", "400")))
    sorted_neighbourhood_window: int = 6
    # Survivorship: which feed wins for attributes where accuracy matters most.
    source_trust: tuple[Source, ...] = (Source.AGENT, Source.NESTWISE, Source.HOMEFINDER)

    def __post_init__(self) -> None:
        if self.review_threshold > self.match_threshold:
            raise ValueError("review threshold must not exceed match threshold")
        if self.max_block_size < 2:
            raise ValueError("max_block_size must be at least 2")
