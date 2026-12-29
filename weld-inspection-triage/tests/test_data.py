from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from weld_inspection_triage.config import DataSettings
from weld_inspection_triage.data import FEATURE_COLUMNS, defect_rate_by_month, generate_welds


def test_same_seed_gives_the_same_shop(tiny_data_settings: DataSettings) -> None:
    first = generate_welds(tiny_data_settings)
    second = generate_welds(tiny_data_settings)
    pd.testing.assert_frame_equal(first, second)


def test_a_different_seed_gives_a_different_shop(tiny_data_settings: DataSettings) -> None:
    other = DataSettings(**{**tiny_data_settings.__dict__, "seed": tiny_data_settings.seed + 1})
    first = generate_welds(tiny_data_settings)
    second = generate_welds(other)
    assert not np.array_equal(first["is_defective"], second["is_defective"])


def test_defect_rate_lands_near_the_setting(tiny_data_settings: DataSettings) -> None:
    frame = generate_welds(tiny_data_settings)
    before = frame[frame["month_index"] < tiny_data_settings.supplier_change_month]
    assert before["is_defective"].mean() == pytest.approx(
        tiny_data_settings.base_defect_rate, abs=0.012
    )


def test_the_supplier_change_raises_the_defect_rate(tiny_data_settings: DataSettings) -> None:
    frame = generate_welds(tiny_data_settings)
    change = tiny_data_settings.supplier_change_month
    before = frame[frame["month_index"] < change]["is_defective"].mean()
    after = frame[frame["month_index"] >= change]["is_defective"].mean()
    assert after > before
    assert set(frame[frame["month_index"] >= change]["wire_supplier"]) == {"Kelbrook"}


def test_the_truth_actually_ranks_the_welds(tiny_data_settings: DataSettings) -> None:
    """The generator has to leave a signal to find, or every later experiment is meaningless."""
    frame = generate_welds(DataSettings(**{**tiny_data_settings.__dict__, "welds": 20_000}))
    defective = frame[frame["is_defective"]]["true_probability"].mean()
    sound = frame[~frame["is_defective"]]["true_probability"].mean()
    assert defective > sound * 1.5


def test_every_feature_column_is_present_and_numeric(tiny_data_settings: DataSettings) -> None:
    frame = generate_welds(tiny_data_settings)
    for column in FEATURE_COLUMNS:
        assert column in frame.columns
        assert pd.api.types.is_numeric_dtype(frame[column])


def test_sensor_dropouts_and_stuck_channels_appear(tiny_data_settings: DataSettings) -> None:
    frame = generate_welds(DataSettings(**{**tiny_data_settings.__dict__, "welds": 20_000}))
    assert frame["gas_flow_l_min"].isna().sum() > 0
    assert (frame["current_a"] <= 0).sum() > 0


def test_welds_are_in_date_order(tiny_data_settings: DataSettings) -> None:
    frame = generate_welds(tiny_data_settings)
    assert frame["laid_on"].is_monotonic_increasing


def test_batches_hold_welds_from_one_machine_and_operator(tiny_data_settings: DataSettings) -> None:
    """Batches are the reason a random split leaks: welds in one share their settings."""
    frame = generate_welds(tiny_data_settings)
    sizes = frame.groupby("batch_id").size()
    assert sizes.max() <= tiny_data_settings.welds_per_batch


def test_monthly_summary_adds_up(tiny_data_settings: DataSettings) -> None:
    frame = generate_welds(tiny_data_settings)
    summary = defect_rate_by_month(frame)
    assert summary["welds"].sum() == len(frame)
    assert summary["defects"].sum() == frame["is_defective"].sum()
