"""Sample sizes from the Regulator of Social Housing's tenant survey requirements, Table 5."""

from __future__ import annotations

import math

Z95 = 1.959963984540054


def required_margin(homes: int) -> float:
    """How exact the headline figure must be for a landlord of this size."""
    if homes < 2_500:
        return 0.05
    if homes < 10_000:
        return 0.04
    if homes < 25_000:
        return 0.03
    return 0.02


def required_responses(homes: int, share: float = 0.5, design_effect: float = 1.0) -> int:
    """Responses needed. The regulator's formula assumes no weights; `design_effect` adds them."""
    top = 1.96**2 * share * (1 - share) / required_margin(homes) ** 2
    return min(homes, math.ceil(design_effect * top / (1 + design_effect * top / homes)))


def margin(responses: float, homes: int, share: float) -> float:
    """The 95% margin of error, allowing for having asked a good part of everyone there is."""
    correction = max(0.0, (homes - responses) / (homes - 1))
    return Z95 * math.sqrt(share * (1 - share) / responses * correction)
