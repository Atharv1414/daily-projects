"""Account routes: register, log in, who am I."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from .. import services
from ..config import Settings
from ..models import User
from ..schemas import LoginIn, RegisterIn, TokenOut, UserOut
from ..security import create_access_token
from .deps import current_user, get_now, get_session, get_settings

router = APIRouter(tags=["auth"])


@router.post("/auth/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(
    body: RegisterIn,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
    now: datetime = Depends(get_now),
) -> User:
    """Self-service sign-up. Always creates a requester; agents are created by an administrator."""
    return services.register_user(
        session,
        email=body.email,
        name=body.name,
        password=body.password,
        now=now,
        iterations=settings.password_iterations,
    )


@router.post("/auth/token", response_model=TokenOut)
def login(
    body: LoginIn,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
    now: datetime = Depends(get_now),
) -> TokenOut:
    user = services.authenticate(session, body.email, body.password)
    token = create_access_token(user.id, user.role, settings, now)
    return TokenOut(access_token=token, expires_in=settings.token_ttl_minutes * 60)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)) -> User:
    return user
