import json
from pathlib import Path

import pytest

from freight_invoice_audit.config import Settings
from freight_invoice_audit.datagen import generate
from freight_invoice_audit.repository import Repository


@pytest.fixture(scope="session")
def data_dir(tmp_path_factory) -> Path:
    """A fresh copy of the seeded data, independent of the committed files."""
    path = tmp_path_factory.mktemp("data")
    generate(path, seed=42)
    return path


@pytest.fixture(scope="session")
def labels(data_dir) -> list[dict]:
    return json.loads((data_dir / "labels.json").read_text())


@pytest.fixture
def repo(data_dir) -> Repository:
    return Repository.load(data_dir)


@pytest.fixture
def settings(data_dir) -> Settings:
    return Settings(data_dir=data_dir, max_steps=12)


@pytest.fixture
def invoice_of(data_dir, labels):
    def _get(kind: str) -> tuple[str, dict]:
        label = next(lb for lb in labels if lb["kind"] == kind)
        return (data_dir / "invoices" / label["file"]).read_text(encoding="utf-8"), label

    return _get
