import pytest
from hypothesis import given
from hypothesis import strategies as st

from brindlecombe_fibre import domain
from brindlecombe_fibre.domain import PremiseKind


@pytest.mark.parametrize(
    ("premises", "pledged", "met"),
    [(100, 34, False), (100, 35, True), (120, 41, False), (120, 42, True), (7, 3, True)],
)
def test_take_up_threshold_rounds_up_without_float_noise(premises, pledged, met):
    case = domain.build_case(premises, pledged, 10**9, 0, 1000)
    assert case.take_up_met is met


def test_funding_counts_vouchers_and_margin_over_the_term():
    # 10 pledges at £33 a month: 33 * 24 * 0.6 = £475.20 each, plus £1,500 vouchers each.
    case = domain.build_case(50, 10, 33_000, 1_500_000, 4_000_000)
    assert case.pledged_value_pence == 1_500_000 + 475_200
    assert case.funding == pytest.approx(1_975_200 / 4_000_000, abs=1e-4)
    assert not case.funding_met
    assert case.value_still_needed_pence == 2_000_000 - 1_975_200


def test_go_needs_both_thresholds():
    assert not domain.build_case(100, 90, 1, 0, 10**9).go  # people, but no money
    assert not domain.build_case(100, 10, 10**9, 0, 100).go  # money, but few people
    assert domain.build_case(100, 40, 10**9, 0, 100).go


@pytest.mark.parametrize("bad", [(0, 0, 0, 0, 100), (10, 0, 0, 0, 0)])
def test_build_case_rejects_impossible_areas(bad):
    with pytest.raises(ValueError):
        domain.build_case(*bad)


def test_vouchers_only_for_rural_premises():
    assert domain.voucher_pence(PremiseKind.HOME, rural=False) == 0
    assert domain.voucher_pence(PremiseKind.HOME, rural=True) == 150_000
    assert domain.voucher_pence(PremiseKind.BUSINESS, rural=True) == 350_000


def test_business_plan_is_for_businesses_only():
    business = domain.PLANS_BY_CODE["business-900"]
    assert not domain.plan_allowed(business, PremiseKind.HOME)
    assert domain.plan_allowed(business, PremiseKind.BUSINESS)
    assert domain.plan_allowed(domain.PLANS_BY_CODE["village-150"], PremiseKind.BUSINESS)


@pytest.mark.parametrize(
    ("email", "masked"),
    [("jo.bloggs@example.org", "j***@example.org"), ("x@y.uk", "x***@y.uk"), ("broken", "***")],
)
def test_mask_email(email, masked):
    assert domain.mask_email(email) == masked


def test_format_pounds():
    assert domain.format_pounds(1_234_500) == "£12,345"
    assert domain.format_pounds(3_350) == "£33.50"


@given(
    premises=st.integers(1, 2000),
    pledged=st.integers(0, 2000),
    monthly=st.integers(0, 10**8),
    cost=st.integers(1, 10**10),
)
def test_one_more_pledge_never_moves_an_area_backwards(premises, pledged, monthly, cost):
    pledged = min(pledged, premises - 1)
    before = domain.build_case(premises, pledged, monthly, 0, cost)
    after = domain.build_case(premises, pledged + 1, monthly + 2600, 0, cost)
    assert after.pledges_still_needed <= before.pledges_still_needed
    assert after.value_still_needed_pence <= before.value_still_needed_pence
    assert before.take_up_met <= after.take_up_met
    assert (before.pledges_still_needed == 0) == before.take_up_met
