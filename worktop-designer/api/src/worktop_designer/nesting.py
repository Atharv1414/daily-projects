"""Nest the cut list onto stock blanks (first-fit decreasing, then shrink blanks).

Material is charged by the blanks a design uses, not by its area, so a 1,900 mm and a
1,950 mm piece that share one 4,000 mm blank cost much less than two 3,000 mm blanks. That
is the main reason two designs of the same area can have very different prices.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import catalogue as cat
from .design import Piece


@dataclass
class Placement:
    name: str
    start: int  # mm from the blank's left end, including the trim
    length: int
    depth: int


@dataclass
class Blank:
    width: int
    length: int
    placements: list[Placement] = field(default_factory=list)

    @property
    def used(self) -> int:
        if not self.placements:
            return 0
        last = self.placements[-1]
        return last.start + last.length + cat.TRIM_MM

    def room_for(self, needed: int) -> bool:
        extra = cat.KERF_MM if self.placements else 0
        return self.used + extra + needed <= self.length

    def place(self, piece: Piece) -> None:
        start = self.used + cat.KERF_MM + cat.TRIM_MM if self.placements else cat.TRIM_MM
        self.placements.append(Placement(piece.name, start, piece.length, piece.depth))

    def as_dict(self) -> dict:
        return {
            "width": self.width,
            "length": self.length,
            "used": self.used,
            "offcut": self.length - self.used,
            "pieces": [p.__dict__ for p in self.placements],
        }


@dataclass
class NestResult:
    blanks: list[Blank]
    waste_permille: int  # share of bought timber that is not in a finished piece

    def as_dict(self) -> dict:
        return {
            "blanks": [b.as_dict() for b in self.blanks],
            "waste_permille": self.waste_permille,
        }


def width_class(depth: int) -> int:
    for w in cat.BLANK_WIDTHS:
        if depth <= w:
            return w
    raise ValueError(f"no blank is {depth} mm wide")


def nest(cut: list[Piece]) -> NestResult:
    """Deterministic: ties are broken by piece name so JS and Python agree exactly."""
    needed = {p.name: p.length + 2 * cat.TRIM_MM for p in cut}
    order = sorted(cut, key=lambda p: (-width_class(p.depth), -needed[p.name], p.name))
    longest = cat.BLANK_LENGTHS[-1]
    blanks: list[Blank] = []
    for piece in order:
        w = width_class(piece.depth)
        target = next((b for b in blanks if b.width == w and b.room_for(needed[piece.name])), None)
        if target is None:
            target = Blank(w, longest)
            blanks.append(target)
        target.place(piece)
    for b in blanks:  # buy the shortest blank that still fits
        b.length = min(length for length in cat.BLANK_LENGTHS if length >= b.used)
    piece_area = sum(p.length * p.depth for p in cut)
    blank_area = sum(b.length * b.width for b in blanks)
    waste = 1000 - (piece_area * 1000) // blank_area if blank_area else 0
    return NestResult(blanks, waste)
