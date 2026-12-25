import pandas as pd
import pytest

from leisure_membership_pricing.pipeline import Results, run


@pytest.fixture(scope="session")
def results() -> Results:
    return run(n_boot=2000)


def make_spells(rows: list[tuple]) -> pd.DataFrame:
    """Clean spells from (member_id, centre, tier, start, end, status) tuples."""
    df = pd.DataFrame(rows, columns=["member_id", "centre", "tier", "start", "end", "status"])
    df["start"] = pd.to_datetime(df["start"])
    df["end"] = pd.to_datetime(df["end"])
    df.insert(0, "spell_id", [f"S{i}" for i in range(len(df))])
    return df
