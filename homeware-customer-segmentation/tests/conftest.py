"""Shared fixtures: one small generated book, cleaned once per test session."""

from __future__ import annotations

import pandas as pd
import pytest

from homeware_segmentation.cleaning import clean_orders
from homeware_segmentation.data_generator import generate_orders


@pytest.fixture(scope="session")
def raw_orders() -> pd.DataFrame:
    return generate_orders(n_customers=800, seed=7)


@pytest.fixture(scope="session")
def cleaned(raw_orders: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    sales, returns, _ = clean_orders(raw_orders)
    return sales, returns


def make_lines(rows: list[tuple]) -> pd.DataFrame:
    """Build an order-line frame from (invoice, date, customer, code, qty, price) tuples."""
    df = pd.DataFrame(
        rows, columns=["invoice_no", "invoice_date", "customer_id", "stock_code", "quantity", "unit_price"]
    )
    df["invoice_date"] = pd.to_datetime(df["invoice_date"])
    df["description"] = df["stock_code"]
    return df
