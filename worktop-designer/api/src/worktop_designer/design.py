"""Worktop designs: the request model, validation, and the pieces a design is cut into."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from . import catalogue as cat

Shape = Literal["straight", "l", "u"]
RUNS_FOR_SHAPE = {"straight": 1, "l": 2, "u": 3}
JOINTS_FOR_SHAPE = {"straight": 0, "l": 1, "u": 2}
POSTCODE = re.compile(r"^([A-Z]{1,2})[0-9][0-9A-Z]?\s*[0-9][A-Z]{2}$")


class Run(BaseModel):
    model_config = ConfigDict(extra="forbid")
    length: int = Field(ge=1, le=10_000, description="Wall length in mm")
    depth: int = Field(ge=1, le=2_000, description="Front-to-back depth in mm")


class Cutout(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["sink-undermount", "sink-inset", "hob", "tap"]
    piece: int = Field(ge=0, le=2, description="Index of the piece the cut-out is in")
    offset: int = Field(ge=0, le=10_000, description="Centre, mm from the piece's left end")


class Design(BaseModel):
    model_config = ConfigDict(extra="forbid")
    shape: Shape
    runs: list[Run] = Field(min_length=1, max_length=3)
    timber: Literal["oak", "walnut", "iroko", "beech"] = "oak"
    thickness: Literal[30, 40] = 40
    edge: Literal["square", "pencil", "bullnose"] = "square"
    finish: Literal["oil", "hardwax"] = "oil"
    cutouts: list[Cutout] = Field(default_factory=list, max_length=8)
    postcode: str = Field(min_length=5, max_length=9)
    fitting: bool = False


@dataclass(frozen=True)
class Piece:
    name: str
    length: int
    depth: int


@dataclass(frozen=True)
class Problem:
    code: str
    field: str
    message: str

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "field": self.field, "message": self.message}


def postcode_area(postcode: str) -> str | None:
    match = POSTCODE.match(postcode.strip().upper())
    return match.group(1) if match else None


def delivery_zone(postcode: str) -> str | None:
    """'A', 'B' or 'C', or None when we cannot deliver there."""
    area = postcode_area(postcode)
    if area is None or area in cat.NOT_SERVED:
        return None
    if area in cat.ZONE_A:
        return "A"
    if area in cat.ZONE_C:
        return "C"
    return "B"


def pieces(design: Design) -> list[Piece]:
    """Cut list. Returns run lengths that butt into the back run (A) shortened by its depth."""
    a = design.runs[0]
    out = [Piece("A", a.length, a.depth)]
    for name, run in zip(("B", "C"), design.runs[1:], strict=False):
        out.append(Piece(name, run.length - a.depth, run.depth))
    return out


def validate(design: Design) -> list[Problem]:
    """Every reason the workshop could not make this design, in a stable order."""
    problems: list[Problem] = []
    expected = RUNS_FOR_SHAPE[design.shape]
    if len(design.runs) != expected:
        problems.append(
            Problem("wrong_run_count", "runs", f"A {design.shape} worktop has {expected} run(s)")
        )
        return problems

    cut = pieces(design)
    for i, (run, piece) in enumerate(zip(design.runs, cut, strict=True)):
        if not cat.MIN_DEPTH_MM <= run.depth <= cat.MAX_DEPTH_MM:
            problems.append(
                Problem(
                    "depth_out_of_range",
                    f"runs.{i}.depth",
                    f"Depth must be {cat.MIN_DEPTH_MM} to {cat.MAX_DEPTH_MM} mm",
                )
            )
        if piece.length < cat.MIN_PIECE_MM:
            problems.append(
                Problem(
                    "piece_too_short",
                    f"runs.{i}.length",
                    f"Piece {piece.name} would be {piece.length} mm; the minimum is "
                    f"{cat.MIN_PIECE_MM} mm",
                )
            )
        elif piece.length > cat.MAX_PIECE_MM:
            problems.append(
                Problem(
                    "piece_too_long",
                    f"runs.{i}.length",
                    f"Piece {piece.name} is {piece.length} mm; the longest we can make in one "
                    f"piece is {cat.MAX_PIECE_MM} mm",
                )
            )

    placed: dict[int, list[tuple[int, int]]] = {}
    for i, c in enumerate(design.cutouts):
        field = f"cutouts.{i}"
        if c.piece >= len(cut):
            problems.append(Problem("cutout_piece_missing", field, "No such piece"))
            continue
        piece = cut[c.piece]
        width = cat.CUTOUTS[c.kind]["width"]
        left = c.offset - width // 2
        right = left + width
        if left < cat.END_MARGIN_MM or right > piece.length - cat.END_MARGIN_MM:
            problems.append(
                Problem(
                    "cutout_too_close_to_end",
                    field,
                    f"Keep cut-outs {cat.END_MARGIN_MM} mm from the ends of piece {piece.name}",
                )
            )
        if c.kind != "tap" and piece.depth < cat.CUTOUT_MIN_DEPTH_MM:
            problems.append(
                Problem(
                    "cutout_needs_depth",
                    field,
                    f"A {c.kind} needs a worktop at least {cat.CUTOUT_MIN_DEPTH_MM} mm deep",
                )
            )
        for other_left, other_right in placed.get(c.piece, []):
            if left < other_right + cat.CUTOUT_GAP_MM and other_left < right + cat.CUTOUT_GAP_MM:
                problems.append(
                    Problem(
                        "cutouts_overlap",
                        field,
                        f"Leave {cat.CUTOUT_GAP_MM} mm between cut-outs",
                    )
                )
                break
        placed.setdefault(c.piece, []).append((left, right))

    zone = delivery_zone(design.postcode)
    if postcode_area(design.postcode) is None:
        problems.append(Problem("postcode_invalid", "postcode", "That is not a UK postcode"))
    elif zone is None:
        problems.append(
            Problem("postcode_not_served", "postcode", "We cannot deliver to that postcode")
        )
    elif design.fitting and zone != "A":
        problems.append(
            Problem(
                "fitting_not_available",
                "fitting",
                "Our fitters only cover delivery zone A; choose delivery only",
            )
        )
    return problems
