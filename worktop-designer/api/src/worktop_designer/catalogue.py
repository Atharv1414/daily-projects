"""Price list and workshop rules. All money is integer pence; all lengths are millimetres.

The web app keeps a JavaScript copy of this catalogue (web/src/lib/catalogue.js). Both test
suites compare their copy with contract/contract.json, so the two can never drift apart.
"""

from __future__ import annotations

from typing import Any

# Glued-stave worktop blanks we buy in, priced for 40 mm European oak.
BLANKS: dict[str, dict[str, int]] = {
    "620": {"3000": 31500, "4000": 42000},
    "900": {"3000": 45500, "4000": 61000},
}
BLANK_WIDTHS = (620, 900)
BLANK_LENGTHS = (3000, 4000)

TIMBERS: dict[str, dict[str, Any]] = {
    "oak": {"name": "European oak", "percent": 100, "janka": 1360, "origin": "France, FSC"},
    "walnut": {
        "name": "American black walnut",
        "percent": 185,
        "janka": 1010,
        "origin": "USA, FSC",
    },
    "iroko": {"name": "Iroko", "percent": 115, "janka": 1260, "origin": "West Africa, FSC"},
    "beech": {"name": "Steamed beech", "percent": 80, "janka": 1300, "origin": "Germany, PEFC"},
}
THICKNESS_PERCENT = {"30": 82, "40": 100}

EDGES = {
    "square": {"name": "Square, lightly eased", "pence_per_m": 0},
    "pencil": {"name": "Pencil round", "pence_per_m": 600},
    "bullnose": {"name": "Full bullnose", "pence_per_m": 1200},
}
FINISHES = {
    "oil": {"name": "Danish oil, three coats", "pence_per_m2": 0, "hours_per_piece_tenths": 0},
    "hardwax": {"name": "Hardwax oil, satin", "pence_per_m2": 1800, "hours_per_piece_tenths": 10},
}
CUTOUTS = {
    "sink-undermount": {
        "name": "Undermount sink + drainer grooves",
        "width": 760,
        "pence": 14500,
        "hours_tenths": 25,
    },
    "sink-inset": {"name": "Inset sink", "width": 860, "pence": 8500, "hours_tenths": 15},
    "hob": {"name": "Hob", "width": 560, "pence": 6500, "hours_tenths": 10},
    "tap": {"name": "Tap hole", "width": 40, "pence": 1500, "hours_tenths": 2},
}

JOINT_PENCE = 9500  # bolted, biscuit-aligned butt joint at each corner
JOINT_HOURS_TENTHS = 20
BLANK_HOURS_TENTHS = 25
PIECE_HOURS_TENTHS = 5

TRIM_MM = 10  # squared off each end of every piece
KERF_MM = 4  # saw blade between two pieces cut from one blank
END_MARGIN_MM = 150  # no cut-out closer than this to an end or a joint
CUTOUT_GAP_MM = 100
CUTOUT_MIN_DEPTH_MM = 560  # sinks and hobs need a deep enough worktop
MIN_PIECE_MM = 300
MIN_DEPTH_MM = 400
MAX_DEPTH_MM = 900
MAX_PIECE_MM = BLANK_LENGTHS[-1] - 2 * TRIM_MM

VAT_PERCENT = 20
DEPOSIT_PERCENT = 30

DELIVERY = {
    "A": {"name": "Our van (South Yorkshire, Derbyshire and around)", "pence": 0},
    "B": {"name": "Pallet courier, mainland England and Wales", "pence": 9500},
    "C": {"name": "Pallet courier, mainland Scotland", "pence": 18500},
}
ZONE_A = {"S", "DN", "DE", "SK", "HD", "WF", "LS", "NG", "BD", "HX", "OL", "M", "CW", "ST"}
ZONE_C = {"AB", "DD", "DG", "EH", "FK", "G", "IV", "KA", "KY", "ML", "PA", "PH", "TD"}
NOT_SERVED = {"BT", "GY", "JE", "IM", "HS", "ZE", "KW"}
FITTING_BASE_PENCE = 18000
FITTING_PER_PIECE_PENCE = 6000


def as_dict() -> dict[str, Any]:
    """The catalogue as plain JSON, for the API and the shared contract."""
    return {
        "blanks": BLANKS,
        "timbers": TIMBERS,
        "thickness_percent": THICKNESS_PERCENT,
        "edges": EDGES,
        "finishes": FINISHES,
        "cutouts": CUTOUTS,
        "joint_pence": JOINT_PENCE,
        "joint_hours_tenths": JOINT_HOURS_TENTHS,
        "blank_hours_tenths": BLANK_HOURS_TENTHS,
        "piece_hours_tenths": PIECE_HOURS_TENTHS,
        "trim_mm": TRIM_MM,
        "kerf_mm": KERF_MM,
        "end_margin_mm": END_MARGIN_MM,
        "cutout_gap_mm": CUTOUT_GAP_MM,
        "cutout_min_depth_mm": CUTOUT_MIN_DEPTH_MM,
        "min_piece_mm": MIN_PIECE_MM,
        "min_depth_mm": MIN_DEPTH_MM,
        "max_depth_mm": MAX_DEPTH_MM,
        "max_piece_mm": MAX_PIECE_MM,
        "vat_percent": VAT_PERCENT,
        "deposit_percent": DEPOSIT_PERCENT,
        "delivery": DELIVERY,
        "zone_a": sorted(ZONE_A),
        "zone_c": sorted(ZONE_C),
        "not_served": sorted(NOT_SERVED),
        "fitting_base_pence": FITTING_BASE_PENCE,
        "fitting_per_piece_pence": FITTING_PER_PIECE_PENCE,
    }
