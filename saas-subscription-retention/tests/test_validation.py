import pandas as pd
import pytest

from saas_retention.validation import DataQualityError, validate


def test_missing_columns_rejected(data):
    with pytest.raises(DataQualityError, match="missing columns"):
        validate(data.accounts.drop(columns=["plan"]), data.snapshots)


def test_duplicates_and_negative_mrr_rejected(data):
    bad = pd.concat([data.snapshots, data.snapshots.head(1)])
    bad.iloc[0, bad.columns.get_loc("mrr")] = -5
    with pytest.raises(DataQualityError) as exc:
        validate(data.accounts, bad)
    assert "duplicate account-month" in str(exc.value)
    assert "negative MRR" in str(exc.value)


def test_orphan_snapshots_rejected(data):
    with pytest.raises(DataQualityError, match="not in accounts"):
        validate(data.accounts.iloc[1:], data.snapshots)
