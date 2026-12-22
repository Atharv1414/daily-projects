"""Adding up numbers from many trusts without anyone seeing a single trust's numbers.

The protocol of Bonawitz et al. (2017), for a server that follows the rules but is curious:

1. Every trust publishes two public keys.
2. Every trust splits two secrets into shares (Shamir), one share for each other trust, encrypted
   so that the server only passes them on.
3. Every trust uploads its vector plus a mask of its own, plus a mask agreed with each other trust.
   Of the two trusts that share a mask one adds it and the other subtracts it, so they cancel.
4. Some trusts drop out. The survivors hand over just enough shares to remove the leftover masks:
   the self-mask of a trust that did upload, or the pairwise key of one that didn't. Never both for
   one trust, since the two together would unmask its upload.

Numbers are fixed-point integers modulo 2^64, so masking is exact and the sum has no rounding error
beyond the first conversion.
"""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass, field

import numpy as np
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305

FRACTION_BITS = 24
_PRIME = 2**521 - 1
_SHARE_BYTES = 66
_RAW = (serialization.Encoding.Raw, serialization.PublicFormat.Raw)


class AggregationError(RuntimeError):
    """The round can't be completed safely."""


def encode(values: np.ndarray, contributors: int) -> np.ndarray:
    """Real numbers to fixed point, refusing anything that could overflow once summed."""
    values = np.asarray(values, dtype=float)
    limit = 2.0 ** (62 - FRACTION_BITS) / contributors
    if not np.all(np.abs(values) < limit):  # also catches NaN
        raise ValueError("values are too large, or not numbers")
    return np.round(values * 2.0**FRACTION_BITS).astype(np.int64).view(np.uint64)


def decode(total: np.ndarray) -> np.ndarray:
    return total.view(np.int64).astype(float) / 2.0**FRACTION_BITS


def split_secret(secret: bytes, shares: int, threshold: int) -> list[int]:
    """Shamir's scheme: share i is a random polynomial's value at i + 1."""
    if not 1 <= threshold <= shares:
        raise ValueError("threshold must be between 1 and the number of shares")
    polynomial = [int.from_bytes(secret, "big")]
    polynomial += [secrets.randbelow(_PRIME) for _ in range(threshold - 1)]
    out = []
    for x in range(1, shares + 1):
        value = 0
        for coefficient in reversed(polynomial):
            value = (value * x + coefficient) % _PRIME
        out.append(value)
    return out


def join_secret(shares: dict[int, int], length: int = 32) -> bytes:
    """Recovers a secret from {share index: value}, by interpolating at zero."""
    total = 0
    for i, value in shares.items():
        top = bottom = 1
        for j in shares:
            if j != i:
                top = top * (j + 1) % _PRIME
                bottom = bottom * (j - i) % _PRIME
        total = (total + value * top * pow(bottom, -1, _PRIME)) % _PRIME
    try:
        return total.to_bytes(length, "big")
    except OverflowError:
        raise AggregationError("not enough shares, or a damaged one") from None


def _mask(seed: bytes, size: int) -> np.ndarray:
    """A ChaCha20 stream, read as unsigned integers."""
    stream = Cipher(algorithms.ChaCha20(seed, bytes(16)), mode=None).encryptor()
    return np.frombuffer(stream.update(bytes(8 * size)), dtype="<u8")


def _agree(private: X25519PrivateKey, public: bytes, purpose: bytes) -> bytes:
    shared = private.exchange(X25519PublicKey.from_public_bytes(public))
    return hashlib.sha256(purpose + shared).digest()


@dataclass(frozen=True)
class PublicKeys:
    channel: bytes
    mask: bytes


@dataclass
class Client:
    """One trust's side of one round. Keys are used once."""

    index: int
    threshold: int
    _channel: X25519PrivateKey = field(default_factory=X25519PrivateKey.generate, repr=False)
    _pairwise: X25519PrivateKey = field(default_factory=X25519PrivateKey.generate, repr=False)
    _self_seed: bytes = field(default_factory=lambda: secrets.token_bytes(32), repr=False)
    _directory: dict[int, PublicKeys] = field(default_factory=dict, repr=False)
    _received: dict[int, bytes] = field(default_factory=dict, repr=False)
    _answered: bool = False

    def public_keys(self) -> PublicKeys:
        return PublicKeys(
            self._channel.public_key().public_bytes(*_RAW),
            self._pairwise.public_key().public_bytes(*_RAW),
        )

    def share_secrets(self, directory: dict[int, PublicKeys]) -> dict[int, bytes]:
        """Encrypted shares for every trust, itself included."""
        if len(directory) < self.threshold:
            raise AggregationError("too few trusts to start")
        self._directory = dict(directory)
        raw = self._pairwise.private_bytes(
            serialization.Encoding.Raw,
            serialization.PrivateFormat.Raw,
            serialization.NoEncryption(),
        )
        order = sorted(directory)
        key_shares = split_secret(raw, len(order), self.threshold)
        seed_shares = split_secret(self._self_seed, len(order), self.threshold)
        out = {}
        for place, other in enumerate(order):
            plain = b"".join(
                share.to_bytes(_SHARE_BYTES, "big")
                for share in (key_shares[place], seed_shares[place])
            )
            key = _agree(self._channel, directory[other].channel, b"channel")
            nonce = secrets.token_bytes(12)
            label = f"{self.index}>{other}".encode()
            out[other] = nonce + ChaCha20Poly1305(key).encrypt(nonce, plain, label)
        return out

    def receive_shares(self, envelopes: dict[int, bytes]) -> None:
        self._received = dict(envelopes)

    def masked(self, values: np.ndarray) -> np.ndarray:
        """The upload. Masks are agreed only with trusts whose shares arrived."""
        total = values + _mask(self._self_seed, len(values))
        for other in self._received:
            if other != self.index:
                seed = _agree(self._pairwise, self._directory[other].mask, b"mask")
                mask = _mask(seed, len(values))
                total = total + mask if self.index < other else total - mask
        return total

    def reveal(self, survivors: set[int], dropped: set[int]) -> dict[int, tuple[str, int]]:
        """Shares that let the server finish. Refuses any request that would expose a trust."""
        if self._answered:
            raise AggregationError("already answered this round")
        if survivors & dropped:
            raise AggregationError("asked for both secrets of one trust")
        if len(survivors) < self.threshold:
            raise AggregationError("too few trusts left to hide any one of them")
        self._answered = True
        out = {}
        for other in survivors | dropped:
            envelope = self._received[other]
            key = _agree(self._channel, self._directory[other].channel, b"channel")
            label = f"{other}>{self.index}".encode()
            try:
                plain = ChaCha20Poly1305(key).decrypt(envelope[:12], envelope[12:], label)
            except InvalidTag:
                raise AggregationError(f"share from trust {other} was altered") from None
            key_share, seed_share = plain[:_SHARE_BYTES], plain[_SHARE_BYTES:]
            if other in survivors:
                out[other] = ("seed", int.from_bytes(seed_share, "big"))
            else:
                out[other] = ("key", int.from_bytes(key_share, "big"))
        return out


@dataclass(frozen=True)
class Transcript:
    """What the server saw, for the tests and the demonstration."""

    uploads: dict[int, np.ndarray]
    survivors: tuple[int, ...]
    bytes_per_trust: int


def secure_sum(
    values: dict[int, np.ndarray], threshold: int, offline: frozenset[int] = frozenset()
) -> tuple[np.ndarray, Transcript]:
    """Runs one round in-process. `offline` trusts vanish after sharing secrets, the hardest moment.

    Returns the sum over the trusts that stayed.
    """
    if threshold * 2 <= len(values):
        raise ValueError("the threshold must be more than half the trusts")
    clients = {index: Client(index, threshold) for index in values}
    directory = {index: client.public_keys() for index, client in clients.items()}
    envelopes = {index: client.share_secrets(directory) for index, client in clients.items()}
    for index, client in clients.items():
        client.receive_shares({sender: sent[index] for sender, sent in envelopes.items()})

    uploads = {
        index: client.masked(values[index])
        for index, client in clients.items()
        if index not in offline
    }
    survivors, dropped = set(uploads), set(values) - set(uploads)
    if len(survivors) < threshold:
        raise AggregationError(f"{len(survivors)} trusts left, {threshold} needed")
    answers = {index: clients[index].reveal(survivors, dropped) for index in survivors}

    total = np.sum(list(uploads.values()), axis=0, dtype=np.uint64)
    place = {index: position for position, index in enumerate(sorted(values))}
    helpers = sorted(survivors)[:threshold]
    size = len(total)
    for index in survivors:
        shares = {place[helper]: answers[helper][index][1] for helper in helpers}
        total = total - _mask(join_secret(shares), size)
    for index in dropped:
        shares = {place[helper]: answers[helper][index][1] for helper in helpers}
        private = X25519PrivateKey.from_private_bytes(join_secret(shares))
        for other in survivors:
            mask = _mask(_agree(private, directory[other].mask, b"mask"), size)
            # The survivor added this mask if its index is lower, so take it away again.
            total = total - mask if other < index else total + mask
    sent = 64 + sum(map(len, envelopes[helpers[0]].values())) + 8 * size
    sent += (_SHARE_BYTES + 1) * len(values)
    return total, Transcript(uploads, tuple(sorted(survivors)), sent)
