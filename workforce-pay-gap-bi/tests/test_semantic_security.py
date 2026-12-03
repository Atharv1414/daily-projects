from datetime import date

import pytest

from workforce_pay_gap_bi import semantic
from workforce_pay_gap_bi.security import USERS, AccessDenied, User, predicate, scope_paths

CEO, MANAGER, HRBP = USERS["exec.ceo"], USERS["mgr.calder-park"], USERS["hrbp.frontline"]


def test_scope_is_a_subtree(con):
    paths = scope_paths(con, MANAGER)
    assert len(paths) == 1 and paths[0].startswith("/U000/U021/U022")
    sql, params = predicate(paths)
    assert "?" in sql and params == paths


def test_unknown_unit_or_empty_scope_is_refused(con):
    with pytest.raises(AccessDenied):
        scope_paths(con, User("x", "x", "line_manager", ("U999",)))
    with pytest.raises(AccessDenied):
        scope_paths(con, User("y", "y", "line_manager", ()))


def test_row_level_security_limits_what_each_user_sees(con):
    total = semantic.query(con, ["headcount"], CEO).headcount[0]
    site = semantic.query(con, ["headcount"], MANAGER).headcount[0]
    frontline = semantic.query(con, ["headcount"], HRBP, by=("division",))
    assert 0 < site < total
    assert set(frontline.division) == {"Retail Operations", "Customer Service"}


def test_headcount_is_not_summed_across_months(con):
    latest = semantic.query(con, ["headcount"], CEO).headcount[0]
    monthly = semantic.query(con, ["headcount"], CEO, by_month=True)
    assert latest == monthly.headcount.iloc[-1]
    flows = semantic.query(con, ["leavers"], CEO).leavers[0]
    assert flows == semantic.query(con, ["leavers"], CEO, by_month=True).leavers.sum()


def test_pay_metrics_need_permission(con):
    with pytest.raises(AccessDenied):
        semantic.query(con, ["median_hourly_pay"], MANAGER)
    assert semantic.query(con, ["median_hourly_pay"], HRBP).median_hourly_pay[0] > 10


@pytest.mark.parametrize(
    "metrics,kwargs",
    [
        ([], {}),
        (["vibes"], {}),
        (["headcount", "leavers"], {}),
        (["headcount"], {"by": ("source",)}),
        (["headcount"], {"filters": {"gender": []}}),
    ],
)
def test_bad_queries_are_rejected(con, metrics, kwargs):
    with pytest.raises(semantic.MetricError):
        semantic.query(con, metrics, CEO, **kwargs)


def test_filter_values_are_parameters_not_sql(con):
    hostile = semantic.query(con, ["headcount"], CEO, filters={"division": ["x' OR '1'='1"]})
    assert hostile.headcount[0] == 0


def test_date_range_and_filters(con):
    frame = semantic.query(
        con,
        ["hires", "leavers"],
        CEO,
        by=("division",),
        filters={"division": ["Technology"]},
        start=date(2025, 1, 1),
        end=date(2025, 12, 1),
    )
    assert frame.division.tolist() == ["Technology"] and frame.hires[0] > 0


def test_metric_catalogue_documents_every_metric():
    cat = semantic.catalogue()
    assert len(cat) == len(semantic.METRICS)
    assert cat.definition.str.len().min() > 10
