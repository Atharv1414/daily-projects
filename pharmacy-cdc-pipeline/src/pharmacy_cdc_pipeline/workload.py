"""A seeded, realistic workload for the dispensing database.

Fernleigh Pharmacy Group (fictional) runs community pharmacies. Each step is one business
transaction: a prescription arrives with its items and takes stock, a pharmacist dispenses it,
the patient collects it, a delivery restocks the shelf, a patient moves house, or a patient's
record is erased. About 1% of transactions fail and roll back, and a little bad data slips in
(invalid NHS numbers, zero quantities) as it does in real systems.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .source import SourceDatabase

DRUGS = [
    "amoxicillin 500mg caps",
    "atorvastatin 20mg tabs",
    "amlodipine 5mg tabs",
    "lansoprazole 30mg caps",
    "levothyroxine 50mcg tabs",
    "metformin 500mg tabs",
    "omeprazole 20mg caps",
    "ramipril 5mg caps",
    "salbutamol 100mcg inhaler",
    "sertraline 50mg tabs",
    "simvastatin 40mg tabs",
    "co-codamol 30/500 tabs",
    "bisoprolol 2.5mg tabs",
    "citalopram 20mg tabs",
    "folic acid 5mg tabs",
    "paracetamol 500mg tabs",
    "naproxen 500mg tabs",
    "mirtazapine 15mg tabs",
]
TOWNS = [
    ("Fernleigh High Street", "North West"),
    ("Ashby Road", "East Midlands"),
    ("Harbourside", "South West"),
    ("Kirkgate", "Yorkshire"),
    ("Castle Wynd", "Scotland"),
    ("Mill Lane", "West Midlands"),
    ("Station Parade", "London"),
    ("Quayside", "North East"),
    ("Market Cross", "East of England"),
    ("Abbey Walk", "South East"),
    ("Tredegar Row", "Wales"),
    ("Bridge End", "North West"),
]
FIRST = [
    "Amira",
    "Ben",
    "Chloe",
    "Dev",
    "Eilidh",
    "Finn",
    "Grace",
    "Hamza",
    "Isla",
    "Jonah",
    "Kezia",
    "Liam",
    "Maya",
    "Noah",
    "Orla",
    "Priya",
    "Rhys",
    "Sana",
    "Tom",
    "Zofia",
]
LAST = [
    "Ahmed",
    "Brown",
    "Clarke",
    "Davies",
    "Evans",
    "Fraser",
    "Green",
    "Hughes",
    "Iqbal",
    "Jones",
    "Kaur",
    "Lewis",
    "Murphy",
    "Nowak",
    "Okafor",
    "Patel",
    "Reid",
    "Smith",
]
POSTCODES = [
    "M14 6PR",
    "LE11 3TU",
    "PL1 2AA",
    "LS6 1BX",
    "EH8 9YL",
    "B29 6BD",
    "SE15 4QN",
    "NE1 3DY",
    "CB2 1TN",
    "BN2 0JY",
    "CF24 4HQ",
    "WA1 1QW",
]
PRESCRIBERS = ["Dr Adeyemi", "Dr Brennan", "Dr Chowdhury", "Dr Doyle", "NMP Ellis", "Dr Fung"]


def nhs_check_digit(nine: str) -> int | None:
    """Modulus 11 check digit for the first nine digits; None when no valid digit exists."""
    total = sum(int(d) * w for d, w in zip(nine, range(10, 1, -1), strict=True))
    check = 11 - total % 11
    if check == 11:
        return 0
    return None if check == 10 else check


def is_valid_nhs_number(value: str | None) -> bool:
    if value is None or len(value) != 10 or not value.isdigit():
        return False
    return nhs_check_digit(value[:9]) == int(value[9])


@dataclass
class WorkloadStats:
    transactions: int = 0
    rolled_back: int = 0
    by_kind: dict[str, int] = field(default_factory=dict)


class Workload:
    """Generates business transactions against a :class:`SourceDatabase`."""

    def __init__(
        self, source: SourceDatabase, seed: int = 7, start: datetime = datetime(2026, 10, 5, 8, 30)
    ) -> None:
        self.source = source
        self.rng = random.Random(seed)
        self.clock = start
        self.stats = WorkloadStats()
        self._next = {"patient": 1, "rx": 1, "item": 1}
        # Set once the source gains the exemption_code column (an online schema change).
        self.with_exemptions = False

    # -- helpers ------------------------------------------------------------------------------

    def tick(self) -> datetime:
        """Advances the clock: busy daytime trading, quiet nights."""
        step = self.rng.expovariate(1 / 3.0)
        self.clock += timedelta(minutes=step)
        if self.clock.hour >= 19:
            self.clock = (self.clock + timedelta(days=1)).replace(hour=8, minute=30)
        return self.clock

    def nhs_number(self, valid: bool = True) -> str:
        while True:
            nine = "".join(str(self.rng.randint(0, 9)) for _ in range(9))
            check = nhs_check_digit(nine)
            if check is None:
                continue
            return nine + str(check if valid else (check + 1) % 10)

    def _date_of_birth(self) -> str:
        r = self.rng
        return f"{r.randint(1935, 2008)}-{r.randint(1, 12):02d}-{r.randint(1, 28):02d}"

    def _new_id(self, kind: str) -> int:
        value = self._next[kind]
        self._next[kind] += 1
        return value

    # -- reference data ----------------------------------------------------------------------

    def seed_reference_data(self, patients: int = 2_000) -> None:
        with self.source.transaction(self.tick()) as conn:
            for i, (name, region) in enumerate(TOWNS, start=1):
                conn.execute(
                    "INSERT INTO pharmacy VALUES (?, ?, ?, ?)",
                    (i, f"F{i:04d}", f"Fernleigh Pharmacy, {name}", region),
                )
                for drug in DRUGS:
                    conn.execute(
                        "INSERT INTO stock VALUES (?, ?, ?)", (i, drug, self.rng.randint(40, 400))
                    )
        for start in range(0, patients, 500):
            with self.source.transaction(self.tick()) as conn:
                for _ in range(start, min(start + 500, patients)):
                    self._insert_patient(conn)

    def _insert_patient(self, conn) -> int:
        pid = self._new_id("patient")
        if self.with_exemptions:
            # NHS prescription charge exemption categories (A-L), or None for paying patients.
            exemption = self.rng.choice([None, None, "A", "B", "D", "E", "F", "L"])
            conn.execute(
                "INSERT INTO patient (patient_id, nhs_number, full_name, postcode, date_of_birth, "
                "exemption_code) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    pid,
                    self.nhs_number(),
                    f"{self.rng.choice(FIRST)} {self.rng.choice(LAST)}",
                    self.rng.choice(POSTCODES),
                    "1980-01-01",
                    exemption,
                ),
            )
            return pid
        conn.execute(
            "INSERT INTO patient (patient_id, nhs_number, full_name, postcode, date_of_birth) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                pid,
                self.nhs_number(valid=self.rng.random() > 0.02),
                f"{self.rng.choice(FIRST)} {self.rng.choice(LAST)}",
                self.rng.choice(POSTCODES),
                self._date_of_birth(),
            ),
        )
        return pid

    # -- business transactions -----------------------------------------------------------------

    def step(self) -> str:
        kind = self.rng.choices(
            [
                "new_rx",
                "dispense",
                "collect",
                "cancel",
                "move_house",
                "delivery",
                "new_patient",
                "erase",
                "failed",
            ],
            weights=[27, 29, 30, 1, 3, 5, 3, 1, 1],
        )[0]
        try:
            with self.source.transaction(self.tick()) as conn:
                getattr(self, f"_{kind}")(conn)
        except _Rollback:
            self.stats.rolled_back += 1
        self.stats.transactions += 1
        self.stats.by_kind[kind] = self.stats.by_kind.get(kind, 0) + 1
        return kind

    def run(self, steps: int) -> WorkloadStats:
        for _ in range(steps):
            self.step()
        return self.stats

    def _random_patient(self, conn) -> int | None:
        row = conn.execute(
            "SELECT patient_id FROM patient WHERE patient_id >= ? ORDER BY patient_id LIMIT 1",
            (self.rng.randint(1, max(1, self._next["patient"] - 1)),),
        ).fetchone()
        return row[0] if row else None

    def _new_rx(self, conn) -> None:
        patient = self._random_patient(conn)
        if patient is None:
            return
        pharmacy = self.rng.randint(1, len(TOWNS))
        rx = self._new_id("rx")
        conn.execute(
            "INSERT INTO prescription "
            "(rx_id, patient_id, pharmacy_id, prescriber, status, received_at) "
            "VALUES (?, ?, ?, ?, 'received', ?)",
            (rx, patient, pharmacy, self.rng.choice(PRESCRIBERS), self.clock.isoformat()),
        )
        for drug in self.rng.sample(DRUGS, self.rng.choice([1, 1, 1, 2, 2, 3, 4])):
            quantity = self.rng.choice([7, 14, 28, 28, 28, 56, 84])
            if self.rng.random() < 0.005:
                quantity = 0  # bad data from the prescribing system
            on_hand = conn.execute(
                "SELECT on_hand FROM stock WHERE pharmacy_id = ? AND drug_code = ?",
                (pharmacy, drug),
            ).fetchone()[0]
            supplied = min(on_hand, quantity)
            conn.execute(
                "UPDATE stock SET on_hand = on_hand - ? WHERE pharmacy_id = ? AND drug_code = ?",
                (supplied, pharmacy, drug),
            )
            conn.execute(
                "INSERT INTO rx_item (item_id, rx_id, drug_code, quantity, owing) "
                "VALUES (?, ?, ?, ?, ?)",
                (self._new_id("item"), rx, drug, quantity, quantity - supplied),
            )

    def _advance(self, conn, from_status: str, to_status: str, column: str | None) -> None:
        row = conn.execute(
            "SELECT rx_id FROM prescription WHERE status = ? ORDER BY received_at LIMIT 1 OFFSET ?",
            (from_status, self.rng.randint(0, 12)),
        ).fetchone()
        if row is None:
            return
        set_time = f", {column} = ?" if column else ""
        params = (to_status, self.clock.isoformat(), row[0]) if column else (to_status, row[0])
        conn.execute(f"UPDATE prescription SET status = ?{set_time} WHERE rx_id = ?", params)

    def _dispense(self, conn) -> None:
        self._advance(conn, "received", "dispensed", "dispensed_at")

    def _collect(self, conn) -> None:
        self._advance(conn, "dispensed", "collected", "collected_at")

    def _cancel(self, conn) -> None:
        self._advance(conn, "received", "cancelled", None)

    def _move_house(self, conn) -> None:
        patient = self._random_patient(conn)
        if patient is not None:
            conn.execute(
                "UPDATE patient SET postcode = ? WHERE patient_id = ?",
                (self.rng.choice(POSTCODES), patient),
            )

    def _delivery(self, conn) -> None:
        pharmacy = self.rng.randint(1, len(TOWNS))
        for drug in self.rng.sample(DRUGS, 8):
            conn.execute(
                "UPDATE stock SET on_hand = on_hand + ? WHERE pharmacy_id = ? AND drug_code = ?",
                (self.rng.choice([112, 224, 448]), pharmacy, drug),
            )

    def _new_patient(self, conn) -> None:
        self._insert_patient(conn)

    def _erase(self, conn) -> None:
        """A patient's right-to-erasure request for this (secondary-use) system."""
        patient = self._random_patient(conn)
        if patient is not None:
            conn.execute("DELETE FROM patient WHERE patient_id = ?", (patient,))

    def _failed(self, conn) -> None:
        self._new_rx(conn)
        raise _Rollback  # e.g. the PMR lost its connection mid-transaction


class _Rollback(Exception):
    pass
