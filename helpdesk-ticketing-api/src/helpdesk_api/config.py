"""Settings, read from environment variables with safe local defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass

#: Shortest JWT signing secret accepted from the environment (32 bytes, the HS256 key size).
MIN_SECRET_LENGTH = 32


@dataclass(frozen=True)
class Settings:
    database_url: str = "sqlite:///helpdesk.db"
    jwt_secret: str = "change-me-in-production-use-a-32-byte-secret"
    jwt_algorithm: str = "HS256"
    token_ttl_minutes: int = 60
    password_iterations: int = 210_000

    @classmethod
    def from_env(cls) -> Settings:
        """Build settings from ``HELPDESK_*`` environment variables.

        ``HELPDESK_JWT_SECRET`` is required: falling back to the placeholder in this file would let
        anyone who has read the source sign their own admin tokens.
        """
        secret = os.environ.get("HELPDESK_JWT_SECRET", "")
        if len(secret) < MIN_SECRET_LENGTH:
            raise RuntimeError(
                f"set HELPDESK_JWT_SECRET to a random secret of at least {MIN_SECRET_LENGTH} characters, "
                'for example: export HELPDESK_JWT_SECRET="$(python -c "import secrets; '
                'print(secrets.token_urlsafe(32))")"'
            )
        return cls(
            database_url=os.environ.get("HELPDESK_DATABASE_URL", cls.database_url),
            jwt_secret=secret,
            token_ttl_minutes=int(os.environ.get("HELPDESK_TOKEN_TTL_MINUTES", cls.token_ttl_minutes)),
        )
