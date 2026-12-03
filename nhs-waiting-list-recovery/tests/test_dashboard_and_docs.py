import json
import re
import shutil
import subprocess

import pytest

from rtt_recovery import dashboard, report
from rtt_recovery import data as D
from rtt_recovery import model as M

ROOT = D.ROOT
NODE = shutil.which("node")
SCENARIOS = [
    {"extra_activity": 0.0, "focus": "as_today", "demand_change": 0.0, "validation": 0.0},
    {"extra_activity": 0.05, "focus": "as_today", "demand_change": 0.0, "validation": 0.0},
    {"extra_activity": 0.03, "focus": "about_to_breach", "demand_change": -0.02, "validation": 0.035},
    {"extra_activity": 0.08, "focus": "longest_first", "demand_change": 0.03, "validation": 0.0},
]


def _node(script: str):
    js = dashboard.asset("model.js") + "\nconst M = module.exports;\n" + script
    return json.loads(subprocess.run([NODE, "-e", js], capture_output=True, text=True, check=True).stdout)


@pytest.mark.skipif(NODE is None, reason="Node.js not installed")
@pytest.mark.parametrize("s", SCENARIOS)
def test_browser_model_matches_python(s):
    m = dashboard._clean(dashboard.model_inputs())
    k = m["months"].index("2027-03") + 1
    m27 = {**m, "months": m["months"][:k], "inflow": m["inflow"][:k], "exits": m["exits"][:k]}
    out = _node(f"process.stdout.write(JSON.stringify(M.simulate({json.dumps(m27)}, {json.dumps(s)})));")
    py = M.run(M.Scenario(**s))
    assert out["months"] == py.months
    assert out["pct_18"] == pytest.approx(py.pct_18, abs=1e-5)
    assert out["waiting"] == pytest.approx(py.waiting, rel=1e-5)
    assert out["over_52"] == pytest.approx(py.over_52, rel=1e-4, abs=1)


@pytest.mark.skipif(NODE is None, reason="Node.js not installed")
def test_browser_required_activity_and_cost_match_python():
    from rtt_recovery import options as O

    m = dashboard._clean(dashboard.model_inputs())
    k = m["months"].index("2027-03") + 1
    m27 = {**m, "months": m["months"][:k], "inflow": m["inflow"][:k], "exits": m["exits"][:k]}
    costs = dashboard._clean(dashboard.cost_inputs())
    s = {"extra_activity": 0.04, "focus": "about_to_breach", "demand_change": -0.02, "validation": 0.035}
    out = _node(
        f"const m = {json.dumps(m27)};"
        f"process.stdout.write(JSON.stringify({{need: M.required(m, 'as_today', 0.7, '2027-03', {{}}),"
        f" cost: M.cost(m, {json.dumps(s)}, {json.dumps(costs)})}}));"
    )
    assert out["need"] == pytest.approx(M.required_activity("as_today"), abs=2e-4)
    _, py_cost = O._cost(M.Scenario(**s), M.forecast_plan("2027-03"))
    assert out["cost"]["cost"] == pytest.approx(py_cost, rel=1e-4)


@pytest.fixture(scope="module")
def page():
    return (ROOT / "site" / "index.html").read_text()


def test_page_is_complete(page):
    assert "__" not in re.sub(
        r"__(proto|dirname|filename)__", "", re.sub(r"<script>.*?</script>", "", page, flags=re.S)
    )
    srcs = re.findall(r'<script src="([^"]+)"', page)
    assert srcs == ["https://cdn.jsdelivr.net/npm/plotly.js-basic-dist-min@2.35.2/plotly-basic.min.js"]
    for tab in ("overview", "flow", "gap", "trusts", "spec", "scenario", "options", "agent", "method"):
        assert f'id="tab-{tab}"' in page


def test_page_data_is_current(page):
    """The committed page must hold the same data a fresh build would (rounded, so platform-stable)."""
    blob = re.search(r"const D = (\{.*?\});\nconst T", page, flags=re.S).group(1)
    data = json.loads(blob.replace("<\\/", "</"))
    fresh = dashboard.payload(data["agent"]["runs"], data["agent"]["evals"])
    keyed = {"trusts": "code", "specialties": "specialty"}
    for key in ("headline", "status_counts", "required", "options", "text", "quality", "trusts", "specialties"):
        old, new = data[key], fresh[key]
        if key in keyed:  # order of tied rows is not part of the contract
            old, new = (sorted(x, key=lambda r, k=keyed[key]: r[k]) for x in (old, new))
        diff = differences(old, new)
        assert not diff, f"site/index.html is out of date ({key}): run rtt-recovery build. {diff[:3]}"


def differences(a, b, path="") -> list[str]:
    if isinstance(a, dict) and isinstance(b, dict):
        if a.keys() != b.keys():
            return [f"{path}: keys differ"]
        return [d for k in a for d in differences(a[k], b[k], f"{path}.{k}")]
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f"{path}: length {len(a)} != {len(b)}"]
        return [d for i, (x, y) in enumerate(zip(a, b, strict=True)) for d in differences(x, y, f"{path}[{i}]")]
    return [] if close(a, b) else [f"{path}: {a!r} != {b!r}"]


def close(a, b, rel=1e-4) -> bool:
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(close(a[k], b[k], rel) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(close(x, y, rel) for x, y in zip(a, b, strict=True))
    if isinstance(a, int | float) and isinstance(b, int | float):
        return a == pytest.approx(b, rel=rel, abs=1e-9)
    return a == b


def test_every_chart_has_an_explanation(page):
    data = dashboard.payload()
    for key in re.findall(r'class="explain" data-key="(\w+)"', page):
        t = data["text"][key]
        assert t["what"] and t["how"] and t["so"], key


def test_generated_docs_are_current():
    summary = json.loads((ROOT / "reports" / "agent_eval_offline.json").read_text())
    for name, text in report.documents(summary).items():
        assert (ROOT / "docs" / name).read_text() == text, f"docs/{name} is out of date: run rtt-recovery build"


def test_readme_numbers_match_the_model():
    from rtt_recovery import analysis as A
    from rtt_recovery import options as O

    readme = (ROOT / "README.md").read_text()
    h = A.headline()
    ops = {o.key: o for o in O.appraise()}
    for s in (
        f"{h['pct_18'] * 100:.1f}%",
        f"{h['gap_to_70_pathways']:,}",
        f"{M.run().at('2027-03')['pct_18'] * 100:.1f}%",
        f"£{ops['package'].cost_gbp / 1e6:,.0f}m",
        f"£{ops['activity'].cost_gbp / 1e6:,.0f}m",
        f"{h['over_52']:,}",
    ):
        assert s in readme, s
