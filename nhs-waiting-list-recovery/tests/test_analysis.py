import pandas as pd
import pytest

from rtt_recovery import analysis as A
from rtt_recovery import data as D
from rtt_recovery import warehouse as W


def test_trust_target_rule():
    assert A._target(0.50, "points") == 0.65  # floor
    assert A._target(0.62, "points") == pytest.approx(0.69)
    assert A._target(0.62, "relative") == pytest.approx(0.6634)
    assert A._target(0.97, "points") == 1.0


def test_status_labels():
    t = A.trust_targets()
    for _, r in t.iterrows():
        if r["pct_18"] >= r["target"]:
            assert r["status"] == "Met"
        elif r["change_since_baseline"] <= 0:
            assert r["status"] == "Going backwards"
        else:
            assert r["status"] in ("On track", "Behind")
    assert (t["gap_pathways"] >= 0).all()
    assert (t["waiting"] >= A.MIN_LIST).all()


def test_headline_gap_matches_definition():
    h = A.headline()
    assert h["gap_to_70_pathways"] == pytest.approx(0.70 * h["waiting"] - h["pct_18"] * h["waiting"], abs=1)


def test_pareto_and_specialty_shares():
    p = A.pareto()
    assert 0 < p["trusts_for_half"] < p["trusts_with_gap"]
    assert p["curve"][-1] == pytest.approx(1.0)
    s = A.specialties()
    assert s["share_of_gap"].sum() == pytest.approx(1.0)
    assert s["waiting"].sum() == D.national().loc[D.latest(), "waiting"]


def test_funnel_allows_for_real_variation():
    f = A.funnel()
    assert f["tau"] > 0
    assert f["below_998"] + f["above_998"] < f["outside_998_plain"]
    assert all(lo < f["p"] < hi for lo, hi in zip(f["lo998"], f["hi998"], strict=True))


@pytest.mark.parametrize("view", W.VIEWS)
def test_sql_views_run(view):
    assert len(W.query(f"SELECT * FROM {view}")) > 0


def test_sql_matches_python():
    n = W.query("SELECT * FROM national").set_index("month")
    py = D.national()
    pd.testing.assert_series_equal(n["pct_18"], py["pct_18"], check_names=False)
    pd.testing.assert_series_equal(
        n["other_removals"].dropna(), py["other_removals"].dropna(), check_names=False, check_dtype=False
    )
    s = W.query("SELECT * FROM specialty_latest").set_index("specialty")
    ps = A.specialties()
    assert s.loc[ps.index, "gap_to_70"].tolist() == ps["gap_to_70"].tolist()
    par = W.query("SELECT * FROM trust_gap_pareto WHERE type = 'NHS trust'")
    assert par["gap_pathways"].sum() == A.pareto(A.trust_targets().query("type == 'NHS trust'"))["gap_total"]
    icb = W.query("SELECT * FROM icb_latest").set_index("icb")
    assert icb["pct_18"].to_dict() == pytest.approx(A.icbs()["pct_18"].to_dict())


def test_warehouse_cannot_read_files():
    with pytest.raises(Exception, match="disabled"):
        W.query("SELECT * FROM read_csv('data/providers.csv')")


def test_spotlight_specialties():
    s = A.spotlight().set_index("name")
    assert set(s.index) == {"Neurology", "Dermatology", "Rheumatology"}
    assert (s["pct_18"].between(0.4, 0.95)).all()
