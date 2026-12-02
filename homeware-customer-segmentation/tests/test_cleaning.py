import pandas as pd
import pytest
from conftest import make_lines

from homeware_segmentation.cleaning import SchemaError, clean_orders, customer_net_revenue


@pytest.fixture
def messy() -> pd.DataFrame:
    return make_lines(
        [
            ("1", "2026-01-05", "C1", "A", 2, 10.0),
            ("1", "2026-01-05", "C1", "A", 2, 10.0),  # duplicate
            ("1", "2026-01-05", "C1", "POST", 1, 4.95),  # postage
            ("2", "2026-02-01", "C2", "B", 1, 0.0),  # zero price
            ("3", "2026-02-03", None, "A", 1, 10.0),  # guest
            ("4", "2026-03-01", "C2", "B", 3, 5.0),
            ("R4", "2026-03-10", "C2", "B", -1, 5.0),  # return
        ]
    )


def test_each_rule_counted(messy):
    sales, returns, report = clean_orders(messy)
    assert report.duplicate_lines == 1
    assert report.non_product_lines == 1
    assert report.non_positive_price_lines == 1
    assert report.guest_lines == 1
    assert report.guest_revenue == 10.0
    assert report.return_lines == 1
    assert report.return_value == 5.0
    assert len(sales) == 2
    assert len(returns) == 1


def test_report_reconciles(messy, raw_orders):
    assert clean_orders(messy)[2].reconciles()
    assert clean_orders(raw_orders)[2].reconciles()


def test_line_value_added(messy):
    sales, _, _ = clean_orders(messy)
    assert sales["line_value"].tolist() == [20.0, 15.0]


def test_net_revenue_subtracts_returns(messy):
    sales, returns, _ = clean_orders(messy)
    net = customer_net_revenue(sales, returns)
    assert net["C1"] == 20.0
    assert net["C2"] == 10.0


def test_missing_columns_raise():
    with pytest.raises(SchemaError, match="customer_id, quantity"):
        clean_orders(pd.DataFrame({"invoice_no": [], "invoice_date": [], "stock_code": [], "unit_price": []}))


def test_report_as_dict_keys(messy):
    d = clean_orders(messy)[2].as_dict()
    assert d["raw_lines"] == 7 and d["sales_lines"] == 2
