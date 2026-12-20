"""The erasure workflow: receive, shred, sweep, prove.

Shredding is fast and runs per person, as soon as a request is accepted. The sweep is slow and
runs for everybody at once, at night. Every step can be repeated, so after a crash the same call
is made again.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, date, datetime
from types import TracebackType

from . import bronze, certificate, crypto, warehouse
from .config import ENCRYPTED_COLUMNS, POLICIES, Lake
from .crypto import MasterKey
from .deadlines import due_date
from .errors import NotAllowed, VerificationFailed
from .identifiers import STRONG, Kind
from .ingest import Loader, LoadReport
from .keystore import Keystore
from .ledger import Ledger, Request, Status
from .lock import exclusive
from .sweep import SweepReport, sweep
from .verify import Findings, Verifier

log = logging.getLogger(__name__)


def utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None, microsecond=0)


class ErasureService:
    def __init__(self, lake: Lake, clock: Callable[[], datetime] = utc_now) -> None:
        self.lake = lake.create()
        self.master = MasterKey.load(lake.master_key)
        self.keystore = Keystore(lake.keystore, self.master)
        self.ledger = Ledger(lake.ledger)
        self.clock = clock

    def __enter__(self) -> ErasureService:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.keystore.close()
        self.ledger.close()

    # Loading and reading

    def load(self) -> LoadReport:
        with exclusive(self.lake.lock):
            bronze.remove_leftovers(self.lake.bronze)
            report = Loader(self.lake, self.keystore, self.ledger).load_all()
            warehouse.build(self.lake, self.keystore)
            return report

    def access(self, kind: Kind, normalised: str) -> dict[str, list[dict]]:
        """Everything held about a person, readable: the answer to a subject access request."""
        person = set(self.keystore.resolve(kind, normalised))
        answer: dict[str, list[dict]] = {}
        for dataset in POLICIES:
            rows = []
            for path in self.lake.files(dataset):
                for row in bronze.read(path).to_pylist():
                    if row["subject_id"] not in person:
                        continue
                    key = self.keystore.key(row["subject_id"])
                    for column in ENCRYPTED_COLUMNS[dataset]:
                        where = crypto.context(row["subject_id"], column, row["record_id"])
                        row[column] = crypto.decrypt(key, row[column], where)
                    rows.append(row)
            answer[dataset] = rows
        return answer

    # The workflow

    def receive(
        self, kind: Kind, normalised: str, received_on: date, extended: bool = False
    ) -> Request:
        """Opens a request. Checking that the sender is who they say is done before this call."""
        person = self.keystore.resolve(kind, normalised)
        for request in self.ledger.with_status(Status.RECEIVED, Status.ON_HOLD):
            if set(request.subjects) & set(person):
                return request
        return self.ledger.open(received_on, due_date(received_on, extended), person)

    def shred(self, request_id: int) -> Request:
        """Makes the person's fields unreadable. Takes milliseconds and cannot be undone."""
        with exclusive(self.lake.lock):
            request = self.ledger.get(request_id)
            if request.status in (Status.SHREDDED, Status.ERASED):
                return request
            if reason := self.ledger.hold_on(request.subjects):
                self.ledger.set_status(request_id, Status.ON_HOLD, reason)
                raise NotAllowed(f"Request {request_id} is on hold: {reason}")
            leaving = set(request.subjects)
            indexes = [
                (idx, kind)
                for idx, kind in self.keystore.indexes(request.subjects)
                # A number that somebody else in the household still uses is not only theirs.
                if kind in STRONG or not self.keystore.others_with(idx, leaving)
            ]
            # Tombstones first. If the process dies between the two, the next try still knows the
            # identifiers; the other way round, they would be lost with the key.
            self.ledger.bury(request, self.clock(), indexes)
            wrapped = self.keystore.wrapped(request.subjects)
            gone = self.keystore.shred(request.subjects)
            if self.keystore.on_disk(wrapped):
                raise VerificationFailed("A deleted key can still be read from the keystore file")
            # A retry finds the key already gone and must not record that it deleted nothing.
            self.ledger.record(
                request_id, "shred", self.clock(), {"keys_deleted": max(gone, len(leaving))}
            )
            self.ledger.set_status(request_id, Status.SHREDDED)
            log.info("request %d: %d keys shredded", request_id, gone)
            return self.ledger.get(request_id)

    def sweep(self) -> tuple[SweepReport, Findings, list[Request]]:
        """Removes the rows of everybody shredded since the last sweep, proves it, and certifies."""
        with exclusive(self.lake.lock):
            if any(self.lake.landing.iterdir()):
                # They hold details in clear, possibly of the people being erased.
                raise NotAllowed("Load the waiting batches first")
            requests = self.ledger.with_status(Status.SHREDDED)
            report, findings = self._clean(requests)
            for request in requests:
                self.ledger.record(
                    request.id,
                    "sweep",
                    self.clock(),
                    # Counts are for the whole sweep: how much one person bought is about them.
                    {"people_in_sweep": len(requests), **report.as_dict()},
                )
                self.ledger.record(
                    request.id,
                    "verify",
                    self.clock(),
                    {"files": findings.files, "values": findings.values, "residues": 0},
                )
                self.ledger.set_status(request.id, Status.ERASED)
                steps = self.ledger.steps(request.id)
                signed = certificate.issue(self.ledger.get(request.id), steps, self.master)
                certificate.save(self.lake.certificates, signed)
            return report, findings, [self.ledger.get(r.id) for r in requests]

    def reconcile(self) -> tuple[SweepReport, Findings]:
        """After a restore from backup: erases again everybody the ledger says was erased."""
        with exclusive(self.lake.lock):
            erased = self.ledger.erased_subjects()
            gone = self.keystore.shred(erased)
            log.info("reconcile: %d keys had come back", gone)
            return self._clean(self.ledger.with_status(Status.SHREDDED, Status.ERASED))

    def overdue(self, today: date) -> list[Request]:
        waiting = self.ledger.with_status(Status.RECEIVED, Status.ON_HOLD, Status.SHREDDED)
        return [r for r in waiting if r.due_on < today]

    def _clean(self, requests: list[Request]) -> tuple[SweepReport, Findings]:
        bronze.remove_leftovers(self.lake.bronze)
        subjects = {s for r in requests for s in r.subjects}
        indexes = set(self.ledger.tombstones(r.id for r in requests))
        # Somebody who came back has live identifiers that match an old tombstone.
        indexes = {i for i in indexes if self.keystore.owner(i) is None}
        report = sweep(self.lake, self.keystore, subjects, indexes, self.keystore.mentions(indexes))
        warehouse.build(self.lake, self.keystore)
        findings = Verifier(self.lake, self.keystore).check(subjects, indexes)
        if not findings.clean:
            raise VerificationFailed("; ".join(sorted(set(findings.residues))[:5]))
        self.keystore.forget_mentions(indexes)
        return report, findings
