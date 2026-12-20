"""A signed statement of what was erased, for the request file and for an auditor."""

from __future__ import annotations

import json
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .config import POLICIES
from .crypto import MasterKey
from .ledger import Request


def _canonical(statement: dict) -> bytes:
    return json.dumps(statement, sort_keys=True, separators=(",", ":")).encode()


def issue(request: Request, steps: dict[str, dict], master: MasterKey) -> dict:
    """Counts and dates only. Nothing in it says who the person was."""
    statement = {
        "request": request.id,
        "received_on": request.received_on.isoformat(),
        "due_on": request.due_on.isoformat(),
        "unreadable_since": request.erased_at.isoformat() if request.erased_at else None,
        "steps": steps,
        "policy": {d: {"action": p.action, "reason": p.reason} for d, p in POLICIES.items()},
    }
    return {
        "statement": statement,
        "signature": master.sign(_canonical(statement)).hex(),
        "public_key": master.public_key.hex(),
    }


def is_genuine(certificate: dict, public_key: bytes) -> bool:
    """Checked against a key the auditor already has, not the one printed on the certificate."""
    try:
        Ed25519PublicKey.from_public_bytes(public_key).verify(
            bytes.fromhex(certificate["signature"]), _canonical(certificate["statement"])
        )
    except InvalidSignature:
        return False
    return True


def save(folder: Path, certificate: dict) -> Path:
    path = folder / f"request-{certificate['statement']['request']:06d}.json"
    path.write_text(json.dumps(certificate, indent=2) + "\n")
    return path
