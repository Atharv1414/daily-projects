import io
import zipfile

import numpy as np
import pandas as pd
import pytest

from rtt_recovery import data as D
from rtt_recovery import ingest, quality


def test_month_parsing_and_links():
    assert ingest.month_of("Sep26") == "2026-09"
    assert ingest.month_of("Jan25") == "2025-01"
    html = '<a href="https://x.uk/2026/11/Full-CSV-data-file-Sep26-ZIP-3M-ojyW5x.zip">a</a>'
    assert ingest.links(html) == {"2026-09": "https://x.uk/2026/11/Full-CSV-data-file-Sep26-ZIP-3M-ojyW5x.zip"}


def test_week_columns_and_names():
    assert ingest.lower_week("Gt 17 To 18 Weeks SUM 1") == 17
    assert ingest.lower_week("Gt 104 Weeks SUM 1") == 104
    assert ingest.nice("GUY'S AND ST THOMAS' NHS FOUNDATION TRUST") == "Guy's and St Thomas' NHS Foundation Trust"
    assert ingest.provider_type("RAJ") == "NHS trust" and ingest.provider_type("NT401") == "Independent sector"


def _raw_month() -> pd.DataFrame:
    """A two-row toy extract in the published layout: one provider, total and one specialty."""
    weeks = [f"Gt {k:02d} To {k + 1:02d} Weeks SUM 1" for k in range(104)] + ["Gt 104 Weeks SUM 1"]
    rows = []
    for part, total in (("Part_2", 30), ("Part_1A", 4), ("Part_1B", 6), ("Part_3", 9)):
        for tf in ("C_999", "C_110"):
            r = {
                "Period": "RTT-September-2026",
                "Provider Org Code": "RXX",
                "Provider Org Name": "TEST NHS TRUST",
                "Provider Parent Org Code": "Q1",
                "Provider Parent Name": "NHS TEST INTEGRATED CARE BOARD",
                "RTT Part Type": part,
                "Treatment Function Code": tf,
                "Treatment Function Name": "Total" if tf == "C_999" else "Trauma and Orthopaedic Service",
                "Total All": total,
            }
            r.update({w: 0 for w in weeks})
            if part == "Part_2":
                r["Gt 00 To 01 Weeks SUM 1"], r["Gt 20 To 21 Weeks SUM 1"], r["Gt 60 To 61 Weeks SUM 1"] = 20, 7, 3
            rows.append(r)
    return pd.DataFrame(rows)


def test_reduce_month_counts_wait_bands(tmp_path):
    df = _raw_month()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("x.csv", df.to_csv(index=False))
    path = tmp_path / "2026-09.zip"
    path.write_bytes(buf.getvalue())
    flows, bins, prov = ingest.reduce_month(ingest.read_month(path))
    row = flows[(flows["specialty"] == "C_999")].iloc[0]
    assert row["waiting"] == 30 and row["under_18"] == 20 and row["over_52"] == 3 and row["over_65"] == 0
    assert row["stops_admitted"] == 4 and row["stops_non_admitted"] == 6 and row["new_periods"] == 9
    assert bins.groupby("specialty")["pathways"].sum().to_dict() == {"C_110": 30, "C_999": 30}
    assert prov.iloc[0]["provider"] == "RXX"


def test_national_matches_published_18_week_share():
    n = D.national()
    assert n.loc["2026-03", "pct_18"] == pytest.approx(0.653, abs=0.002)
    assert n.loc["2026-07", "pct_18"] == pytest.approx(0.653, abs=0.002)
    assert len(D.months()) == 30


def test_flow_identity_holds():
    n = D.national().dropna()
    lhs = n["waiting"].diff().dropna()
    rhs = (n["new_periods"] - n["stops"] - n["other_removals"]).loc[lhs.index]
    assert np.allclose(lhs, rhs)


def test_every_quality_check_passes():
    failed = [c.name for c in quality.checks() if not c.passed]
    assert failed == []


def test_quality_checks_catch_planted_problems(monkeypatch):
    bad = D.provider_month().copy()
    bad.loc[bad.index[0], "under_18"] = bad.loc[bad.index[0], "waiting"] + 5  # under-18 larger than the list
    bad.loc[bad.index[1], "waiting"] = -1
    fresh_national = D.national.__wrapped__
    monkeypatch.setattr(D, "provider_month", lambda: bad)
    monkeypatch.setattr(D, "national", fresh_national)
    failed = {c.name for c in quality.checks() if not c.passed}
    assert {"No negative counts", "Wait bands inside the list"} <= failed


def test_median_weeks():
    stock = np.zeros(D.WEEKS)
    stock[:4] = 10  # 40 pathways evenly over weeks 0-4: median 2 weeks
    assert D.median_weeks(stock) == pytest.approx(2.0)
