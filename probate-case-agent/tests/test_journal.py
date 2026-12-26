from __future__ import annotations

import os
import signal
import sqlite3
import subprocess
import sys
from datetime import date

import pytest

from probate_case_agent.errors import LostLease
from probate_case_agent.journal import Journal

DAY = date(2027, 1, 11)


@pytest.fixture
def journal() -> Journal:
    journal = Journal()
    journal.create("run", {})
    return journal


def test_events_come_back_in_order(journal):
    epoch = journal.claim("run", now=0)
    for n in range(3):
        journal.append("run", epoch, DAY, "done", {"n": n})
    assert [(e.seq, e.body["n"]) for e in journal.events("run")] == [(1, 0), (2, 1), (3, 2)]


@pytest.mark.parametrize("statement", ["UPDATE events SET body = '{}'", "DELETE FROM events"])
def test_history_cannot_be_rewritten(journal, statement):
    journal.append("run", journal.claim("run", now=0), DAY, "done", {})
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        journal._db.execute(statement)


def test_only_one_worker_holds_a_run(journal):
    assert journal.claim("run", now=0, seconds=60) == 1
    assert journal.claim("run", now=59) is None
    assert journal.claim("run", now=60) == 2


def test_a_worker_that_slept_through_its_lease_cannot_write(journal):
    slow = journal.claim("run", now=0)
    quick = journal.claim("run", now=61)
    with pytest.raises(LostLease):
        journal.append("run", slow, DAY, "done", {})
    journal.release("run", slow)  # letting go late must not free the new owner's lease
    assert journal.claim("run", now=62) is None
    assert journal.append("run", quick, DAY, "done", {}) == 1


def test_event_and_status_are_written_together_or_not_at_all(journal):
    epoch = journal.claim("run", now=0)
    with pytest.raises(sqlite3.IntegrityError):
        journal.append("run", epoch, DAY, "done", {}, status="nonsense")
    assert journal.events("run") == []
    journal.append("run", epoch, DAY, "done", {}, status="sleeping", wake_on=DAY)
    assert journal.status("run") == ("sleeping", DAY)


def test_what_was_recorded_survives_a_real_kill(tmp_path):
    """Kills a process with SIGKILL while it writes, then reads what it left."""
    path = tmp_path / "journal.db"
    child = f"""
from datetime import date
from probate_case_agent.journal import Journal
j = Journal({str(path)!r})
j.create("run", {{}})
epoch = j.claim("run", 0)
n = 0
while True:
    j.append("run", epoch, date(2027, 1, 11), "done", {{"n": n}})
    print(n, flush=True)
    n += 1
"""
    process = subprocess.Popen(
        [sys.executable, "-c", child],
        stdout=subprocess.PIPE,
        text=True,
        env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)},
    )
    for _ in range(25):
        promised = int(process.stdout.readline())
    process.send_signal(signal.SIGKILL)
    process.wait()
    kept = [e.body["n"] for e in Journal(str(path)).events("run")]
    assert kept == list(range(len(kept)))  # no holes
    assert len(kept) > promised  # nothing it had reported as written is missing
