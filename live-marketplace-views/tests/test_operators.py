"""The engine against DuckDB: whatever the view and whatever the changes, both must agree."""

from __future__ import annotations

import json

import duckdb
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from live_marketplace_views.circuit import Circuit
from live_marketplace_views.expressions import col, eq, if_null, ne
from live_marketplace_views.plan import Source, count, highest, lowest, total
from live_marketplace_views.zset import ZSet

A = Source("a", ("k", "x", "s"))
B = Source("b", ("k", "y"))

PLANS = {
    "filter": A.where((col("x") > 1) & ne(col("s"), "q")),
    "filter_or_null": A.where((col("x") > 2) | eq(col("s"), "p")),
    "project": A.select("s", double=col("x") * 2 + 1, share=col("x") // col("k")),
    "negative_division": A.select(d=(col("x") - 3) // 2),
    "join": A.join(B, "k"),
    "left_join": A.left_join(B, "k"),
    "self_join": A.join(A.select("k", other="s" and col("s")), "k"),
    "group": A.group_by(
        "k", n=count(), xs=count("x"), sum=total("x"), low=lowest("x"), high=highest("s")
    ),
    "distinct": A.select("s").distinct(),
    "union": A.select("k").union_all(B.select("k")),
    "top": A.top(2, per=["k"], by={"x": "desc"}),
    "top_text": A.top(3, per=[], by={"s": "desc", "x": "asc"}),
    "stack": A.left_join(B.group_by("k", most=highest("y")), "k")
    .select("s", value=col("x") * if_null(col("most"), 1))
    .group_by("s", value=total("value"), n=count())
    .where(col("n") > 1)
    .top(2, per=[], by={"value": "desc"}),
    "groups_of_groups": A.group_by("k", n=count()).group_by("n", groups=count()),
}

small = st.one_of(st.none(), st.integers(0, 4))
text = st.sampled_from([None, "p", "q", "r", "é"])
rows_a = st.tuples(small, small, text)
rows_b = st.tuples(small, small)


@st.composite
def histories(draw):
    """A few batches of changes that never remove a row that is not there."""
    present = {"a": ZSet(), "b": ZSet()}
    batches = []
    for _ in range(draw(st.integers(1, 5))):
        batch = {"a": ZSet(), "b": ZSet()}
        for table, rows in (("a", rows_a), ("b", rows_b)):
            for row in draw(st.lists(rows, max_size=6)):
                batch[table].add(row, 1)
            if existing := sorted(present[table], key=repr):
                for row in draw(st.lists(st.sampled_from(existing), max_size=4, unique=True)):
                    batch[table].add(row, -1)
            present[table].update(batch[table])
        batches.append(batch)
    return batches


def recalculate(plan, tables: dict[str, ZSet]) -> ZSet:
    with duckdb.connect() as db:
        db.execute("CREATE TABLE a (k BIGINT, x BIGINT, s VARCHAR)")
        db.execute("CREATE TABLE b (k BIGINT, y BIGINT)")
        for name, contents in tables.items():
            rows = [list(row) for row, weight in contents.items() for _ in range(weight)]
            if rows:
                marks = ", ".join("?" * len(rows[0]))
                db.executemany(f"INSERT INTO {name} VALUES ({marks})", rows)
        return ZSet((row, 1) for row in db.execute(plan.sql()).fetchall())


@pytest.mark.parametrize("name", PLANS)
@settings(max_examples=40, deadline=None)
@given(history=histories())
def test_changes_add_up_to_what_sql_calculates(name, history):
    plan = PLANS[name]
    circuit = Circuit({"v": plan})
    tables = {"a": ZSet(), "b": ZSet()}
    view = ZSet()
    for batch in history:
        for table, delta in batch.items():
            tables[table].update(delta)
        view.update(circuit.step(batch)["v"])
        assert view.is_table()
    assert view == recalculate(plan, tables)


@settings(max_examples=40, deadline=None)
@given(history=histories(), cut=st.integers(0, 4))
def test_saved_state_continues_where_it_stopped(history, cut):
    """Saving goes through JSON, as it does in the database."""
    through, stopped = Circuit(PLANS), Circuit(PLANS)
    for number, batch in enumerate(history):
        if number == cut:
            state = json.loads(json.dumps(stopped.save()))
            stopped = Circuit(PLANS)
            stopped.load(state)
        assert through.step(batch) == stopped.step(batch)


@settings(max_examples=40, deadline=None)
@given(history=histories())
def test_batch_size_does_not_matter(history):
    """All at once or bit by bit: the end is the same."""
    together = {"a": ZSet(), "b": ZSet()}
    piecewise = Circuit(PLANS)
    views = {name: ZSet() for name in PLANS}
    for batch in history:
        for table, delta in batch.items():
            together[table].update(delta)
        for name, delta in piecewise.step(batch).items():
            views[name].update(delta)
    assert Circuit(PLANS).step(together) == views


def test_first_match_replaces_the_line_without_one():
    circuit = Circuit({"v": A.left_join(B, "k")})
    circuit.step({"a": ZSet([((1, 5, "p"), 1)])})
    arrived = circuit.step({"b": ZSet([((1, 9), 1)])})["v"]
    assert arrived == ZSet([((1, 5, "p", None), -1), ((1, 5, "p", 9), 1)])
    assert circuit.step({"b": ZSet([((1, 9), -1)])})["v"] == ZSet(
        [((1, 5, "p", None), 1), ((1, 5, "p", 9), -1)]
    )


def test_an_unchanged_total_sends_nothing_on():
    circuit = Circuit({"v": A.group_by("k", sum=total("x"))})
    circuit.step({"a": ZSet([((1, 2, "p"), 1), ((1, 3, "q"), 1)])})
    swap = ZSet([((1, 2, "p"), -1), ((1, 2, "r"), 1)])
    assert not circuit.step({"a": swap})["v"]


def test_next_in_line_moves_up_when_the_top_row_goes():
    circuit = Circuit({"v": A.top(1, per=[], by={"x": "desc"})})
    circuit.step({"a": ZSet([((1, 9, "p"), 1), ((2, 7, "q"), 1), ((3, 5, "r"), 1)])})
    change = circuit.step({"a": ZSet([((1, 9, "p"), -1)])})["v"]
    assert change == ZSet([((1, 9, "p", 1), -1), ((2, 7, "q", 1), 1)])


def test_highest_value_is_found_again_after_many_come_and_go():
    circuit = Circuit({"v": A.group_by("k", high=highest("x"))})
    circuit.step({"a": ZSet([((1, 1, "p"), 1)])})
    for value in range(100):
        circuit.step({"a": ZSet([((1, 50 + value % 7, "q"), 1)])})
        circuit.step({"a": ZSet([((1, 50 + value % 7, "q"), -1)])})
    assert circuit.step({"a": ZSet([((1, 0, "p"), 1)])})["v"] == ZSet()
    assert circuit.step({"a": ZSet([((1, 2, "p"), 1)])})["v"].weight((1, 2)) == 1


def test_shared_parts_of_views_are_kept_once():
    joined = A.join(B, "k")
    circuit = Circuit({"one": joined.group_by("k", n=count()), "two": joined.where(col("x") > 1)})
    labels = [node.label for node in circuit.stats()]
    assert labels.count("join on k") == 1
    assert next(n for n in circuit.stats() if n.label == "join on k").used_by == ("one", "two")
