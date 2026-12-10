"""Dashboard payload and HTML tests (no browser needed)."""

from __future__ import annotations

import json
import re

import pytest

from ar_collections_bi.dashboard import TILE_KPIS, build_payload, render_html, write_dashboard


@pytest.fixture(scope="module")
def payload(con):
    return build_payload(con)


def test_one_view_per_slice(payload):
    views = payload["views"]
    assert len(views) == 1 + 4 + 4 + 6
    assert "All" in views and "Segment: Housebuilder" in views and "Collector: Tom Barker" in views


def test_views_have_aligned_series_and_tiles(payload):
    for view in payload["views"].values():
        n = len(view["months"])
        assert n == 23
        assert len(view["dso"]) == len(view["invoiced"]) == len(view["collected"]) == n
        assert all(len(series) == n for series in view["ageing"].values())
        assert len(view["tiles"]) == len(TILE_KPIS)


def test_ageing_stack_equals_closing_ar(payload, con):
    view = payload["views"]["All"]
    stacked = sum(series[-1] for series in view["ageing"].values())
    closing = con.execute(
        "SELECT closing_ar FROM v_ar_kpi_monthly WHERE dimension = 'All' ORDER BY month_end DESC LIMIT 1"
    ).fetchall()[0][0]
    assert stacked == pytest.approx(closing, abs=5)


def test_worklist_is_sorted_overdue_accounts(payload):
    overdue = [r["overdue"] for r in payload["worklist"]]
    assert overdue == sorted(overdue, reverse=True)
    assert all(v > 0 for v in overdue)


def test_html_is_self_contained(payload):
    html = render_html(payload)
    assert "__DATA__" not in html and "__TITLE__" not in html and "__AS_OF__" not in html
    assert "<script src=" not in html  # Plotly.js is inlined, nothing loads from a CDN
    data = re.search(r"const DATA = (\{.*?\});\n", html, re.S).group(1)
    assert json.loads(data.replace("<\\/", "</"))["as_of"] == "30 Nov 2026"


def test_write_dashboard(con, tmp_path):
    path = write_dashboard(con, tmp_path / "dash")
    assert path.name == "index.html" and path.stat().st_size > 1_000_000
