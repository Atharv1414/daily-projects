import pytest

from rtt_recovery import options as O


def ops():
    return {o.key: o for o in O.appraise()}


def test_options_reach_or_miss_as_expected():
    o = ops()
    assert o["activity"].pct_mar27 >= 0.70 and o["package"].pct_mar27 >= 0.70
    for k in ("baseline", "validation", "demand"):
        assert o[k].pct_mar27 < 0.70
    assert o["package"].cost_gbp < o["activity"].cost_gbp
    assert o["baseline"].cost_gbp == 0


def test_costs_follow_the_assumptions():
    lo, base, hi = ({o.key: o.cost_gbp for o in O.appraise(c)} for c in ("low", "base", "high"))
    assert lo["activity"] < base["activity"] < hi["activity"]
    assert O.cost_per_pathway() == pytest.approx(O.admitted_share() * 4500 + (1 - O.admitted_share()) * 400)


def test_scores_and_weights():
    sc = O.scores(O.appraise())
    for s in sc.values():
        assert all(1 <= v <= 5 for v in s.values())
    best = max(sc, key=lambda k: O.weighted(sc[k]))
    assert best == "package"
    assert (
        O.weighted(sc["package"], {"cost": 1, "impact": 0, "long_waits": 0, "deliverability": 0, "fairness": 0})
        == sc["package"]["cost"]
    )


def test_robustness_shares_add_up():
    r = O.robustness(n=2000)
    assert sum(r["all"].values()) == pytest.approx(1.0)
    assert sum(r["feasible"].values()) == pytest.approx(1.0)
    assert set(r["feasible_keys"]) == {"activity", "package"}
