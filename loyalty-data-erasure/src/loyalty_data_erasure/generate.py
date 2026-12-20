"""Synthetic source files for Pennywell Stores, a fictional UK grocery chain. Seeded."""

from __future__ import annotations

import csv
import json
import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

FIRST = [
    "Amelia",
    "Bilal",
    "Carys",
    "Dominic",
    "Eilidh",
    "Farah",
    "Gareth",
    "Harriet",
    "Imran",
    "Jasmine",
    "Kofi",
    "Lowri",
    "Marcus",
    "Nadia",
    "Owen",
    "Priya",
    "Rhys",
    "Saoirse",
    "Tomasz",
    "Uma",
    "Victor",
    "Wanjiru",
    "Yusuf",
    "Zofia",
]
LAST = [
    "Ashworth",
    "Begum",
    "Cartwright",
    "Davies",
    "Eze",
    "Fairclough",
    "Griffiths",
    "Hussain",
    "Ibbotson",
    "Jankowski",
    "Khan",
    "Llewellyn",
    "Macleod",
    "Nowak",
    "Okafor",
    "Patel",
    "Quigley",
    "Rowbotham",
    "Sandhu",
    "Tattersall",
    "Underhill",
    "Vaughan",
]
AREAS = [
    "B",
    "BD",
    "BS",
    "CF",
    "EH",
    "G",
    "HU",
    "L",
    "LE",
    "LS",
    "M",
    "NE",
    "NG",
    "NR",
    "OX",
    "PE",
    "PL",
    "S",
    "SA",
    "YO",
]
TOPICS = {
    "points": "My points from last week are missing.",
    "refund": "I was charged twice for the same shop and would like a refund.",
    "delivery": "The delivery left out half of the order.",
    "card": "My card will not scan at the till.",
}
CAMPAIGNS = ("autumn-bakes", "double-points", "new-range", "weekend-offer")


@dataclass
class Person:
    name: str
    phone: str
    area: str
    birth_year: int
    emails: list[str] = field(default_factory=list)
    cards: list[str] = field(default_factory=list)


class World:
    """People and what they did, month by month."""

    def __init__(self, people: int, months: int, seed: int = 7, start: str = "2025-01-01") -> None:
        self.rng = random.Random(seed)
        self.months = months
        self.start = datetime.fromisoformat(start)
        self._cards = 0
        self.people = [self._person(i) for i in range(people)]
        for i in range(0, people - 1, 20):
            # A household: two people, one phone.
            self.people[i + 1].phone = self.people[i].phone

    def _person(self, number: int) -> Person:
        first, last = self.rng.choice(FIRST), self.rng.choice(LAST)
        person = Person(
            f"{first} {last}",
            f"+447{self.rng.randrange(10**9):09d}",
            self.rng.choice(AREAS),
            self.rng.randrange(1940, 2007),
        )
        person.emails.append(f"{first}.{last}{number}@mail.example".lower())
        person.cards.append(self._card())
        return person

    def _card(self) -> str:
        self._cards += 1
        return f"9826{self._cards * 7_919 % 10**12:012d}"

    def month_start(self, month: int) -> datetime:
        year, index = divmod(self.start.year * 12 + self.start.month - 1 + month, 12)
        return datetime(year, index + 1, 1)

    def _moment(self, month: int) -> datetime:
        begin, end = self.month_start(month), self.month_start(month + 1)
        return begin + timedelta(seconds=self.rng.randrange(int((end - begin).total_seconds())))

    def _messy(self, email: str) -> str:
        return self.rng.choice((email, email, email, email.upper(), f" {email} "))

    def write(self, landing: Path) -> None:
        joined: list[Person] = []
        order = self.people[:]
        self.rng.shuffle(order)
        # Half of the members join in the first month, the rest evenly afterwards.
        first = len(order) // 2 if self.months > 1 else len(order)
        later = max(1, -(-(len(order) - first) // max(1, self.months - 1)))
        counter = 0
        for month in range(self.months):
            folder = landing / self.month_start(month).strftime("%Y-%m")
            folder.mkdir(parents=True, exist_ok=True)
            begin = 0 if month == 0 else first + (month - 1) * later
            new = order[begin : first + month * later]
            joined += new
            signups = [self._signup(p, month, p.emails[0], p.cards[0]) for p in new]
            for person in self.rng.sample(joined, len(joined) // 250):
                signups += self._second_signup(person, month)
            if signups:
                signups.append({**signups[0], "email": "", "card": ""})
            for record in signups:
                counter += 1
                record["record_id"] = f"P{counter:07d}"
            _jsonl(folder / "profiles.jsonl", signups)
            self._receipts(folder / "receipts.csv", joined, month)
            self._tickets(folder / "tickets.jsonl", joined, month)
            self._marketing(folder / "marketing.parquet", joined, month)

    def _signup(self, person: Person, month: int, email: str, card: str) -> dict:
        return {
            "record_id": "",
            "created_at": self._moment(month).isoformat(),
            "name": person.name,
            "email": self._messy(email),
            "phone": person.phone.replace("+44", self.rng.choice(("0", "+44 ", "0044"))),
            "card": " ".join(card[i : i + 4] for i in range(0, 16, 4)),
            "postcode_area": person.area,
            "birth_year": person.birth_year,
        }

    def _second_signup(self, person: Person, month: int) -> list[dict]:
        """A lost card, a changed email, or two separate accounts that a third form joins up."""
        case = self.rng.randrange(3)
        email, card = person.emails[0], person.cards[0]
        if case in (0, 2):
            card = self._card()
        if case in (1, 2):
            email = f"{self.rng.randrange(10**6)}.{person.emails[0]}"
        person.emails.append(email)
        person.cards.append(card)
        records = [self._signup(person, month, email, card)]
        if case == 2:
            records.append(self._signup(person, month, person.emails[0], card))
        return records

    def _receipts(self, path: Path, members: list[Person], month: int) -> None:
        with path.open("w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["record_id", "created_at", "store", "card", "items", "total_pence"])
            prefix = self.month_start(month).strftime("R%y%m")
            for i in range(int(len(members) * 0.55)):
                guest = self.rng.random() < 0.12
                card = "" if guest else self.rng.choice(self.rng.choice(members).cards)
                items = 1 + int(self.rng.expovariate(1 / 14))
                total = int(items * self.rng.uniform(120, 420))
                moment = self._moment(month).isoformat(sep=" ")
                store = f"ST{self.rng.randrange(1, 41):03d}"
                writer.writerow([f"{prefix}-{i:06d}", moment, store, card, items, total])

    def _tickets(self, path: Path, members: list[Person], month: int) -> None:
        rows = []
        prefix = self.month_start(month).strftime("T%y%m")
        for i in range(max(1, len(members) // 25)):
            person = self.rng.choice(members)
            topic = self.rng.choice(list(TOPICS))
            body = f"Hello, {person.name} here. {TOPICS[topic]}"
            body += self.rng.choice(
                (
                    f" Please write to {person.emails[0]}.",
                    f" You can ring me on {person.phone.replace('+44', '0')}.",
                    f" My card is {person.cards[0]}.",
                )
            )
            if self.rng.random() < 0.06:
                other = self.rng.choice(members)
                body += f" I shop for a neighbour too, their account is {other.emails[0]}."
            rows.append(
                {
                    "record_id": f"{prefix}-{i:05d}",
                    "created_at": self._moment(month).isoformat(),
                    "email": self._messy(self.rng.choice(person.emails)),
                    "topic": topic,
                    "body": body,
                }
            )
        _jsonl(path, rows)

    def _marketing(self, path: Path, members: list[Person], month: int) -> None:
        prefix = self.month_start(month).strftime("M%y%m")
        rows = [
            {
                "record_id": f"{prefix}-{i:06d}",
                "created_at": self._moment(month),
                "email": self.rng.choice(self.rng.choice(members).emails),
                "campaign": self.rng.choice(CAMPAIGNS),
                "event": self.rng.choice(("sent", "sent", "opened", "clicked")),
            }
            for i in range(len(members) // 3)
        ]
        pq.write_table(pa.Table.from_pylist(rows), path)


def _jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
