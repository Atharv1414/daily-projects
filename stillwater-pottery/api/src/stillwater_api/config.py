"""Configuration, all from the environment, with safe defaults for a laptop."""

from __future__ import annotations

import hashlib
import hmac
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    mongo_url: str | None
    database: str
    staff_key_sha256: str | None
    page_size: int
    max_page_size: int

    @property
    def has_real_mongo(self) -> bool:
        return bool(self.mongo_url)

    def staff_key_matches(self, presented: str | None) -> bool:
        """Constant-time comparison of a hashed key. No key configured means the
        staff endpoints are closed, not open."""
        if not self.staff_key_sha256 or not presented:
            return False
        digest = hashlib.sha256(presented.encode("utf-8")).hexdigest()
        return hmac.compare_digest(digest, self.staff_key_sha256)


def load_settings() -> Settings:
    return Settings(
        mongo_url=os.environ.get("MONGO_URL") or None,
        database=os.environ.get("STILLWATER_DB", "stillwater"),
        staff_key_sha256=os.environ.get("STILLWATER_STAFF_KEY_SHA256") or None,
        page_size=int(os.environ.get("STILLWATER_PAGE_SIZE", "20")),
        max_page_size=int(os.environ.get("STILLWATER_MAX_PAGE_SIZE", "100")),
    )
