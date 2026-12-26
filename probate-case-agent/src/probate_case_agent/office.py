"""The world outside: banks, HMRC, the probate registry, the post and a solicitor. Simulated.

It outlives any crash of the agent, and it keeps count of everything that really happened. The three
ways out differ in the one respect that matters after a crash:

- email and the registry's portal take an idempotency key, so a repeat is recognised;
- paper post has no key, but the post book can be searched for our reference;
- the bank has neither. Only a person looking at the statement can say if a payment went.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any


@dataclass(frozen=True)
class Letter:
    id: str
    sender: str
    arrives: date
    text: str


@dataclass(frozen=True)
class Correspondent:
    """How an institution behaves. `text` is its first reply, or None if it ignores us."""

    channel: str = "email"  # or "post"
    days: int = 14
    text: str | None = ""
    after_chasing: str | None = None
    later: tuple[int, str] | None = None  # days after the reply, and a second letter


@dataclass
class Office:
    today: date
    correspondents: dict[str, Correspondent]
    solicitor_days: int = 2
    solicitor_says: str = "yes"

    sent: list[dict[str, Any]] = field(default_factory=list)
    payments: list[dict[str, Any]] = field(default_factory=list)
    applications: list[dict[str, Any]] = field(default_factory=list)
    inbox: list[Letter] = field(default_factory=list)
    questions: dict[str, dict[str, Any]] = field(default_factory=dict)
    _by_key: dict[str, str] = field(default_factory=dict)

    # --- ways out -----------------------------------------------------------------------

    def email(self, to: str, body: str, key: str) -> str:
        if key not in self._by_key:
            self._by_key[key] = self._deliver(to, body, key)
        return self._by_key[key]

    def post(self, to: str, body: str, reference: str) -> str:
        return self._deliver(to, body, reference)

    def post_book(self, reference: str) -> str | None:
        """The receipt for a letter carrying this reference, if one went out."""
        return next((s["receipt"] for s in self.sent if s["reference"] == reference), None)

    def pay(self, to: str, pounds: int) -> str:
        self.payments.append({"to": to, "pounds": pounds, "day": self.today})
        return f"PAY{len(self.payments):04d}"

    def apply_for_probate(self, figures: dict[str, Any], key: str) -> str:
        if key not in self._by_key:
            self.applications.append({"figures": figures, "day": self.today})
            self._by_key[key] = f"PROB{len(self.applications):04d}"
        return self._by_key[key]

    def _deliver(self, to: str, body: str, reference: str) -> str:
        who = self.correspondents[to]
        earlier = sum(1 for s in self.sent if s["to"] == to)
        receipt = f"OUT{len(self.sent) + 1:04d}"
        self.sent.append(
            {"to": to, "body": body, "reference": reference, "receipt": receipt, "day": self.today}
        )
        text = who.text if earlier == 0 else who.after_chasing
        if text:
            arrives = self.today + timedelta(days=who.days)
            self._receive(to, arrives, text)
            if who.later:
                self._receive(to, arrives + timedelta(days=who.later[0]), who.later[1])
        return receipt

    def _receive(self, sender: str, arrives: date, text: str) -> None:
        self.inbox.append(Letter(f"IN{len(self.inbox) + 1:04d}", sender, arrives, text))

    # --- ways in ------------------------------------------------------------------------

    def letters(self) -> list[Letter]:
        return [m for m in self.inbox if m.arrives <= self.today]

    def ask(self, question_id: str, question: dict[str, Any]) -> None:
        """Puts a question on the solicitor's desk. Asking again changes nothing."""
        if question_id in self.questions:
            return
        answer = self.solicitor_says
        if question["kind"] == "did_it_happen":  # they read the bank statement
            wanted = question["payment"]
            found = any(
                p["to"] == wanted["to"] and p["pounds"] == wanted["pounds"] for p in self.payments
            )
            answer = "yes" if found else "no"
        self.questions[question_id] = {
            "answer": answer,
            "on": self.today + timedelta(days=self.solicitor_days),
        }

    def answer_to(self, question_id: str) -> str | None:
        q = self.questions.get(question_id)
        return q["answer"] if q and q["on"] <= self.today else None

    def next_event_after_today(self) -> date | None:
        coming = [m.arrives for m in self.inbox if m.arrives > self.today]
        coming += [q["on"] for q in self.questions.values() if q["on"] > self.today]
        return min(coming, default=None)
