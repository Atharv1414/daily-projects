"""Payment gateway interface and a deterministic fake for development, tests and the demo."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ChargeResult:
    """Outcome of one charge attempt."""

    succeeded: bool
    decline_code: str | None = None


class PaymentGateway(Protocol):
    """Anything that can charge a stored payment method."""

    def charge(self, payment_method: str, amount_pence: int, reference: str, attempt: int) -> ChargeResult:
        """Charge ``amount_pence``; ``attempt`` is 1 for the first try at this invoice."""
        ...


class FakeGateway:
    """Test-card behaviour keyed by the payment-method token.

    * ``pm_card_ok`` always succeeds.
    * ``pm_card_declined`` always fails (``card_declined``).
    * ``pm_card_insufficient_funds`` fails twice, then succeeds: payday arrives during dunning.
    * Anything else fails with ``invalid_payment_method``.
    """

    def __init__(self) -> None:
        self.charges: list[tuple[str, int, str, int, bool]] = []

    def charge(self, payment_method: str, amount_pence: int, reference: str, attempt: int) -> ChargeResult:
        if payment_method == "pm_card_ok":
            result = ChargeResult(True)
        elif payment_method == "pm_card_declined":
            result = ChargeResult(False, "card_declined")
        elif payment_method == "pm_card_insufficient_funds":
            result = ChargeResult(attempt > 2, None if attempt > 2 else "insufficient_funds")
        else:
            result = ChargeResult(False, "invalid_payment_method")
        self.charges.append((payment_method, amount_pence, reference, attempt, result.succeeded))
        return result
