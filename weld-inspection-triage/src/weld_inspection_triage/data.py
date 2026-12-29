"""The shop floor: a synthetic but awkward weld log.

Pellhurst Fabrication is invented. It welds structural steel frames on six robotic cells; every
weld leaves a trail of process data — current, voltage, wire feed, travel speed, gas flow — and a
radiograph is the only way to know whether the weld is sound. Radiographs cost money, so only some
welds are ever inspected, which is the whole problem this project is about.

The generator keeps the truth for every weld so that an experiment can reveal labels as it buys
them, exactly as buying an inspection would.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import DataSettings

FEATURE_COLUMNS: tuple[str, ...] = (
    "current_a",
    "voltage_v",
    "wire_feed_m_min",
    "travel_speed_mm_s",
    "gas_flow_l_min",
    "interpass_temp_c",
    "joint_thickness_mm",
    "humidity_pct",
    "days_since_calibration",
    "operator_months",
    "heat_input_kj_mm",
    "arc_stability",
)

CATEGORICAL_COLUMNS: tuple[str, ...] = ("machine_id", "joint_type", "wire_supplier", "shift")


def _logistic(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


def _solve_intercept(logit: np.ndarray, target_rate: float) -> float:
    """Find the constant that makes the average predicted defect rate equal the target."""
    low, high = -20.0, 20.0
    for _ in range(80):
        middle = (low + high) / 2.0
        if _logistic(logit + middle).mean() < target_rate:
            low = middle
        else:
            high = middle
    return (low + high) / 2.0


def generate_welds(settings: DataSettings) -> pd.DataFrame:
    """One row per weld, with its process data, its context and the truth about it."""
    rng = np.random.default_rng(settings.seed)
    n = settings.welds

    month_index = rng.integers(0, settings.months, size=n)
    day_in_month = rng.integers(0, 28, size=n)
    start = pd.Timestamp(settings.start_month + "-01")
    laid_on = start + pd.to_timedelta(month_index * 28 + day_in_month, unit="D")

    machine_id = rng.integers(0, settings.machines, size=n)
    operator_id = rng.integers(0, settings.operators, size=n)
    batch_id = np.arange(n) // settings.welds_per_batch
    shift = rng.choice(np.array(["early", "late", "night"]), size=n, p=[0.45, 0.4, 0.15])
    joint_type = rng.choice(np.array(["butt", "fillet", "lap"]), size=n, p=[0.4, 0.45, 0.15])

    # The new wire supplier comes in part-way through, which moves the process and the defects.
    after_change = month_index >= settings.supplier_change_month
    wire_supplier = np.where(after_change, "Kelbrook", "Harlow")

    thickness = np.clip(rng.gamma(shape=4.0, scale=1.8, size=n) + 3.0, 3.0, 26.0)
    operator_months = np.clip(rng.gamma(shape=2.0, scale=26.0, size=n), 0.5, 300.0)
    days_since_calibration = rng.integers(0, 95, size=n).astype(float)
    humidity = np.clip(rng.normal(58, 12, size=n), 20, 95)

    # Process settings follow the joint, with operator-to-operator variation on top.
    operator_bias = rng.normal(0, 1, size=settings.operators)[operator_id]
    current = 90 + 11.5 * thickness + 14 * operator_bias + rng.normal(0, 9, size=n)
    voltage = 17.5 + 0.21 * thickness + 0.8 * operator_bias + rng.normal(0, 0.8, size=n)
    wire_feed = 4.0 + 0.30 * thickness + 0.25 * operator_bias + rng.normal(0, 0.35, size=n)
    travel_speed = np.clip(9.5 - 0.11 * thickness + rng.normal(0, 1.1, size=n), 2.0, 14.0)
    gas_flow = np.clip(rng.normal(15.5, 2.3, size=n), 6.0, 26.0)
    interpass = np.clip(rng.normal(135, 28, size=n) + 1.5 * thickness, 40, 320)

    # The new wire runs hotter and needs more gas than the shop is set up for.
    wire_feed = np.where(after_change, wire_feed * 1.06, wire_feed)
    voltage = np.where(after_change, voltage + 0.35, voltage)

    # Heat input in kJ/mm, the quantity a welding engineer actually looks at:
    # volts x amps x arc efficiency, divided by travel speed.
    heat_input = (current * voltage * 0.8) / (travel_speed * 1000.0)
    arc_stability = np.clip(
        rng.normal(0.86, 0.07, size=n)
        - 0.02 * (days_since_calibration / 30.0)
        - np.where(after_change, 0.015, 0.0),
        0.3,
        1.0,
    )

    # Whether a weld is sound depends on the process being inside its window, and on a few
    # interactions a linear model cannot see: the right heat input depends on how thick the steel
    # is, gas starvation matters far more in damp air, and a cold pass matters far more on a
    # thick joint.
    # The right heat input depends on the joint: the procedure's window is set around what the
    # shop normally runs at for that thickness, fitted here as a smooth curve so that "too cold"
    # means cold *for this joint* rather than cold in absolute terms.
    normal_heat = np.poly1d(np.polyfit(thickness, heat_input, 2))(thickness)
    heat_ratio = heat_input / np.clip(normal_heat, 0.05, None)
    too_cold = np.clip(0.88 - heat_ratio, 0, None)
    too_hot = np.clip(heat_ratio - 1.12, 0, None)
    gas_damp = np.clip(15.0 - gas_flow, 0, None) * (humidity / 60.0)
    cold_thick = too_cold * np.clip(thickness - 12.0, 0, None)
    green_operator = np.clip(12.0 - operator_months, 0, None) / 12.0

    machine_effect = np.array([0.0, 0.15, -0.1, 0.35, 0.05, -0.2])[machine_id]
    shift_effect = np.where(shift == "night", 0.28, np.where(shift == "late", 0.08, 0.0))
    thin_after_change = np.where(after_change & (thickness < 8.0), 0.55, 0.0)

    logit = (
        7.5 * too_cold
        + 6.0 * too_hot
        + 0.16 * gas_damp
        + 0.22 * cold_thick
        + 0.9 * green_operator
        + 0.016 * days_since_calibration
        + 4.0 * (0.86 - np.nan_to_num(arc_stability, nan=0.86))
        + machine_effect
        + shift_effect
        + thin_after_change
        + np.where(joint_type == "lap", 0.2, 0.0)
    )
    # Shift the whole curve until the shop's before-drift defect rate is the one in the settings.
    # Scaling the probabilities instead — the obvious thing — flattens the differences between
    # welds towards the base rate and throws away the signal the model is supposed to find.
    intercept = _solve_intercept(logit[~after_change], settings.base_defect_rate)
    probability = np.clip(_logistic(logit + intercept), 0.0002, 0.98)
    is_defective = rng.random(n) < probability

    frame = pd.DataFrame(
        {
            "weld_id": np.arange(n),
            "laid_on": laid_on,
            "month_index": month_index,
            "batch_id": batch_id,
            "machine_id": machine_id.astype(str),
            "operator_id": operator_id,
            "shift": shift,
            "joint_type": joint_type,
            "wire_supplier": wire_supplier,
            "current_a": current,
            "voltage_v": voltage,
            "wire_feed_m_min": wire_feed,
            "travel_speed_mm_s": travel_speed,
            "gas_flow_l_min": gas_flow,
            "interpass_temp_c": interpass,
            "joint_thickness_mm": thickness,
            "humidity_pct": humidity,
            "days_since_calibration": days_since_calibration,
            "operator_months": operator_months,
            "heat_input_kj_mm": heat_input,
            "arc_stability": arc_stability,
            "true_probability": probability,
            "is_defective": is_defective,
        }
    )
    frame = _add_sensor_problems(frame, settings, rng)
    return frame.sort_values("laid_on", kind="stable").reset_index(drop=True)


def _add_sensor_problems(
    frame: pd.DataFrame, settings: DataSettings, rng: np.random.Generator
) -> pd.DataFrame:
    """Dropouts and stuck sensors, because a shop-floor feed has both."""
    n = len(frame)
    for column in ("gas_flow_l_min", "interpass_temp_c", "arc_stability"):
        dropped = rng.random(n) < settings.missing_rate
        frame.loc[dropped, column] = np.nan

    # A stuck channel reports the same value every weld: plausible on its own, impossible in a run.
    stuck = rng.random(n) < settings.sensor_fault_rate
    frame.loc[stuck, "current_a"] = 0.0
    frame.loc[stuck, "voltage_v"] = 0.0
    return frame


def defect_rate_by_month(frame: pd.DataFrame) -> pd.DataFrame:
    """The shop's defect rate month by month, which is how the drift was first spotted."""
    grouped = frame.groupby("month_index").agg(
        welds=("weld_id", "size"),
        defects=("is_defective", "sum"),
        wire=("wire_supplier", lambda values: values.iloc[0]),
    )
    grouped["defect_rate"] = grouped["defects"] / grouped["welds"]
    return grouped.reset_index()
