from hypothesis import given, settings
from hypothesis import strategies as st

from ae_admission_mlops.fingerprint import fingerprint


def test_fingerprint_ignores_row_order(month_clean):
    shuffled = month_clean.sample(frac=1.0, random_state=1)
    assert fingerprint(shuffled).sha256 == fingerprint(month_clean).sha256


def test_fingerprint_changes_when_one_value_changes(month_clean):
    changed = month_clean.copy()
    changed.loc[changed.index[10], "age"] = changed.loc[changed.index[10], "age"] + 1
    assert fingerprint(changed).sha256 != fingerprint(month_clean).sha256


def test_fingerprint_changes_when_a_row_is_dropped(month_clean):
    assert fingerprint(month_clean.iloc[1:]).sha256 != fingerprint(month_clean).sha256


def test_fingerprint_records_months_and_rows(month_clean):
    fp = fingerprint(month_clean)
    assert fp.rows == len(month_clean)
    assert fp.months == ("2025-06",)
    assert len(fp.short) == 12


@settings(max_examples=25, deadline=None)
@given(seed=st.integers(min_value=0, max_value=10_000))
def test_any_shuffle_keeps_the_fingerprint(month_clean, seed):
    subset = month_clean.iloc[:300]
    assert fingerprint(subset.sample(frac=1.0, random_state=seed)) == fingerprint(subset)
