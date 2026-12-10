from datetime import date

import pytest

from ifrs9_credit_risk_bi.cli import main
from ifrs9_credit_risk_bi.security import USERS, AccessError, user_named
from ifrs9_credit_risk_bi.semantic import METRICS, MetricError, query

from .conftest import one

CRO = USERS["cro"]
YEAR = {"start": date(2025, 12, 1), "end": date(2026, 11, 30)}


def test_balances_are_taken_at_the_last_month_and_flows_are_added(con):
    row = query(con, CRO, ["balance", "impairment_charge"], **YEAR).iloc[0]
    last = one(con, "select sum(balance) from mart_position where month_end = '2026-11-30'")
    flow = one(
        con, "select sum(impairment_charge) from mart_movement where month_end >= '2025-12-01'"
    )
    assert row["balance"] == pytest.approx(last)
    assert row["impairment_charge"] == pytest.approx(flow)


def test_splits_add_back_to_the_total(con):
    total = query(con, CRO, ["balance", "allowance", "impairment_charge"], **YEAR).iloc[0]
    for by in (["brand"], ["product"], ["brand", "product"]):
        split = query(con, CRO, ["balance", "allowance", "impairment_charge"], by, **YEAR).sum(
            numeric_only=True
        )
        for name in total.index:
            assert split[name] == pytest.approx(total[name])


def test_cost_of_risk_by_hand(con):
    charge, average = con.execute(
        """
        select
            (select sum(impairment_charge) from mart_movement where month_end >= '2025-12-01'),
            (select avg(b) from (
                select sum(balance) as b from mart_position
                where month_end >= '2025-12-01' group by month_end))
        """
    ).fetchone()
    got = query(con, CRO, ["cost_of_risk"], **YEAR)["cost_of_risk"][0]
    assert got == pytest.approx(charge / average)


def test_by_month_gives_every_month(con):
    frame = query(con, CRO, ["coverage", "impairment_charge"], ["month_end"])
    assert len(frame) == 36
    assert frame["impairment_charge"].isna().sum() == 1  # the first month has no opening position


def test_questions_that_make_no_sense_are_refused(con):
    for metrics, by in (
        ([], []),
        (["profit"], []),
        (["balance"], ["postcode"]),
        (["impairment_charge"], ["stage"]),
    ):
        with pytest.raises(MetricError):
            query(con, CRO, metrics, by)
    with pytest.raises(MetricError):
        query(con, CRO, ["balance"], start=date(2026, 1, 31), end=date(2025, 1, 31))
    with pytest.raises(MetricError):
        query(con, CRO, ["balance"], start=date(2026, 1, 3), end=date(2026, 1, 9))


def test_users_see_their_own_rows_only(con):
    tidewell = query(con, USERS["md.tidewell"], ["balance"], ["brand"])
    assert list(tidewell["brand"]) == ["TID"]
    cards = query(con, USERS["head.cards"], ["balance", "impairment_charge"], ["product"])
    assert list(cards["product"]) == ["CRD"]


def test_a_filter_cannot_widen_access(con):
    asked = query(con, USERS["md.tidewell"], ["balance"], ["brand"], brands=["PEN", "TID"])
    assert list(asked["brand"]) == ["TID"]
    nothing = query(con, USERS["md.tidewell"], ["balance"], ["brand"], brands=["PEN"])
    assert nothing.empty


def test_values_are_bound_not_pasted(con):
    frame = query(con, CRO, ["balance"], ["brand"], brands=["TID') or true --"])
    assert frame.empty


def test_unknown_users_see_nothing():
    with pytest.raises(AccessError):
        user_named("admin")


def test_every_metric_works_and_is_explained(con):
    frame = query(con, CRO, list(METRICS), ["product"], **YEAR)
    assert frame.notna().all().all()
    assert all(m.meaning.endswith(".") for m in METRICS.values())


def test_command_line(capsys):
    assert main(["definitions"]) == 0
    assert "cost_of_risk" in capsys.readouterr().out
