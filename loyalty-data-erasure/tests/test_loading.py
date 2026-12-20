import json

import pytest

from loyalty_data_erasure import bronze
from loyalty_data_erasure.identifiers import Kind
from loyalty_data_erasure.lock import LakeBusy, exclusive

from .conftest import CARDS, land, signup


def rows(service, dataset):
    return [r for p in service.lake.files(dataset) for r in bronze.read(p).to_pylist()]


def test_nothing_personal_is_written_in_clear(service):
    everything = b"".join(p.read_bytes() for p in service.lake.root.rglob("*") if p.is_file())
    for secret in (b"Archer", b"ann@", b"Ann@", b"9826000000000001", b"7700900001"):
        assert secret not in everything
    for dataset in ("profiles", "tickets"):
        for row in rows(service, dataset):
            clear = json.dumps(
                {k: v for k, v in row.items() if not isinstance(v, bytes)}, default=str
            )
            assert "Archer" not in clear and "@" not in clear


def test_landing_files_are_removed(service):
    assert not any(service.lake.landing.iterdir())


def test_a_sign_up_without_identifiers_is_counted_not_kept(service):
    assert {r["record_id"] for r in rows(service, "profiles")} == {"P1", "P2", "P3"}


def test_access_gives_everything_back_in_clear(service):
    found = service.access(Kind.EMAIL, "ann@mail.example")
    assert {k: len(v) for k, v in found.items()} == {
        "profiles": 1,
        "marketing": 1,
        "tickets": 1,
        "receipts": 2,
    }
    assert found["profiles"][0]["name"] == "Ann Archer"
    assert found["tickets"][0]["body"].startswith("Hello, Ann Archer")


def test_loading_a_batch_again_changes_nothing(service):
    before = rows(service, "profiles")
    land(service.lake, "2025-03", profiles=[signup("P1", "Ann Archer", "ann@mail.example")])
    report = service.load()
    assert "profiles/2025-03" in report.skipped
    assert rows(service, "profiles") == before


def test_a_load_that_dies_can_be_repeated(service, monkeypatch):
    land(
        service.lake,
        "2025-04",
        profiles=[signup("P9", "Dee Dunn", "dee@mail.example", CARDS["dee"])],
        receipts=[("R9", "2025-04-02 10:00:00", CARDS["dee"], 500)],
    )
    real = bronze.write

    def fails_on_receipts(path, table):
        if "receipts" in path.parts:
            path.with_suffix(".tmp").write_bytes(b"half")
            raise OSError("disk full")
        real(path, table)

    monkeypatch.setattr(bronze, "write", fails_on_receipts)
    with pytest.raises(OSError, match="disk full"):
        service.load()
    monkeypatch.setattr(bronze, "write", real)
    service.load()
    assert len(service.access(Kind.CARD, CARDS["dee"])["receipts"]) == 1
    assert not list(service.lake.bronze.rglob("*.tmp"))


def test_only_one_writer_at_a_time(service):
    with exclusive(service.lake.lock), pytest.raises(LakeBusy):
        service.load()
