"""Dataset fingerprints: a short, stable identity for exactly which rows a model saw.

The fingerprint hashes a canonical form of the data (columns sorted by name, rows sorted by
attendance id, values rendered with fixed precision), so it does not change if the extract is
re-ordered, but changes if any value, row or column changes.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class Fingerprint:
    sha256: str
    rows: int
    columns: tuple[str, ...]
    months: tuple[str, ...]

    @property
    def short(self) -> str:
        return self.sha256[:12]


def fingerprint(frame: pd.DataFrame, key: str = "attendance_id") -> Fingerprint:
    columns = tuple(sorted(frame.columns))
    canonical = frame.sort_values(key, kind="stable")[list(columns)]
    digest = hashlib.sha256()
    digest.update("|".join(f"{c}:{canonical[c].dtype}" for c in columns).encode())
    hashed = pd.util.hash_pandas_object(canonical, index=False).to_numpy()
    digest.update(hashed.tobytes())
    months = tuple(sorted(frame["month"].unique())) if "month" in frame else ()
    return Fingerprint(digest.hexdigest(), len(frame), columns, months)
