"""Which assumptions matter? One-at-a-time sensitivity (tornado) for the two headline estimates."""

from __future__ import annotations

from collections.abc import Callable

import pandas as pd

from gta6_launch import money as M
from gta6_launch.assumptions import ASSUMPTIONS, scenario

OUTPUTS: dict[str, Callable[[dict[str, float]], float]] = {
    "take_two": lambda p: M.split(p).take_two,
    "creators": lambda p: M.streaming(p).creators_total,
}


def tornado(output: str) -> pd.DataFrame:
    """Move each assumption to its low and high value, everything else at base; sort by the size of the swing."""
    fn = OUTPUTS[output]
    base = scenario("base")
    centre = fn(base)
    rows = []
    for key, a in ASSUMPTIONS.items():
        lo, hi = fn({**base, key: a.low}), fn({**base, key: a.high})
        if lo == centre and hi == centre:
            continue  # this assumption does not feed this output
        rows.append({"assumption": key, "at_low": lo, "at_high": hi, "swing": abs(hi - lo), "base": centre})
    return pd.DataFrame(rows).sort_values("swing", ascending=False).reset_index(drop=True)
