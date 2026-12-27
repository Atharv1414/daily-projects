from __future__ import annotations

import pytest

from live_marketplace_views.errors import PlanError
from live_marketplace_views.expressions import col, eq
from live_marketplace_views.plan import Aggregate, Source, count
from live_marketplace_views.zset import ZSet

A = Source("a", ("k", "x"))
B = Source("b", ("k", "x", "y"))


@pytest.mark.parametrize(
    ("build", "message"),
    [
        (lambda: A.where(col("nope") > 1), "no column 'nope'"),
        (lambda: A.join(B, "k"), "used twice: x"),
        (lambda: A.join(B, "y"), "no column y"),
        (lambda: A.join(B), "at least one column"),
        (lambda: A.group_by(n=count()), "at least one key"),
        (lambda: A.group_by("k", k=count()), "used twice: k"),
        (lambda: A.union_all(B), "same columns"),
        (lambda: A.top(0, per=[], by={"x": "asc"}), "at least 1"),
        (lambda: A.top(1, per=[], by={"x": "up"}), "'asc' or 'desc'"),
        (lambda: Aggregate("median", "x"), "unknown aggregate"),
        (lambda: Aggregate("sum"), "needs a column"),
    ],
)
def test_mistakes_are_found_when_the_view_is_defined(build, message):
    with pytest.raises(PlanError, match=message):
        build()


def test_plans_with_the_same_content_are_equal():
    assert A.where(eq(col("x"), 1)) == Source("a", ("k", "x")).where(eq(col("x"), 1))
    assert A.where(eq(col("x"), 1)) != A.where(eq(col("x"), 2))


def test_text_in_sql_is_quoted():
    assert "'O''Hara'" in A.where(eq(col("x"), "O'Hara")).sql()


def test_opposite_weights_cancel():
    zset = ZSet([((1,), 2), ((1,), -2), ((2,), -1)])
    assert len(zset) == 1
    assert not zset.is_table()
