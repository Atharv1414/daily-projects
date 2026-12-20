"""Where things live, and the rules that say what happens to each dataset on erasure."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path


class Action(StrEnum):
    DELETE = "delete"
    """The rows go."""
    UNLINK = "unlink"
    """The rows stay for a legal reason, without anything that leads back to the person."""


@dataclass(frozen=True)
class Policy:
    action: Action
    reason: str


POLICIES: dict[str, Policy] = {
    "profiles": Policy(Action.DELETE, "Consent withdrawn, no other basis for keeping it"),
    "marketing": Policy(Action.DELETE, "Consent withdrawn, no other basis for keeping it"),
    "tickets": Policy(Action.DELETE, "Support history is no longer needed"),
    "receipts": Policy(Action.UNLINK, "Sales records are kept for six years for tax"),
}

ENCRYPTED_COLUMNS: dict[str, tuple[str, ...]] = {
    "profiles": ("name", "email", "phone", "card"),
    "tickets": ("body",),
    "marketing": (),
    "receipts": (),
}


@dataclass(frozen=True)
class Lake:
    """The folders and files of one lake."""

    root: Path

    @property
    def landing(self) -> Path:
        return self.root / "landing"

    @property
    def bronze(self) -> Path:
        return self.root / "bronze"

    @property
    def warehouse(self) -> Path:
        return self.root / "warehouse.duckdb"

    @property
    def keystore(self) -> Path:
        return self.root / "secrets" / "keystore.db"

    @property
    def ledger(self) -> Path:
        return self.root / "secrets" / "ledger.db"

    @property
    def master_key(self) -> Path:
        return self.root / "secrets" / "master.key"

    @property
    def certificates(self) -> Path:
        return self.root / "certificates"

    @property
    def lock(self) -> Path:
        return self.root / "lake.lock"

    def create(self) -> Lake:
        for folder in (self.landing, self.bronze, self.keystore.parent, self.certificates):
            folder.mkdir(parents=True, exist_ok=True)
        for dataset in POLICIES:
            (self.bronze / dataset).mkdir(exist_ok=True)
        self.keystore.parent.chmod(0o700)
        return self

    def files(self, dataset: str) -> list[Path]:
        return sorted((self.bronze / dataset).glob("*.parquet"))
