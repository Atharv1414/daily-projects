"""FastAPI dependencies: database session, clock, settings and the current user."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from ..config import Settings
from ..errors import Forbidden, NotAuthenticated, PreconditionRequired
from ..models import User
from ..security import decode_access_token

_bearer = HTTPBearer(auto_error=False)


def get_session(request: Request) -> Iterator[Session]:
    """One session per request, committed on success and rolled back on any error."""
    session = request.app.state.session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_now(request: Request) -> datetime:
    return request.app.state.clock.now()


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
    now: datetime = Depends(get_now),
) -> User:
    if credentials is None:
        raise NotAuthenticated("missing bearer token")
    user = session.get(User, decode_access_token(credentials.credentials, settings, now))
    if user is None or not user.is_active:
        raise NotAuthenticated("account not found or disabled")
    return user


def staff_user(user: User = Depends(current_user)) -> User:
    if not user.is_staff:
        raise Forbidden("this endpoint is for service-desk staff")
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise Forbidden("this endpoint is for administrators")
    return user


def if_match_version(if_match: str | None = Header(default=None)) -> int:
    """Parse ``If-Match: "7"`` (or ``W/"7"``) into a version number; the header is mandatory."""
    if not if_match:
        raise PreconditionRequired('send If-Match with the ticket\'s ETag, for example If-Match: "3"')
    value = if_match.strip().removeprefix("W/").strip('"')
    if not value.isdigit():
        raise PreconditionRequired("If-Match must be the ticket's ETag")
    return int(value)
