from __future__ import annotations

import pandas as pd
import pytest
from openpyxl import load_workbook

from epilepsy_market import metrics as M
from epilepsy_market import outputs


def frame(rows: list[tuple]) -> pd.DataFrame:
    cols = ["year_month", "region", "icb_code", "icb_name", "molecule", "product_type", "items", "actual_cost"]
    df = pd.DataFrame(rows, columns=cols)
    df["quantity"] = df["items"] * 56
    df["nic"] = df["actual_cost"]
    df["date"] = pd.to_datetime(df["year_month"].astype(str), format="%Y%m")
    return df


def test_mat_periods_split_three_years():
    p = M.Periods(202506)
    assert p.labels == ("MAT Jun 2023", "MAT Jun 2024", "MAT Jun 2025")
    assert p.label(202506) == "MAT Jun 2025"
    assert p.label(202407) == "MAT Jun 2025"
    assert p.label(202406) == "MAT Jun 2024"
    assert p.label(202207) == "MAT Jun 2023"
    assert p.label(202206) is None


def test_market_definition_excludes_non_epilepsy_molecules():
    df = frame(
        [
            (202506, "R", "A", "NHS A", m, "generic", 1, 1.0)
            for m in ("Pregabalin", "Gabapentin", "Clonazepam", "Lamotrigine")
        ]
    )
    assert set(M.epilepsy_market(df)["molecule"]) == {"Lamotrigine"}


def test_molecule_table_shares_and_growth():
    rows = []
    for ym, a, b in ((202406, 100, 50), (202506, 120, 80)):
        rows += [
            (ym, "R", "A", "NHS A", "Alpha", "generic", a, a * 2.0),
            (ym, "R", "A", "NHS A", "Beta", "brand", b, b * 10.0),
        ]
    t = M.molecule_table(frame(rows))
    assert t.loc["Alpha", "items growth"] == pytest.approx(0.2)
    assert t.loc["Beta", "items growth"] == pytest.approx(0.6)
    assert t["items share"].sum() == pytest.approx(1)
    assert t.loc["Beta", "cost per item (£)"] == pytest.approx(10)
    assert list(t.index) == ["Alpha", "Beta"]


def test_price_erosion_measures_the_change_and_the_saving():
    rows = []
    for i, ym in enumerate(
        [202407, 202408, 202409, 202410, 202411, 202412, 202501, 202502, 202503, 202504, 202505, 202506]
    ):
        price = 100 if i < 3 else 40
        rows.append((ym, "R", "A", "NHS A", "Lacosamide", "generic", 10, 10 * price))
    e = M.price_erosion(frame(rows), molecules=("Lacosamide",))
    assert e.loc["Lacosamide", "cost per item, start (£)"] == pytest.approx(100)
    assert e.loc["Lacosamide", "cost per item, end (£)"] == pytest.approx(40)
    assert e.loc["Lacosamide", "change"] == pytest.approx(-0.6)
    # 120 items at £100 would have cost £12,000; they cost 30 x 100 + 90 x 40 = £6,600
    assert e.loc["Lacosamide", "saving in latest MAT (£)"] == pytest.approx(5400)


def test_icb_sv2a_share_gap_and_segments():
    rows = []
    for ym in (202406, 202506):
        rows += [
            (ym, "R1", "A", "NHS A INTEGRATED CARE BOARD", "Levetiracetam", "generic", 900, 9000.0),
            (ym, "R1", "A", "NHS A INTEGRATED CARE BOARD", "Brivaracetam", "generic", 100 if ym == 202506 else 50, 1.0),
            (ym, "R2", "B", "NHS B INTEGRATED CARE BOARD", "Levetiracetam", "generic", 990, 9900.0),
            (ym, "R2", "B", "NHS B INTEGRATED CARE BOARD", "Brivaracetam", "generic", 10, 1.0),
        ]
    s = M.icb_sv2a(frame(rows)).set_index("icb_code")
    assert s.loc["A", "brivaracetam share, latest"] == pytest.approx(0.1)
    assert s.loc["B", "brivaracetam share, latest"] == pytest.approx(0.01)
    nat = 110 / 2000
    assert s.loc["B", "items to national share"] == pytest.approx((nat - 0.01) * 1000)
    assert s.loc["A", "items to national share"] == 0
    assert s.loc["A", "segment"] == "Leading"
    assert s.loc["B", "segment"] == "Under-penetrated"


def test_short_icb_names():
    assert outputs.short_icb("NHS DEVON INTEGRATED CARE BOARD") == "Devon"
    assert outputs.short_icb("NHS CORNWALL AND THE ISLES OF SCILLY INT") == "Cornwall and the Isles of Scilly"
    assert outputs.short_icb("NHS STAFFORDSHIRE AND STOKE-ON-TRENT INT") == "Staffordshire and Stoke-on-Trent"
    assert (
        outputs.short_icb("NHS BUCKINGHAMSHIRE, OXFORDSHIRE AND BER")
        == "Buckinghamshire, Oxfordshire and Berkshire West"
    )


# ---- the real data file shipped with the project


@pytest.fixture(scope="module")
def real() -> pd.DataFrame:
    return M.load()


def test_real_data_passes_every_quality_check(real):
    assert all(ok for _, ok, _ in M.quality_checks(real))
    assert real["year_month"].min() == 202207 and real["year_month"].max() == 202506


def test_real_data_reconciles_between_views(real):
    e = M.epilepsy_market(real)
    mol = M.molecule_table(e)
    m, p = M.with_mat(e)
    assert mol.iloc[:, 0].sum() == m.loc[m["mat"] == p.labels[2], "items"].sum()
    sv = M.icb_sv2a(e)
    assert len(sv) == 42
    sv2a = m[(m["mat"] == p.labels[2]) & m["molecule"].isin(M.SV2A) & (m["region"] != "UNIDENTIFIED")]["items"].sum()
    assert sv["SV2A items, latest"].sum() == sv2a


def test_outputs_build(real, tmp_path):
    paths = outputs.charts(real, tmp_path / "img")
    assert all(p.stat().st_size > 20_000 for p in paths)
    wb = load_workbook(outputs.workbook(real, tmp_path / "pack.xlsx"))
    assert wb.sheetnames == ["Summary", "Molecules", "Price erosion", "ICB opportunity", "Data checks"]
    assert wb["ICB opportunity"].max_row == 4 + 42
    memo = outputs.memo(real)
    assert "## Headlines" in memo and "Northamptonshire" in memo and "nan" not in memo.lower()
