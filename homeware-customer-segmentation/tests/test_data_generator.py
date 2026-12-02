import pandas as pd

from homeware_segmentation.data_generator import (
    COLUMNS,
    PERIOD_END,
    PERIOD_START,
    generate_orders,
    write_sample,
)


def test_same_seed_same_data():
    a = generate_orders(n_customers=60, seed=3)
    b = generate_orders(n_customers=60, seed=3)
    pd.testing.assert_frame_equal(a, b)


def test_different_seed_different_data():
    assert not generate_orders(n_customers=60, seed=3).equals(generate_orders(n_customers=60, seed=4))


def test_schema_and_date_range(raw_orders):
    assert list(raw_orders.columns) == COLUMNS
    assert raw_orders["invoice_date"].between(PERIOD_START, PERIOD_END).all()


def test_dirty_data_contains_every_problem(raw_orders):
    assert raw_orders.duplicated().any()
    assert raw_orders["customer_id"].isna().any()
    assert raw_orders["invoice_no"].str.startswith("R").any()
    assert (raw_orders.loc[raw_orders["invoice_no"].str.startswith("R"), "quantity"] < 0).all()
    assert {"POST", "TEST"} <= set(raw_orders["stock_code"])


def test_clean_mode_has_no_noise():
    df = generate_orders(n_customers=80, seed=1, dirty=False)
    assert not df.duplicated().any()
    assert df["customer_id"].notna().all()
    assert (df["quantity"] > 0).all()


def test_write_sample(tmp_path):
    path = tmp_path / "sample.csv"
    df = write_sample(str(path), n_rows=50)
    assert len(df) == 50
    assert len(pd.read_csv(path)) == 50
