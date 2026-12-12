from __future__ import annotations

import random
from datetime import datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from cargo_bike_courier.errors import Unauthorised
from cargo_bike_courier.security import (
    CROCKFORD,
    LoginThrottle,
    check_digit,
    issue_token,
    new_tracking_code,
    normalise_tracking_code,
    read_token,
)

SECRET = "x" * 40
NOW = datetime(2026, 12, 12, 10, 0)


def test_token_round_trip_and_expiry():
    token = issue_token(SECRET, 7, NOW, timedelta(hours=1))
    assert read_token(SECRET, token, NOW + timedelta(minutes=59)) == 7
    with pytest.raises(Unauthorised, match="expired"):
        read_token(SECRET, token, NOW + timedelta(hours=1))


@pytest.mark.parametrize("mangle", ["wrong-secret", "tamper", "garbage", "no-dot"])
def test_bad_tokens_are_refused(mangle):
    token = issue_token(SECRET, 7, NOW, timedelta(hours=1))
    payload, sig = token.split(".")
    bad = {
        "wrong-secret": issue_token("y" * 40, 7, NOW, timedelta(hours=1)),
        "tamper": payload[:-2] + ("A" if payload[-2] != "A" else "B") + payload[-1] + "." + sig,
        "garbage": "%%%.%%%",
        "no-dot": payload,
    }[mangle]
    with pytest.raises(Unauthorised):
        read_token(SECRET, bad, NOW)


def test_tracking_codes_validate_and_forgive_look_alikes():
    code = new_tracking_code(random.Random(1))  # type: ignore[arg-type]
    assert normalise_tracking_code(code) == code
    assert normalise_tracking_code(code.lower().replace("-", " ")) == code
    assert normalise_tracking_code(code[3:].replace("0", "O")) == code
    assert normalise_tracking_code("SS-12345") is None
    assert normalise_tracking_code("not a code") is None


@given(st.text(alphabet=CROCKFORD, min_size=5, max_size=5), st.integers(0, 4), st.integers(1, 31))
def test_check_digit_catches_single_substitutions(body, position, shift):
    original = CROCKFORD.index(body[position])
    replacement = CROCKFORD[(original + shift) % 32]
    if {body[position], replacement} == {"0", "Z"}:
        return  # the one documented blind spot
    typo = body[:position] + replacement + body[position + 1 :]
    assert check_digit(typo) != check_digit(body)


def test_login_throttle_locks_then_forgets():
    throttle = LoginThrottle(3, timedelta(minutes=10))
    for i in range(3):
        assert not throttle.locked(1, NOW)
        throttle.record_failure(1, NOW + timedelta(seconds=i))
    assert throttle.locked(1, NOW + timedelta(minutes=5))
    assert not throttle.locked(2, NOW)
    assert not throttle.locked(1, NOW + timedelta(minutes=11))
