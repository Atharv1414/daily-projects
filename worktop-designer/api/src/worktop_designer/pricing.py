"""Turn a validated design into a priced, itemised quote. Integer pence throughout."""

from __future__ import annotations

from dataclasses import dataclass

from . import catalogue as cat
from .design import JOINTS_FOR_SHAPE, Design, delivery_zone, pieces, validate
from .errors import DesignInvalid
from .nesting import nest


def round_div(numerator: int, denominator: int) -> int:
    """Round half up for non-negative integers (identical in JavaScript)."""
    return (2 * numerator + denominator) // (2 * denominator)


@dataclass(frozen=True)
class Line:
    code: str
    label: str
    quantity: int
    pence: int

    def as_dict(self) -> dict:
        return {
            "code": self.code,
            "label": self.label,
            "quantity": self.quantity,
            "pence": self.pence,
        }


def price(design: Design) -> dict:
    problems = validate(design)
    if problems:
        raise DesignInvalid(problems)
    cut = pieces(design)
    nested = nest(cut)
    timber_pct = cat.TIMBERS[design.timber]["percent"]
    thick_pct = cat.THICKNESS_PERCENT[str(design.thickness)]

    lines: list[Line] = []
    for b in nested.blanks:
        base = cat.BLANKS[str(b.width)][str(b.length)]
        lines.append(
            Line(
                "blank",
                f"{cat.TIMBERS[design.timber]['name']} blank {b.length} x {b.width} x "
                f"{design.thickness} mm",
                1,
                round_div(base * timber_pct * thick_pct, 10_000),
            )
        )
    joints = JOINTS_FOR_SHAPE[design.shape]
    if joints:
        lines.append(
            Line("joint", "Corner joint, bolted and aligned", joints, joints * cat.JOINT_PENCE)
        )
    for kind in sorted({c.kind for c in design.cutouts}):
        n = sum(1 for c in design.cutouts if c.kind == kind)
        lines.append(
            Line(f"cutout:{kind}", cat.CUTOUTS[kind]["name"], n, n * cat.CUTOUTS[kind]["pence"])
        )
    front_mm = sum(p.length for p in cut)
    edge_rate = cat.EDGES[design.edge]["pence_per_m"]
    if edge_rate:
        lines.append(
            Line(
                "edge",
                f"{cat.EDGES[design.edge]['name']} edge, {front_mm} mm",
                front_mm,
                round_div(front_mm * edge_rate, 1000),
            )
        )
    area_mm2 = sum(p.length * p.depth for p in cut)
    finish_rate = cat.FINISHES[design.finish]["pence_per_m2"]
    if finish_rate:
        lines.append(
            Line(
                "finish",
                cat.FINISHES[design.finish]["name"],
                area_mm2,
                round_div(area_mm2 * finish_rate, 1_000_000),
            )
        )
    zone = delivery_zone(design.postcode)
    assert zone is not None  # validated above
    lines.append(Line("delivery", cat.DELIVERY[zone]["name"], 1, cat.DELIVERY[zone]["pence"]))
    if design.fitting:
        lines.append(
            Line(
                "fitting",
                "Templating visit and fitting",
                len(cut),
                cat.FITTING_BASE_PENCE + cat.FITTING_PER_PIECE_PENCE * len(cut),
            )
        )

    subtotal = sum(line.pence for line in lines)
    vat = round_div(subtotal * cat.VAT_PERCENT, 100)
    total = subtotal + vat
    hours = (
        len(nested.blanks) * cat.BLANK_HOURS_TENTHS
        + joints * cat.JOINT_HOURS_TENTHS
        + sum(cat.CUTOUTS[c.kind]["hours_tenths"] for c in design.cutouts)
        + len(cut)
        * (cat.PIECE_HOURS_TENTHS + cat.FINISHES[design.finish]["hours_per_piece_tenths"])
    )
    return {
        "pieces": [p.__dict__ for p in cut],
        "nesting": nested.as_dict(),
        "lines": [line.as_dict() for line in lines],
        "subtotal_pence": subtotal,
        "vat_pence": vat,
        "total_pence": total,
        "deposit_pence": round_div(total * cat.DEPOSIT_PERCENT, 100),
        "area_mm2": area_mm2,
        "workshop_hours_tenths": hours,
        "delivery_zone": zone,
    }
