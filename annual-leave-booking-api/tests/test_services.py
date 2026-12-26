from datetime import date

import pytest
from conftest import TODAY
from sqlalchemy import select

from leave_booking import services
from leave_booking.errors import Conflict, DomainError, Forbidden, NotFound
from leave_booking.models import ApiKey, AuditEvent, CarryOver, Status


def test_full_time_balance_takes_bank_holidays_out_of_allowance(org):
    balance = services.compute_balance(org.session, org.staff[0], 2027)
    assert (balance.allowance, balance.bank_holidays, balance.available) == (33, 8, 25)


def test_part_time_balance(org):
    balance = services.compute_balance(org.session, org.part_timer, 2027)
    # (25 + 8) x 3/5 = 19.8 -> 20; six 2027 bank holidays fall on Mon-Wed.
    assert (balance.allowance, balance.bank_holidays, balance.available) == (20, 6, 14)
    assert balance.statutory_minimum == pytest.approx(16.8)


def test_starter_gets_pro_rata_allowance(org):
    starter = org.add("New Starter", start_date=date(2027, 7, 1))
    balance = services.compute_balance(org.session, starter, 2027)
    assert (balance.allowance, balance.bank_holidays, balance.available) == (17, 3, 14)


def test_create_employee_validation(org):
    with pytest.raises(DomainError, match="statutory"):
        org.add("Too Few", contractual_days=15)
    with pytest.raises(Conflict):
        org.add("Staff 0")  # same email
    with pytest.raises(NotFound):
        org.add("No Team", team=999)
    with pytest.raises(DomainError, match="before the start"):
        org.add("Backwards", start_date=date(2027, 5, 1), end_date=date(2027, 4, 1))
    with pytest.raises(Conflict):
        services.create_team(org.session, "Dispatch", 1)


def test_submit_then_approve_moves_days_from_pending_to_approved(org):
    worker = org.staff[0]
    request = org.book(worker, date(2027, 6, 7), date(2027, 6, 11))
    assert services.compute_balance(org.session, worker, 2027).pending == 5
    services.approve_request(org.session, org.manager, request.id, comment="Enjoy")
    balance = services.compute_balance(org.session, worker, 2027)
    assert (balance.pending, balance.approved, balance.available) == (0, 5, 20)
    actions = org.session.scalars(select(AuditEvent.action).where(AuditEvent.request_id == request.id)).all()
    assert actions == ["submitted", "approved"]


def test_submission_rules(org):
    worker = org.staff[0]
    org.book(worker, date(2027, 6, 7), date(2027, 6, 11))
    with pytest.raises(Conflict) as exc:
        org.book(worker, date(2027, 6, 10), date(2027, 6, 14))
    assert exc.value.code == "overlapping_request"
    with pytest.raises(DomainError) as exc:
        org.book(worker, date(2027, 8, 2), date(2027, 9, 17))  # 34 days
    assert exc.value.code == "insufficient_balance"
    assert exc.value.details == {"requested": 34, "available": 20}
    with pytest.raises(DomainError, match="past"):
        services.submit_request(
            org.session, worker, start=date(2027, 1, 1), end=date(2027, 1, 1), today=TODAY
        )
    with pytest.raises(Forbidden):
        org.book(worker, date(2027, 7, 1), employee_id=org.staff[1].id)
    leaver = org.add("Leaver", end_date=date(2027, 3, 31))
    with pytest.raises(DomainError, match="outside"):
        org.book(leaver, date(2027, 4, 5))


def test_hr_can_record_past_leave_for_someone_else(org):
    request = services.submit_request(
        org.session,
        org.hr,
        start=date(2026, 12, 29),
        end=date(2026, 12, 29),
        today=TODAY,
        employee_id=org.staff[1].id,
    )
    assert request.employee_id == org.staff[1].id and request.days == 1


def test_cover_rule_blocks_approval_and_hr_can_override_with_a_reason(org):
    day = date(2027, 6, 14)  # Monday: 5 people scheduled, minimum cover 3
    org.book_and_approve(org.staff[0], day)
    org.book_and_approve(org.staff[1], day, end_half=True)  # half a day still counts as away
    third = org.book(org.staff[2], day)
    assert services.cover_shortfalls(org.session, third) == [
        {"date": "2027-06-14", "remaining": 2, "min_cover": 3}
    ]
    with pytest.raises(Conflict) as exc:
        services.approve_request(org.session, org.manager, third.id)
    assert exc.value.code == "below_minimum_cover"
    with pytest.raises(Forbidden):
        services.approve_request(org.session, org.manager, third.id, override_cover=True)
    with pytest.raises(DomainError, match="why"):
        services.approve_request(org.session, org.hr, third.id, override_cover=True)
    approved = services.approve_request(org.session, org.hr, third.id, "Agency cover booked", True)
    assert approved.status == Status.APPROVED.value and approved.cover_override


def test_part_timers_only_count_on_their_days(org):
    thursday = date(2027, 6, 17)  # the part-timer is not in, so 4 scheduled
    org.book_and_approve(org.staff[0], thursday)
    request = org.book(org.staff[1], thursday)
    assert services.cover_shortfalls(org.session, request) == [
        {"date": "2027-06-17", "remaining": 2, "min_cover": 3}
    ]


def test_who_can_decide(org):
    request = org.book(org.staff[0], date(2027, 5, 7))
    other_manager = org.add("Other Manager", role="manager")
    with pytest.raises(NotFound):  # not even told that the request exists
        services.approve_request(org.session, other_manager, request.id)
    own = org.book(org.manager, date(2027, 5, 10))
    with pytest.raises(Forbidden):
        services.approve_request(org.session, org.manager, own.id)
    services.reject_request(org.session, org.manager, request.id, "Stock take that week")
    with pytest.raises(Conflict, match="already rejected"):
        services.approve_request(org.session, org.manager, request.id)
    with pytest.raises(Conflict):
        services.cancel_request(org.session, org.staff[0], request.id, TODAY)
    with pytest.raises(NotFound):
        services.approve_request(org.session, org.manager, 999)


def test_cancelling(org):
    worker = org.staff[0]
    request = org.book_and_approve(worker, date(2027, 2, 8), date(2027, 2, 9))
    with pytest.raises(Conflict, match="started"):
        services.cancel_request(org.session, worker, request.id, date(2027, 2, 8))
    with pytest.raises(NotFound):
        services.cancel_request(org.session, org.staff[1], request.id, TODAY)
    with pytest.raises(Forbidden):  # a manager can see it, but cancelling is for the person or HR
        services.cancel_request(org.session, org.manager, request.id, TODAY)
    services.cancel_request(org.session, org.hr, request.id, date(2027, 2, 8))
    assert services.compute_balance(org.session, worker, 2027).available == 25


def test_list_requests_respects_visibility(org):
    org.book(org.staff[0], date(2027, 3, 1))
    org.book(org.staff[1], date(2027, 3, 2))
    assert len(services.list_requests(org.session, org.staff[0])) == 1
    assert len(services.list_requests(org.session, org.manager)) == 2
    assert len(services.list_requests(org.session, org.hr, status="pending")) == 2
    assert services.list_requests(org.session, org.hr, status="approved") == []


def test_team_calendar(org):
    org.team.min_cover = 2
    org.book_and_approve(org.staff[0], date(2027, 5, 28), date(2027, 6, 1))
    org.book_and_approve(org.staff[1], date(2027, 5, 28), date(2027, 5, 28))
    org.book_and_approve(org.part_timer, date(2027, 5, 26), date(2027, 5, 26))
    calendar = services.team_calendar(
        org.session, org.manager, org.team.id, date(2027, 5, 26), date(2027, 6, 1)
    )
    days = {d["date"]: d for d in calendar["days"]}
    assert days["2027-05-31"]["bank_holiday"] and days["2027-05-31"]["scheduled"] == 0
    assert days["2027-05-28"]["on_leave"] == ["Staff 0", "Staff 1"]
    assert days["2027-05-28"]["present"] == 2 and not days["2027-05-28"]["below_cover"]
    assert days["2027-05-29"]["scheduled"] == 0  # Saturday
    with pytest.raises(Forbidden):
        services.team_calendar(
            org.session,
            org.add("Outsider", team=org.hr_team.id),
            org.team.id,
            date(2027, 5, 1),
            date(2027, 5, 2),
        )
    with pytest.raises(DomainError, match="at most"):
        services.team_calendar(org.session, org.hr, org.team.id, date(2027, 1, 1), date(2027, 6, 1))


def test_year_end_close_caps_carry_over_and_can_be_rerun(org):
    worker = org.staff[0]
    org.book_and_approve(worker, date(2027, 6, 7), date(2027, 6, 25))  # 15 days, 10 left
    org.book(org.staff[1], date(2027, 7, 5))  # pending at year end: still unused
    with pytest.raises(Forbidden):
        services.close_year(org.session, org.manager, 2027)
    rows = {r["name"]: r for r in services.close_year(org.session, org.hr, 2027)}
    assert rows["Staff 0"] == {
        "employee_id": worker.id,
        "name": "Staff 0",
        "unused": 10,
        "carried_over": 5,
        "forfeited": 5,
    }
    assert rows["Staff 1"]["unused"] == 25
    services.close_year(org.session, org.hr, 2027, cap=8)
    assert len(org.session.scalars(select(CarryOver).where(CarryOver.employee_id == worker.id)).all()) == 1
    assert services.compute_balance(org.session, worker, 2028).carried_over == 8


def _carried(org, worker, year):
    return services.compute_balance(org.session, worker, year).carried_over


def test_leave_approved_after_the_close_comes_out_of_the_carry_over(org):
    worker = org.staff[0]
    org.book_and_approve(worker, date(2027, 6, 7), date(2027, 6, 30))  # 18 days, 7 left
    two_days = org.book(worker, date(2027, 12, 20), date(2027, 12, 21))
    five_days = org.book(worker, date(2027, 12, 13), date(2027, 12, 17))
    services.close_year(org.session, org.hr, 2027)  # both undecided: 5 days carried, 2 forfeited
    services.approve_request(org.session, org.manager, two_days.id)
    assert _carried(org, worker, 2028) == 5  # the two forfeited days covered it
    services.approve_request(org.session, org.manager, five_days.id)
    assert _carried(org, worker, 2028) == 0
    assert services.compute_balance(org.session, worker, 2027).available == 0
    audit = select(AuditEvent.detail).where(AuditEvent.action == "carry_over_reduced")
    assert org.session.scalars(audit).all() == ["5.0 days"]


def test_leave_approved_after_the_close_is_refused_if_the_carried_days_are_spent(org):
    worker = org.staff[0]
    late = org.book(worker, date(2027, 6, 7), date(2027, 7, 9))  # all 25 days, never decided
    services.close_year(org.session, org.hr, 2027)
    org.book_and_approve(worker, date(2028, 6, 5), date(2028, 7, 14))  # 25 days + the 5 carried
    with pytest.raises(Conflict) as exc:
        services.approve_request(org.session, org.manager, late.id)
    assert exc.value.code == "carry_over_already_used"
    assert late.status == Status.PENDING.value and _carried(org, worker, 2028) == 5


def test_late_approval_reaches_through_two_closed_years(org):
    worker = org.staff[0]
    late = org.book(org.hr, date(2025, 6, 2), date(2025, 7, 4), employee_id=worker.id)  # 25 days
    services.close_year(org.session, org.hr, 2025)
    recorded = org.book(org.hr, date(2026, 6, 1), date(2026, 7, 3), employee_id=worker.id)  # 25 days
    services.approve_request(org.session, org.manager, recorded.id)
    services.close_year(org.session, org.hr, 2026)  # the 5 days left are the ones from 2025
    assert (_carried(org, worker, 2026), _carried(org, worker, 2027)) == (5, 5)
    services.approve_request(org.session, org.manager, late.id)
    assert (_carried(org, worker, 2026), _carried(org, worker, 2027)) == (0, 0)


def test_leaver_settlement_pays_untaken_leave(org):
    worker = org.staff[0]
    org.book_and_approve(worker, date(2027, 2, 1), date(2027, 2, 5))
    org.book_and_approve(worker, date(2027, 7, 29), date(2027, 8, 4))  # crosses the leaving date
    result = services.leaver_settlement(org.session, org.hr, worker.id, date(2027, 7, 31))
    # 33 x 212/365 = 19.2 -> 19.5 accrued; 5 bank holidays; 5 + 2 days taken.
    assert result["accrued"] == 19.5
    assert (result["bank_holidays_taken"], result["leave_taken"], result["booked_after_leaving"]) == (5, 7, 3)
    assert result["balance_days"] == 7.5
    assert (result["daily_rate"], result["amount"], result["outcome"]) == ("100.00", "750.00", "pay_in_lieu")


def test_leaver_who_took_leave_in_advance_owes_days(org):
    worker = org.staff[2]
    org.book_and_approve(worker, date(2027, 1, 18), date(2027, 2, 5))  # 15 days in January
    result = services.leaver_settlement(org.session, org.manager, worker.id, date(2027, 2, 26))
    assert result["balance_days"] == -10.5 and result["amount"] == "-1050.00"
    assert result["outcome"] == "recover"
    with pytest.raises(Forbidden):
        services.leaver_settlement(org.session, org.staff[0], worker.id, date(2027, 2, 26))
    with pytest.raises(DomainError):
        services.leaver_settlement(org.session, org.hr, worker.id, date(2019, 1, 1))


def test_api_keys_are_hashed(org):
    key = services.issue_api_key(org.session, org.staff[0])
    assert services.employee_by_key(org.session, key).id == org.staff[0].id
    assert services.employee_by_key(org.session, key + "x") is None
    stored = org.session.scalars(select(ApiKey.key_hash)).all()
    assert key not in stored and services.hash_key(key) in stored
