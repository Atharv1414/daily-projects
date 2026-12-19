"""Runtime settings, read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

DEV_API_KEY = "dev-api-key"
DEV_WEBHOOK_SECRET = "whsec_dev"


@dataclass(frozen=True)
class Settings:
    """Configuration for one app instance."""

    database_url: str = "sqlite:///billing.db"
    api_key: str = DEV_API_KEY
    webhook_secret: str = DEV_WEBHOOK_SECRET
    #: Days to wait after each failed payment before retrying. After the last retry fails the
    #: invoice is marked uncollectible and the subscription is cancelled.
    retry_days: tuple[int, ...] = field(default=(3, 5, 7))

    @classmethod
    def from_env(cls) -> Settings:
        """Build settings from ``BILLING_*`` environment variables."""
        return cls(
            database_url=os.getenv("BILLING_DATABASE_URL", "sqlite:///billing.db"),
            api_key=os.getenv("BILLING_API_KEY", DEV_API_KEY),
            webhook_secret=os.getenv("BILLING_WEBHOOK_SECRET", DEV_WEBHOOK_SECRET),
        )
