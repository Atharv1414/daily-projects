from __future__ import annotations

import contextlib

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from federated_readmission.secure_aggregation import (
    AggregationError,
    Client,
    decode,
    encode,
    join_secret,
    secure_sum,
    split_secret,
)


def vectors(rng, trusts=6, size=50):
    return {i: encode(rng.normal(0, 5, size), trusts) for i in range(trusts)}


def clients_after_sharing(count=5, threshold=3):
    clients = {i: Client(i, threshold) for i in range(count)}
    directory = {i: c.public_keys() for i, c in clients.items()}
    sent = {i: c.share_secrets(directory) for i, c in clients.items()}
    for i, client in clients.items():
        client.receive_shares({j: sent[j][i] for j in clients})
    return clients, sent


@pytest.mark.parametrize("offline", [set(), {0}, {5}, {1, 4}])
def test_sum_is_exact_whoever_drops_out(rng, offline):
    values = vectors(rng)
    total, transcript = secure_sum(values, 4, frozenset(offline))
    expected = np.sum([v for i, v in values.items() if i not in offline], axis=0, dtype=np.uint64)
    np.testing.assert_array_equal(total, expected)
    assert set(transcript.survivors) == set(values) - offline


def test_uploads_look_like_noise(rng):
    values = {i: encode(np.zeros(20_000), 5) for i in range(5)}
    _, transcript = secure_sum(values, 3)
    upload = transcript.uploads[2]
    bits = np.unpackbits(upload.view(np.uint8))
    assert abs(bits.mean() - 0.5) < 0.005
    assert len(np.unique(upload)) == len(upload)


def test_masks_are_fresh_every_round(rng):
    values = vectors(rng)
    first, second = (secure_sum(values, 4)[1].uploads[0] for _ in range(2))
    assert not np.array_equal(first, second)


def test_too_many_dropouts_stop_the_round(rng):
    with pytest.raises(AggregationError, match="3 trusts left, 4 needed"):
        secure_sum(vectors(rng), 4, frozenset({0, 1, 2}))


def test_a_threshold_of_half_or_less_is_refused(rng):
    with pytest.raises(ValueError, match="more than half"):
        secure_sum(vectors(rng), 3)


def test_a_client_never_gives_both_secrets_of_one_trust():
    clients, _ = clients_after_sharing()
    with pytest.raises(AggregationError, match="both secrets"):
        clients[0].reveal({0, 1, 2, 3}, {3, 4})
    clients[1].reveal({0, 1, 2, 3}, {4})
    with pytest.raises(AggregationError, match="already answered"):
        clients[1].reveal({0, 1, 2, 4}, {3})


def test_a_client_refuses_to_leave_a_trust_exposed():
    clients, _ = clients_after_sharing()
    with pytest.raises(AggregationError, match="too few"):
        clients[0].reveal({0, 1}, {2, 3, 4})


def test_an_altered_share_is_noticed():
    clients, sent = clients_after_sharing()
    damaged = bytearray(sent[1][0])
    damaged[20] ^= 1
    clients[0].receive_shares({**{j: sent[j][0] for j in clients}, 1: bytes(damaged)})
    with pytest.raises(AggregationError, match="trust 1 was altered"):
        clients[0].reveal(set(clients), set())


def test_secrets_do_not_show_when_printed():
    assert "_self_seed" not in repr(Client(0, 2))


@settings(max_examples=25, deadline=None)
@given(secret=st.binary(min_size=32, max_size=32), data=st.data())
def test_any_threshold_of_shares_recovers_the_secret(secret, data):
    count = data.draw(st.integers(2, 9))
    threshold = data.draw(st.integers(1, count))
    shares = split_secret(secret, count, threshold)
    chosen = data.draw(st.permutations(range(count)))[:threshold]
    assert join_secret({i: shares[i] for i in chosen}) == secret


def test_one_share_too_few_gives_nothing():
    shares = split_secret(b"\x07" * 32, 5, 3)
    # The usual outcome is an error: the guess is far too big to be a key.
    with contextlib.suppress(AggregationError):
        assert join_secret({0: shares[0], 1: shares[1]}) != b"\x07" * 32


@pytest.mark.parametrize("bad", [np.nan, np.inf, 1e15])
def test_numbers_that_would_overflow_are_refused(bad):
    with pytest.raises(ValueError):
        encode(np.array([bad]), 12)


def test_fixed_point_round_trip_keeps_seven_decimals(rng):
    values = rng.normal(0, 1000, 500)
    np.testing.assert_allclose(decode(encode(values, 12)), values, atol=2**-24)
