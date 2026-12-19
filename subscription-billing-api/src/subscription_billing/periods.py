"""Billing-period arithmetic with an anchor day, so 31 Jan renews on 28 Feb and then 31 Mar."""

from __future__ import annotations

import calendar
from datetime import date


def add_months(start: date, months: int, anchor_day: int) -> date:
    """Move ``months`` calendar months from ``start``, landing on ``anchor_day`` or the month's last day."""
    if not 1 <= anchor_day <= 31:
        raise ValueError("anchor_day must be between 1 and 31")
    index = start.month - 1 + months
    year, month = start.year + index // 12, index % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(anchor_day, last_day))


def interval_months(interval: str) -> int:
    """Length of a plan interval in months."""
    try:
        return {"month": 1, "year": 12}[interval]
    except KeyError as exc:
        raise ValueError(f"unknown interval {interval!r}") from exc


def next_period_end(period_start: date, interval: str, anchor_day: int) -> date:
    """End (exclusive) of the period that starts on ``period_start``."""
    return add_months(period_start, interval_months(interval), anchor_day)
