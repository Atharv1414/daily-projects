"""HMAC-SHA256 signing for webhook events, in the ``t=<id>,v1=<hex>`` style payment providers use."""

from __future__ import annotations

import hashlib
import hmac


def sign(secret: str, event_id: int, payload: str) -> str:
    """Signature header value for an event."""
    digest = hmac.new(secret.encode(), f"{event_id}.{payload}".encode(), hashlib.sha256).hexdigest()
    return f"t={event_id},v1={digest}"


def verify(secret: str, payload: str, header: str) -> bool:
    """Check a signature header in constant time. Receivers call this before trusting an event."""
    try:
        parts = dict(item.split("=", 1) for item in header.split(","))
        event_id = int(parts["t"])
    except (KeyError, ValueError):
        return False
    return hmac.compare_digest(sign(secret, event_id, payload), header)
