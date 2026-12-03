from datetime import date

import pandas as pd
import pytest

from workforce_pay_gap_bi.generator import Generated, generate
from workforce_pay_gap_bi.warehouse import build


@pytest.fixture(scope="session")
def data() -> Generated:
    return generate(seed=7, scale=0.5)


@pytest.fixture(scope="session")
def con(data):
    connection, _ = build(data)
    return connection


def _event(i, emp, kind, day, recorded=None, **kw):
    return {
        "event_id": i,
        "employee_id": emp,
        "event_type": kind,
        "effective_date": day,
        "recorded_at": pd.Timestamp(recorded or day),
        "unit_id": kw.get("unit"),
        "grade": kw.get("grade"),
        "annual_salary": kw.get("salary"),
        "fte": kw.get("fte"),
        "leave_reason": kw.get("reason"),
        "requisition_id": None,
    }


def _pay(
    emp,
    period,
    hours,
    basic,
    allowances=0.0,
    overtime=0.0,
    bonus=0.0,
    reduced=False,
    days_employed=30,
):
    return {
        "employee_id": emp,
        "pay_period": period,
        "period_days": 30,
        "days_employed": days_employed,
        "unit_id": "U002",
        "grade": "G3",
        "contract_hours": hours,
        "basic_pay": basic,
        "allowances": allowances,
        "overtime_pay": overtime,
        "bonus_pay": bonus,
        "reduced_pay_leave": reduced,
    }


@pytest.fixture
def tiny() -> Generated:
    """Five people with hand-picked pay so every pay gap figure can be worked out by hand.

    Hourly rates in April 2026 (ordinary pay x 7 / 30 days / weekly hours):
      M 1: 3000 -> 3000*7/30/37.5 = 18.67   M 2: 6000 -> 37.33 (plus overtime, ignored)
      F 3: 3000 -> 18.67                    F 4: 1500 for 18.75 h -> 18.67
      F 5: on reduced pay for maternity leave -> excluded from hourly figures
    """
    d = date
    org = pd.DataFrame(
        [
            {"unit_id": "U000", "parent_id": None, "name": "Group", "level": 0},
            {"unit_id": "U001", "parent_id": "U000", "name": "Division A", "level": 1},
            {"unit_id": "U002", "parent_id": "U001", "name": "Dept A1", "level": 2},
        ]
    )
    events = [
        _event(1, 1, "HIRE", d(2020, 1, 1), unit="U002", grade="G3", salary=36000, fte=1.0),
        _event(2, 2, "HIRE", d(2020, 1, 1), unit="U002", grade="G6", salary=72000, fte=1.0),
        _event(3, 3, "HIRE", d(2021, 1, 1), unit="U002", grade="G3", salary=36000, fte=1.0),
        _event(4, 4, "HIRE", d(2021, 1, 1), unit="U002", grade="G3", salary=36000, fte=0.5),
        _event(5, 5, "HIRE", d(2021, 1, 1), unit="U002", grade="G3", salary=36000, fte=1.0),
        _event(6, 5, "LEAVE_START", d(2026, 1, 10)),
        # a duplicate re-send and a mistyped salary that was corrected later the same day
        _event(
            7,
            1,
            "HIRE",
            d(2020, 1, 1),
            recorded=d(2020, 1, 2),
            unit="U002",
            grade="G3",
            salary=36000,
            fte=1.0,
        ),
        _event(8, 3, "PAY_CHANGE", d(2025, 4, 1), recorded=d(2025, 4, 1), salary=360000),
        _event(9, 3, "PAY_CHANGE", d(2025, 4, 1), recorded=d(2025, 4, 3), salary=36000),
        # a transfer and a termination on the same day: the person must end up 'left'
        _event(10, 4, "TRANSFER", d(2026, 6, 30), unit="U002"),
        _event(11, 4, "TERMINATION", d(2026, 6, 30), reason="Resignation"),
    ]
    payroll = [
        _pay(1, d(2026, 4, 1), 37.5, 3000.0),
        _pay(2, d(2026, 4, 1), 37.5, 6000.0, overtime=900.0),
        _pay(3, d(2026, 4, 1), 37.5, 3000.0),
        _pay(4, d(2026, 4, 1), 18.75, 1500.0),
        _pay(5, d(2026, 4, 1), 37.5, 1000.0, reduced=True),
        _pay(1, d(2026, 3, 1), 37.5, 3000.0, bonus=1000.0),
        _pay(2, d(2026, 3, 1), 37.5, 6000.0, bonus=3000.0),
        _pay(3, d(2026, 3, 1), 37.5, 3000.0, bonus=1000.0),
        _pay(5, d(2026, 3, 1), 37.5, 1000.0, reduced=True),
    ]
    employees = pd.DataFrame(
        [
            {"employee_id": i, "gender": g, "birth_date": d(1990, 1, 1)}
            for i, g in [(1, "M"), (2, "M"), (3, "F"), (4, "F"), (5, "F")]
        ]
    )
    grades = pd.DataFrame(
        [
            {"grade": "G3", "salary_min": 28000, "salary_max": 32500, "bonus_target": 0.02},
            {"grade": "G6", "salary_min": 48000, "salary_max": 60000, "bonus_target": 0.08},
        ]
    )
    ev = pd.DataFrame(events)
    ev["annual_salary"] = ev["annual_salary"].astype("Int64")
    requisitions = pd.DataFrame(
        [
            {
                "requisition_id": "R00001",
                "division": "Division A",
                "unit_id": "U002",
                "opened_on": d(2026, 1, 5),
                "filled_on": d(2026, 2, 20),
            }
        ]
    )
    applications = pd.DataFrame(
        [
            {
                "application_id": "A000001",
                "requisition_id": "R00001",
                "candidate_gender": "F",
                "source": "Referral",
                "withdrew": False,
                "applied_at": d(2026, 1, 6),
                "screened_at": d(2026, 1, 8),
                "interviewed_at": d(2026, 1, 15),
                "offered_at": d(2026, 1, 20),
                "accepted_at": d(2026, 1, 22),
                "started_at": d(2026, 2, 20),
            }
        ]
    )
    return Generated(org, grades, employees, ev, pd.DataFrame(payroll), requisitions, applications)


@pytest.fixture
def tiny_con(tiny):
    connection, _ = build(tiny)
    return connection
