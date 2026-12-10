import json
import shutil
import subprocess
from datetime import date
from importlib import resources

import pytest

from ifrs9_credit_risk_bi.dashboard import compact, payload, render, write_dashboards
from ifrs9_credit_risk_bi.security import USERS
from ifrs9_credit_risk_bi.semantic import query

node = pytest.mark.skipif(shutil.which("node") is None, reason="needs Node to run metrics.js")


@pytest.fixture(scope="module")
def data(con, checks):
    return {name: payload(con, user, checks) for name, user in USERS.items()}


def in_node(data: dict, expression: str, filters: dict):
    """Runs the dashboard's own JavaScript on the data it would hold."""
    script = resources.files("ifrs9_credit_risk_bi") / "metrics.js"
    program = (
        f"const m = require({json.dumps(str(script))});"
        "const { data, f } = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
        f"process.stdout.write(JSON.stringify({expression}));"
    )
    done = subprocess.run(
        ["node", "-e", program],
        input=json.dumps({"data": data, "f": filters}),
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(done.stdout)


CASES = [
    ("cro", {}, {}),
    ("cro", {"brand": "PEN"}, {"brands": ["PEN"]}),
    ("cro", {"product": "CRD"}, {"products": ["CRD"]}),
    ("md.tidewell", {}, {}),
    ("head.cards", {"brand": "TID"}, {"brands": ["TID"]}),
]


@node
@pytest.mark.parametrize(("user", "page", "asked"), CASES)
@pytest.mark.parametrize("start", ["2024-01-31", "2025-12-31"])
def test_the_page_and_the_semantic_layer_agree(con, data, user, page, asked, start):
    end = "2026-11-30"
    shown = in_node(data[user], "m.headline(data, f)", {**page, "from": start, "to": end})
    truth = query(
        con,
        USERS[user],
        list(shown),
        start=date.fromisoformat(start),
        end=date.fromisoformat(end),
        **asked,
    ).iloc[0]
    for name, value in shown.items():
        assert value == pytest.approx(truth[name], rel=1e-4, abs=0.5 if truth[name] > 10 else 1e-5)


@node
def test_waterfall_has_no_gap(data):
    f = {"from": "2025-03-31", "to": "2026-08-31"}
    w = in_node(data["cro"], "m.waterfall(data, f)", f)
    assert len(w["steps"]) == 9
    assert w["opening"] + sum(s["value"] for s in w["steps"]) == pytest.approx(w["closing"], abs=20)


@node
def test_migration_rows_add_up_to_one(data):
    f = {"from": "2024-01-31", "to": "2026-11-30"}
    for row in in_node(data["cro"], "m.migration(data, f)", f):
        assert sum(c["share"] for c in row["cells"]) == pytest.approx(1)


@node
def test_wilson_interval(data):
    low, high = in_node({}, "m.wilson(45, 50)", {})
    assert (low, high) == (pytest.approx(0.786, abs=1e-3), pytest.approx(0.957, abs=1e-3))


def test_a_file_holds_only_what_its_reader_may_see(data):
    for table in ("position", "movement", "migration", "vintage", "calibration"):
        assert {r["brand"] for r in data["md.tidewell"][table]} == {"TID"}
        assert {r["product"] for r in data["head.cards"][table]} == {"CRD"}
    assert data["md.tidewell"]["brands"] == {"TID": "Tidewell Direct"}


def test_data_cannot_break_out_of_the_script(data):
    tables = dict.fromkeys(("position", "movement", "migration", "vintage", "calibration"), [])
    assert "</script>" not in compact({**tables, "user": "</script><script>alert(1)"})
    page = render(data["cro"])
    assert "/*DATA*/" not in page and "/*METRICS*/" not in page


def test_dashboards_are_written_for_everyone(con, checks, tmp_path):
    paths = write_dashboards(con, checks, tmp_path / "out")
    assert [p.stem for p in paths] == list(USERS)
    assert all("https://" not in p.read_text() for p in paths), "must work offline"
