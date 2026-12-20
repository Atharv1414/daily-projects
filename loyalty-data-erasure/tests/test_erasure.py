import json
import shutil
from datetime import date, datetime

import duckdb
import pytest

from loyalty_data_erasure import bronze, warehouse
from loyalty_data_erasure.certificate import is_genuine
from loyalty_data_erasure.crypto import MasterKey
from loyalty_data_erasure.errors import NotAllowed, SubjectNotFound, VerificationFailed
from loyalty_data_erasure.identifiers import Kind
from loyalty_data_erasure.ledger import Status
from loyalty_data_erasure.service import ErasureService

from .conftest import CARDS, NOW, land, signup

ANN = (Kind.EMAIL, "ann@mail.example")
BEN = (Kind.EMAIL, "ben@mail.example")
CAT = (Kind.EMAIL, "cat@mail.example")
DAY = date(2026, 1, 19)


def erase(service, who=ANN):
    request = service.receive(*who, DAY)
    service.shred(request.id)
    service.sweep()
    return service.ledger.get(request.id)


def rows(service, dataset):
    return {
        r["record_id"]: r for p in service.lake.files(dataset) for r in bronze.read(p).to_pylist()
    }


def test_shredding_alone_already_makes_the_data_unreadable(service):
    request = service.receive(*ANN, DAY)
    assert service.shred(request.id).status is Status.SHREDDED
    with pytest.raises(SubjectNotFound):
        service.access(*ANN)
    assert "P1" in rows(service, "profiles")  # the row waits for the sweep, as noise


def test_a_sweep_deletes_unlinks_and_leaves_others_alone(service):
    ben = service.access(*BEN)
    assert erase(service).status is Status.ERASED
    assert set(rows(service, "profiles")) == {"P2", "P3"}
    assert set(rows(service, "marketing")) == {"M2"}
    assert set(rows(service, "tickets")) == {"T2"}
    assert service.access(*BEN) == ben


def test_receipts_stay_for_tax_without_person_or_time_of_day(service):
    sales = warehouse.total_sales(service.lake.warehouse)
    erase(service)
    receipts = rows(service, "receipts")
    assert len(receipts) == 4
    assert receipts["R4"]["subject_id"] is None
    assert receipts["R4"]["created_at"] == datetime(2025, 3, 5)
    assert receipts["R2"]["created_at"] == datetime(2025, 3, 3, 10, 11, 12)
    assert warehouse.total_sales(service.lake.warehouse) == sales == 15000


def test_the_person_is_removed_from_somebody_elses_ticket(service):
    erase(service)
    (ticket,) = service.access(*CAT)["tickets"]
    assert ticket["body"] == "Hello, Cat Cole here. I shop for [erased]. Ring 07700 900003."
    assert ticket["redacted"] == "Hello, [name] here. I shop for [erased]. Ring [phone]."


def test_a_phone_still_used_at_home_does_not_fail_the_check(service):
    """Ann and Ben share a number. Ben's copy is his, and is not a residue of Ann."""
    erase(service)
    assert service.access(*BEN)["profiles"][0]["phone"] == "07700900001"
    erase(service, BEN)
    phone = service.master.blind_index(Kind.PHONE, "+447700900001")
    assert phone in service.ledger.tombstones()


def test_the_warehouse_keeps_no_row_of_the_person(service):
    (subject,) = service.keystore.resolve(*ANN)
    assert warehouse.rows_of(service.lake.warehouse, [subject]) > 0
    erase(service)
    assert warehouse.rows_of(service.lake.warehouse, [subject]) == 0
    assert subject.encode() not in service.lake.warehouse.read_bytes()


def test_late_records_from_before_the_erasure_are_refused(service):
    erase(service)
    land(
        service.lake,
        "2026-02",
        profiles=[signup("P7", "Ann Archer", "ANN@mail.example", at="2025-12-01T00:00:00")],
        receipts=[("R7", "2026-01-02 12:34:56", CARDS["ann"], 700)],
        tickets=[
            {
                "record_id": "T7",
                "created_at": "2026-01-03T00:00:00",
                "email": "cat@mail.example",
                "topic": "card",
                "body": "Still shopping for ann@mail.example",
            }
        ],
        marketing=[("M7", "2026-01-04T00:00:00", "ann@mail.example")],
    )
    report = service.load()
    assert report.suppressed == {"profiles": 1, "marketing": 1}
    receipt = rows(service, "receipts")["R7"]
    assert (receipt["subject_id"], receipt["created_at"]) == (None, datetime(2026, 1, 2))
    assert rows(service, "tickets")["T7"]["redacted"] == "Still shopping for [erased]"


def test_somebody_who_comes_back_is_a_new_member(service):
    (old,) = erase(service).subjects
    land(
        service.lake,
        "2026-02",
        profiles=[signup("P8", "Ann Archer", "ann@mail.example", at="2026-02-10T00:00:00")],
    )
    service.load()
    (new,) = service.keystore.resolve(*ANN)
    assert new != old
    assert len(service.access(*ANN)["profiles"]) == 1
    service.reconcile()
    assert len(service.access(*ANN)["profiles"]) == 1, "a later check must not erase them again"


def test_a_legal_hold_stops_the_erasure_until_it_is_released(service):
    request = service.receive(*ANN, DAY)
    (subject,) = request.subjects
    service.ledger.place_hold(subject, "Open fraud case")
    with pytest.raises(NotAllowed, match="Open fraud case"):
        service.shred(request.id)
    assert service.ledger.get(request.id).status is Status.ON_HOLD
    assert service.access(*ANN)["profiles"]
    service.ledger.release_hold(subject)
    assert service.shred(request.id).status is Status.SHREDDED


def test_asking_twice_opens_one_request(service):
    assert service.receive(*ANN, DAY).id == service.receive(Kind.CARD, CARDS["ann"], DAY).id


def test_unfinished_requests_show_up_when_overdue(service):
    request = service.receive(*ANN, DAY)
    assert service.overdue(date(2026, 2, 19)) == []
    assert [r.id for r in service.overdue(date(2026, 2, 20))] == [request.id]
    erase(service)
    assert service.overdue(date(2026, 2, 20)) == []


def test_waiting_batches_must_be_loaded_before_a_sweep(service):
    service.shred(service.receive(*ANN, DAY).id)
    land(service.lake, "2026-02", profiles=[signup("P7", "Ann", "ann@mail.example")])
    with pytest.raises(NotAllowed, match="waiting batches"):
        service.sweep()


@pytest.mark.parametrize("broken", ["keystore", "sweep", "warehouse"])
def test_after_a_crash_the_same_calls_finish_the_job(service, monkeypatch, broken):
    request = service.receive(*ANN, DAY)

    def crash(*_, **__):
        raise RuntimeError("power cut")

    with monkeypatch.context() as patch:
        if broken == "keystore":
            patch.setattr(service.keystore, "shred", crash)
        elif broken == "sweep":
            patch.setattr("loyalty_data_erasure.sweep._edit_mentions", crash)
        else:
            patch.setattr(warehouse, "build", crash)
        with pytest.raises(RuntimeError):
            service.shred(request.id)
            service.sweep()
    service.shred(request.id)
    service.sweep()
    assert service.ledger.get(request.id).status is Status.ERASED
    assert service.ledger.steps(request.id)["shred"]["keys_deleted"] == 1
    assert "ann@" not in json.dumps(service.access(*CAT), default=str)


def test_a_restored_backup_is_erased_again(service, tmp_path):
    shutil.copytree(service.lake.bronze, tmp_path / "bronze")
    shutil.copy(service.lake.keystore, tmp_path / "keystore.db")
    erase(service)
    shutil.rmtree(service.lake.bronze)
    shutil.copytree(tmp_path / "bronze", service.lake.bronze)
    shutil.copy(tmp_path / "keystore.db", service.lake.keystore)
    with ErasureService(service.lake, lambda: NOW) as restored:
        assert restored.access(*ANN)["profiles"], "the backup must really bring Ann back"
        restored.reconcile()
        with pytest.raises(SubjectNotFound):
            restored.access(*ANN)
        assert set(rows(restored, "profiles")) == {"P2", "P3"}


class TestVerifier:
    """A check that cannot fail proves nothing, so each test plants something to find."""

    def shredded(self, service):
        service.shred(service.receive(*ANN, DAY).id)

    @pytest.mark.parametrize(
        "text",
        ["export of ANN@MAIL.EXAMPLE", "card 9826-0000-0000-0001", "id,email\n1,ann@mail.example"],
    )
    def test_finds_a_forgotten_export(self, service, text):
        self.shredded(service)
        (service.lake.root / "export.csv").write_text(text)
        with pytest.raises(VerificationFailed, match=r"export\.csv: an erased"):
            service.sweep()
        assert service.ledger.with_status(Status.SHREDDED), "no certificate without proof"
        assert not any(service.lake.certificates.iterdir())

    def test_the_message_does_not_repeat_what_it_found(self, service):
        self.shredded(service)
        (service.lake.root / "export.csv").write_text("ann@mail.example")
        with pytest.raises(VerificationFailed) as caught:
            service.sweep()
        assert "ann" not in str(caught.value)

    def test_looks_inside_other_peoples_encrypted_tickets(self, service):
        self.shredded(service)
        service.keystore.db.execute("delete from mention")
        with pytest.raises(VerificationFailed, match="tickets"):
            service.sweep()

    def test_looks_inside_forgotten_databases(self, service):
        self.shredded(service)
        with duckdb.connect(str(service.lake.root / "old.duckdb")) as con:
            con.execute("create table copy as select 'ann@mail.example' as contact")
        with pytest.raises(VerificationFailed, match=r"old\.duckdb"):
            service.sweep()

    def test_a_file_it_cannot_read_is_a_failure(self, service):
        self.shredded(service)
        (service.lake.root / "report.xlsx").write_bytes(b"PK")
        with pytest.raises(VerificationFailed, match="cannot be checked"):
            service.sweep()


def test_the_certificate_is_signed_and_says_nothing_about_the_person(service):
    request = erase(service)
    (path,) = service.lake.certificates.iterdir()
    certificate = json.loads(path.read_text())
    assert is_genuine(certificate, service.master.public_key)
    assert not is_genuine(certificate, MasterKey(b"x" * 32).public_key)
    certificate["statement"]["received_on"] = "2026-01-01"
    assert not is_genuine(certificate, service.master.public_key)
    assert not any(s in path.read_text() for s in (*request.subjects, "ann", "Archer"))


def test_many_people_in_one_sweep_on_generated_data(big):
    world, service = big
    leaving, staying = world.people[:60], world.people[60:]
    sales = warehouse.total_sales(service.lake.warehouse)
    for person in leaving:
        service.shred(service.receive(Kind.EMAIL, person.emails[0], DAY).id)
    _, findings, requests = service.sweep()
    assert findings.clean and len(requests) == 60
    assert warehouse.total_sales(service.lake.warehouse) == sales
    for person in leaving:
        for email in person.emails:
            with pytest.raises(SubjectNotFound):
                service.keystore.resolve(Kind.EMAIL, email)
    for person in staying[:40]:
        names = {r["name"] for r in service.access(Kind.EMAIL, person.emails[0])["profiles"]}
        assert names == {person.name}


def test_small_groups_are_not_published(big):
    _, service = big
    with duckdb.connect(str(service.lake.warehouse), read_only=True) as con:
        small, shown = con.execute(
            "select count(*) filter (where members < 10),"
            " count(*) filter (where members < 10 and spend_pence is not null) from area_month"
        ).fetchone()
    assert small > 0
    assert shown == 0
