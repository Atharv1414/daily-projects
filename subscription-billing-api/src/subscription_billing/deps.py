"""FastAPI dependencies: API-key auth, the database session, the clock and the billing service."""

from __future__ import annotations

import hashlib
import hmac
import json
from collections.abc import Callable, Iterator
from datetime import date

from fastapi import Depends, Header, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from .errors import DomainError
from .models import IdempotencyRecord
from .services import Billing


def require_api_key(request: Request, x_api_key: str | None = Header(default=None)) -> None:
    """Reject requests without the merchant's secret API key."""
    expected = request.app.state.settings.api_key
    # Compare bytes: compare_digest raises TypeError on non-ASCII str, which would be a 500.
    if x_api_key is None or not hmac.compare_digest(x_api_key.encode(), expected.encode()):
        raise DomainError("unauthorized", "missing or invalid X-API-Key header", 401)


def get_session(request: Request) -> Iterator[Session]:
    """One session per request. Routers commit; anything uncommitted is rolled back on close."""
    session = request.app.state.session_factory()
    try:
        yield session
    finally:
        session.close()


def get_today(request: Request) -> date:
    """Today's date from the app's injectable clock."""
    return request.app.state.clock()


def get_billing(request: Request, session: Session = Depends(get_session)) -> Billing:
    """The billing service bound to this request's session."""
    return Billing(session, request.app.state.gateway, request.app.state.settings)


def idempotent(
    session: Session, scope: str, key: str | None, body: dict, handler: Callable[[], tuple[int, object]]
) -> JSONResponse:
    """Run ``handler`` once per ``Idempotency-Key``; replay the stored response on a retry.

    Reusing a key with a different request body is a client bug and is rejected.
    """
    if key is None:
        status, payload = handler()
        session.commit()
        return JSONResponse(jsonable_encoder(payload), status_code=status)

    request_hash = hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()
    stored = session.get(IdempotencyRecord, f"{scope}:{key}")
    if stored is not None:
        if stored.request_hash != request_hash:
            raise DomainError(
                "idempotency_conflict", "Idempotency-Key was already used with a different body", 422
            )
        return JSONResponse(
            json.loads(stored.response_body),
            status_code=stored.status_code,
            headers={"Idempotent-Replayed": "true"},
        )
    status, payload = handler()
    encoded = jsonable_encoder(payload)
    session.add(
        IdempotencyRecord(
            key=f"{scope}:{key}",
            request_hash=request_hash,
            status_code=status,
            response_body=json.dumps(encoded),
        )
    )
    session.commit()
    return JSONResponse(encoded, status_code=status)
