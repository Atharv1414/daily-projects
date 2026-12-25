"""Packed storage: several small numbers per byte, and a layer that computes straight from them."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .quantise import Levels, Scheme

Array = np.ndarray


def pack(levels: Array, bits: int) -> Array:
    """Pack whole numbers below ``2**bits`` end to end, most significant bit first."""
    flat = np.asarray(levels, dtype=np.uint8).ravel()
    if flat.size and int(flat.max()) >= 2**bits:
        raise ValueError(f"A level does not fit in {bits} bits")
    if bits == 8:
        return flat.copy()
    as_bits = np.unpackbits(flat[:, None], axis=1)[:, 8 - bits :]
    return np.packbits(as_bits)


def unpack(packed: Array, bits: int, count: int) -> Array:
    if bits == 8:
        return packed[:count].copy()
    if bits == 4:
        # The common case, without going through single bits.
        both = np.empty(packed.size * 2, dtype=np.uint8)
        both[0::2] = packed >> 4
        both[1::2] = packed & 15
        return both[:count]
    as_bits = np.unpackbits(packed, count=count * bits).reshape(count, bits)
    return (as_bits @ (1 << np.arange(bits - 1, -1, -1))).astype(np.uint8)


@dataclass(frozen=True)
class Packed:
    """A weight matrix held as packed levels.

    With ``keep`` the 32-bit weights are rebuilt once and kept, which is as fast as the original and
    saves disk but not memory. Without it they are rebuilt for every call and thrown away.
    """

    data: Array
    scale: Array
    zero: Array
    shape: tuple[int, int]
    scheme: Scheme
    keep: bool = True
    _kept: dict[str, Array] = field(default_factory=dict, repr=False, compare=False)

    @classmethod
    def from_levels(cls, levels: Levels, keep: bool = True) -> Packed:
        rows, columns = levels.q.shape
        return cls(
            pack(levels.q, levels.scheme.bits),
            levels.scale.astype(np.float16),
            levels.zero.astype(np.uint8),
            (rows, columns),
            levels.scheme,
            keep,
        )

    def weights(self) -> Array:
        q = unpack(self.data, self.scheme.bits, self.shape[0] * self.shape[1]).reshape(self.shape)
        return Levels(q, self.scale, self.zero, self.scheme).weights()

    def __call__(self, x: Array) -> Array:
        if not self.keep:
            return x @ self.weights().T
        if "w" not in self._kept:
            self._kept["w"] = self.weights()
        return x @ self._kept["w"].T

    @property
    def nbytes(self) -> int:
        """Bytes in the file: levels, 16-bit scales and 8-bit zero points."""
        if self.scheme.group is None:
            return self.data.nbytes + 3
        return self.data.nbytes + self.scale.nbytes + self.zero.nbytes

    @property
    def bits_per_weight(self) -> float:
        return self.nbytes * 8 / (self.shape[0] * self.shape[1])
