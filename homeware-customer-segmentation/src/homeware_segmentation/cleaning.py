"""Data-quality checks and cleaning for order-line exports.

Every rule is explicit and counted, so the cleaning log can be reconciled:
``raw lines = removed lines + clean sales lines + return lines``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

REQUIRED_COLUMNS = {"invoice_no", "invoice_date", "customer_id", "stock_code", "quantity", "unit_price"}
NON_PRODUCT_CODES = {"POST", "TEST", "ADJUST", "DISCOUNT"}


class SchemaError(ValueError):
    """Raised when the input is missing columns the analysis depends on."""


@dataclass
class CleaningReport:
    """Counts of lines removed or reclassified by each rule."""

    raw_lines: int = 0
    duplicate_lines: int = 0
    non_product_lines: int = 0
    non_positive_price_lines: int = 0
    guest_lines: int = 0
    guest_revenue: float = 0.0
    return_lines: int = 0
    return_value: float = 0.0
    sales_lines: int = 0
    notes: list[str] = field(default_factory=list)

    @property
    def removed_lines(self) -> int:
        """Lines dropped from the analysis entirely."""
        return (
            self.duplicate_lines + self.non_product_lines + self.non_positive_price_lines + self.guest_lines
        )

    def reconciles(self) -> bool:
        """True when every raw line is accounted for exactly once."""
        return self.raw_lines == self.removed_lines + self.sales_lines + self.return_lines

    def as_dict(self) -> dict[str, float | int]:
        """Plain dict for JSON output."""
        return {
            "raw_lines": self.raw_lines,
            "duplicate_lines": self.duplicate_lines,
            "non_product_lines": self.non_product_lines,
            "non_positive_price_lines": self.non_positive_price_lines,
            "guest_lines": self.guest_lines,
            "guest_revenue": round(self.guest_revenue, 2),
            "return_lines": self.return_lines,
            "return_value": round(self.return_value, 2),
            "sales_lines": self.sales_lines,
        }


def validate_schema(df: pd.DataFrame) -> None:
    """Raise :class:`SchemaError` listing every missing required column."""
    missing = sorted(REQUIRED_COLUMNS - set(df.columns))
    if missing:
        raise SchemaError(f"missing required columns: {', '.join(missing)}")


def clean_orders(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, CleaningReport]:
    """Split a raw order export into clean sales lines and return lines.

    Rules, applied in order:

    1. exact duplicate lines are dropped (double-fired exports);
    2. non-product lines (postage, tests, adjustments) are dropped;
    3. lines with a unit price of zero or less are dropped;
    4. guest checkouts (no ``customer_id``) are dropped - they cannot be segmented,
       but their revenue is reported so the gap is visible;
    5. negative-quantity lines are returns and are kept separately.

    Returns:
        ``(sales, returns, report)``. Both frames gain a ``line_value`` column.
    """
    validate_schema(raw)
    report = CleaningReport(raw_lines=len(raw))
    df = raw.copy()
    df["invoice_date"] = pd.to_datetime(df["invoice_date"])
    df["invoice_no"] = df["invoice_no"].astype(str)

    dupes = df.duplicated(keep="first")
    report.duplicate_lines = int(dupes.sum())
    df = df[~dupes]

    non_product = df["stock_code"].isin(NON_PRODUCT_CODES)
    report.non_product_lines = int(non_product.sum())
    df = df[~non_product]

    bad_price = df["unit_price"] <= 0
    report.non_positive_price_lines = int(bad_price.sum())
    df = df[~bad_price]

    df = df.assign(line_value=(df["quantity"] * df["unit_price"]).round(2))
    guest = df["customer_id"].isna() | (df["customer_id"].astype(str).str.strip() == "")
    report.guest_lines = int(guest.sum())
    report.guest_revenue = float(df.loc[guest & (df["quantity"] > 0), "line_value"].sum())
    df = df[~guest]

    is_return = df["quantity"] < 0
    returns = df[is_return].reset_index(drop=True)
    sales = df[~is_return & (df["quantity"] > 0)].reset_index(drop=True)
    zero_qty = int((~is_return & (df["quantity"] == 0)).sum())
    if zero_qty:
        report.non_positive_price_lines += zero_qty
        report.notes.append(f"{zero_qty} zero-quantity lines dropped")
    report.return_lines = len(returns)
    report.return_value = float(-returns["line_value"].sum())
    report.sales_lines = len(sales)
    return sales, returns, report


def customer_net_revenue(sales: pd.DataFrame, returns: pd.DataFrame) -> pd.Series:
    """Net revenue per customer: sales value minus value returned (floored at zero)."""
    gross = sales.groupby("customer_id")["line_value"].sum()
    refunded = returns.groupby("customer_id")["line_value"].sum()  # negative values
    net = gross.add(refunded, fill_value=0.0).reindex(gross.index, fill_value=0.0)
    return net.clip(lower=0.0).rename("net_revenue")
