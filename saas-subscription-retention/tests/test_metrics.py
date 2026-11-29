import pytest
from conftest import snap

from saas_retention.metrics import mrr_movements, revenue_retention


def test_movement_buckets_on_hand_built_example():
    s = snap(
        [
            ("A", "2025-01", 100),
            ("A", "2025-02", 150),  # expansion 50
            ("B", "2025-01", 200),
            ("B", "2025-02", 120),  # contraction 80
            ("C", "2025-01", 50),  # churn 50
            ("D", "2025-02", 70),  # new 70
            ("E", "2025-01", 30),
            ("E", "2025-03", 30),  # churn Feb, reactivation Mar
        ]
    )
    m = mrr_movements(s)
    feb = m.loc["2025-02-01"]
    assert (feb["new"], feb["expansion"], feb["contraction"], feb["churn"]) == (70, 50, 80, 80)
    assert m.loc["2025-03-01", "reactivation"] == 30
    assert feb["churned_logos"] == 2 and feb["logo_churn_rate"] == pytest.approx(2 / 4)


def test_movements_reconcile(data):
    m = mrr_movements(data.snapshots)
    bridge = m["opening"] + m["new"] + m["reactivation"] + m["expansion"] - m["contraction"] - m["churn"]
    assert bridge.values == pytest.approx(m["closing"].values)


def test_nrr_and_grr():
    s = snap([("A", "2024-01", 100), ("A", "2024-02", 130), ("B", "2024-01", 100)])
    r = revenue_retention(s, lookback=1).iloc[0]
    assert r["nrr"] == pytest.approx(0.65)
    assert r["grr"] == pytest.approx(0.50)


def test_grr_never_exceeds_nrr(data):
    r = revenue_retention(data.snapshots)
    assert (r["grr"] <= r["nrr"] + 1e-12).all()
    assert (r["grr"] <= 1).all()
