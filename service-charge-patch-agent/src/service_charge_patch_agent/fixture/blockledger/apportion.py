"""Splitting a cost between flats by their lease share."""

from decimal import Decimal


def apportion(total_pence: int, shares: dict[str, object]) -> dict[str, int]:
    """Split a cost in pence by each flat's share, so the parts add up to the total exactly.

    Shares may be lease percentages or floor areas: they are normalised by their sum. Pennies left
    over after rounding down go to the flats with the largest remainders (ties by flat name).
    """
    if total_pence < 0:
        raise ValueError("cost cannot be negative")
    if not shares:
        raise ValueError("no flats to apportion between")
    weights = {flat: Decimal(str(share)) for flat, share in shares.items()}
    if any(w < 0 for w in weights.values()):
        raise ValueError("shares cannot be negative")
    weight_sum = sum(weights.values())
    if weight_sum <= 0:
        raise ValueError("shares must add up to more than zero")
    exact = {flat: Decimal(total_pence) * w / weight_sum for flat, w in weights.items()}
    parts = {flat: int(value) for flat, value in exact.items()}
    left_over = total_pence - sum(parts.values())
    order = sorted(exact, key=lambda flat: (-(exact[flat] - parts[flat]), flat))
    for flat in order[:left_over]:
        parts[flat] += 1
    return parts
