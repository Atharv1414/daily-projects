"""Tests for the seeded ledger generator."""

from __future__ import annotations

import pandas as pd
import pandas.testing as pdt

from ar_collections_bi.data_generator import AS_OF, generate


def test_same_seed_gives_identical_ledger(ledger):
    again = generate(seed=42)
    for name, frame in ledger.tables.items():
        pdt.assert_frame_equal(frame, again[name], check_dtype=False)


def test_different_seed_gives_different_invoices(ledger):
    other = generate(seed=43)
    assert not ledger["fact_invoice"]["amount"].equals(other["fact_invoice"]["amount"])


def test_dim_date_is_contiguous_with_month_ends(ledger):
    dates = pd.to_datetime(ledger["dim_date"]["date_key"])
    assert (dates.diff().dropna() == pd.Timedelta(days=1)).all()
    month_ends = ledger["dim_date"].loc[ledger["dim_date"]["is_month_end"], "date_key"]
    assert pd.Timestamp(AS_OF).date() in set(month_ends)


def test_payments_never_exceed_invoice_and_partials_exist(ledger):
    inv = ledger["fact_invoice"].set_index("invoice_key")
    pay = ledger["fact_payment"]
    paid = pay.groupby("invoice_key")["amount"].sum()
    total = paid + inv.loc[paid.index, "written_off_amount"]
    assert (total <= inv.loc[paid.index, "amount"] + 0.005).all()
    assert (pay.groupby("invoice_key").size() == 2).sum() > 1000


def test_write_offs_only_hit_risk_bands_c_and_d(ledger):
    inv = ledger["fact_invoice"].merge(ledger["dim_customer"], on="customer_key")
    written = inv[inv["written_off_amount"] > 0]
    assert len(written) > 0
    assert set(written["risk_band"]) <= {"C", "D"}
    assert (written["written_off_date"].notna()).all()


def test_dispute_reason_present_only_on_disputed_invoices(ledger):
    inv = ledger["fact_invoice"]
    assert (inv["is_disputed"] == inv["dispute_reason"].notna()).all()
    assert 0.04 < inv["is_disputed"].mean() < 0.08


def test_housebuilder_slowdown_is_built_in(ledger):
    inv = ledger["fact_invoice"].merge(ledger["dim_customer"], on="customer_key")
    pay = ledger["fact_payment"].groupby("invoice_key")["payment_date"].max().rename("last_paid")
    hb = (
        inv[(inv["segment"] == "Housebuilder") & ~inv["is_disputed"]]
        .join(pay, on="invoice_key")
        .dropna(subset=["last_paid"])
    )
    late = (pd.to_datetime(hb["last_paid"]) - pd.to_datetime(hb["due_date"])).dt.days
    after = pd.to_datetime(hb["invoice_date"]) >= "2026-04-01"
    assert late[after].mean() - late[~after].mean() > 5
