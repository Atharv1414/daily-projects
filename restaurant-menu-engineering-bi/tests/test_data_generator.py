from datetime import date

import pandas as pd

from restaurant_menu_engineering_bi import data_generator as dg


def test_same_seed_gives_identical_files(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    kwargs = dict(seed=3, start=date(2026, 3, 1), end=date(2026, 3, 10), scale=0.2)
    dg.generate(a, **kwargs)
    dg.generate(b, **kwargs)
    for name in ("checks.csv", "check_lines.csv", "labour_daily.csv"):
        assert (a / name).read_bytes() == (b / name).read_bytes()


def test_different_seed_changes_data(tmp_path):
    dg.generate(tmp_path / "a", seed=1, start=date(2026, 3, 1), end=date(2026, 3, 5), scale=0.2)
    dg.generate(tmp_path / "b", seed=2, start=date(2026, 3, 1), end=date(2026, 3, 5), scale=0.2)
    assert (tmp_path / "a" / "checks.csv").read_bytes() != (tmp_path / "b" / "checks.csv").read_bytes()


def test_price_list_versions_only_changed_items():
    pl = dg.build_price_list()
    versions = pl.groupby("item_code").size()
    assert set(versions.unique()) <= {1, 2}
    changed = pl[pl["effective_from"] == dg.PRICE_REVIEW_DATE]
    assert len(changed) == (versions == 2).sum() > 0


def test_planted_faults_are_present(raw_lines: pd.DataFrame):
    assert raw_lines["line_id"].duplicated().sum() > 0
    assert (raw_lines["line_status"] == "VOID").sum() > 0
    assert (raw_lines["item_code"] == dg.UNKNOWN_ITEM_CODE).sum() > 0
    comps = raw_lines[raw_lines["is_comp"]]
    assert len(comps) > 0 and (comps["unit_price_inc_vat"] == 0).all()


def test_till_prices_follow_the_review_date(raw_dir):
    lines = pd.read_csv(raw_dir / "check_lines.csv")
    checks = pd.read_csv(raw_dir / "checks.csv", parse_dates=["opened_at"])
    fish = lines[(lines.item_code == "MN01") & ~lines.is_comp].merge(checks, on="check_id")
    after = fish["opened_at"].dt.date >= dg.PRICE_REVIEW_DATE
    assert set(fish.loc[~after, "unit_price_inc_vat"]) == {17.5}
    assert set(fish.loc[after, "unit_price_inc_vat"]) == {18.5}
