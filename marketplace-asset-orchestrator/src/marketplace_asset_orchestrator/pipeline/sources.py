"""Seeded simulator of Tidemark Market's landing zone.

Files arrive one day at a time, as they would from the order, returns, catalogue and treasury
systems:

* ``orders/YYYY-MM-DD.jsonl``  order events landed that day: new orders, plus late ``updated`` and
  ``cancelled`` events for orders from the previous two days, and about 1.5% re-sent duplicates
* ``returns/YYYY-MM-DD.csv``   returns received that day, for orders placed 2 to 30 days earlier
  (a few are invalid: more units than were bought)
* ``catalogue/YYYY-MM-DD.parquet``  the full product catalogue snapshot (commission rates change
  on a handful of days)
* ``fx/YYYY-MM.json``          EUR to GBP daily rates, month to date: the file grows every day

One day contains a price glitch (a seller's prices keyed 10x too high), which
``correct_price_glitch`` later fixes by re-delivering that day's orders file.
"""

from __future__ import annotations

import csv
import json
import math
import random
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

import duckdb

CATEGORIES = {
    "jewellery": 0.12,
    "homeware": 0.10,
    "prints": 0.09,
    "ceramics": 0.11,
    "textiles": 0.10,
    "stationery": 0.08,
    "toys": 0.12,
    "candles": 0.10,
}
START = date(2026, 10, 1)
GLITCH_DAY = date(2026, 11, 12)
GLITCH_SELLER = "S0042"
# Days on which the catalogue changes (commission promotions and category moves).
CATALOGUE_CHANGE_DAYS = {date(2026, 10, 15), date(2026, 11, 5), date(2026, 11, 20)}
PEAK_DAYS = {date(2026, 11, 27): 3.0, date(2026, 11, 28): 1.8, date(2026, 11, 30): 2.2}


@dataclass
class Product:
    sku: str
    seller_id: str
    title: str
    category: str
    commission_rate: float
    price_gbp: float


@dataclass
class Marketplace:
    root: Path
    seed: int = 7
    sellers: int = 400
    skus: int = 6000
    orders_per_day: int = 1800
    rng: random.Random = field(init=False)
    products: list[Product] = field(init=False)
    pending_events: dict[date, list[dict]] = field(default_factory=dict)
    pending_returns: dict[date, list[dict]] = field(default_factory=dict)
    fx: dict[str, dict[str, float]] = field(default_factory=dict)
    landed: list[date] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.rng = random.Random(self.seed)
        cats = list(CATEGORIES)
        self.products = []
        for i in range(self.skus):
            category = cats[i % len(cats)] if self.rng.random() < 0.7 else self.rng.choice(cats)
            price = round(math.exp(self.rng.gauss(math.log(24), 0.7)), 2)
            self.products.append(
                Product(
                    sku=f"K{i:05d}",
                    seller_id=f"S{self.rng.randrange(self.sellers):04d}",
                    title=f"{category.title()} item {i}",
                    category=category,
                    commission_rate=CATEGORIES[category],
                    price_gbp=min(max(price, 3.5), 240.0),
                )
            )
        for sub in ("orders", "returns", "catalogue", "fx"):
            (self.root / sub).mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ landing
    def land_until(self, last_day: date) -> None:
        day = self.landed[-1] + timedelta(days=1) if self.landed else START
        while day <= last_day:
            self.land_day(day)
            day += timedelta(days=1)

    def land_day(self, day: date) -> None:
        if day in CATALOGUE_CHANGE_DAYS:
            self._change_catalogue(day)
        rate = self._fx_rate(day)
        events = self._orders_for(day, rate)
        events.extend(self.pending_events.pop(day, []))
        events.sort(key=lambda e: e["event_ts"])
        dupes = [e for e in events if self.rng.random() < 0.015]
        self._write_jsonl(self.root / "orders" / f"{day}.jsonl", events + dupes)
        self._write_returns(day, self.pending_returns.pop(day, []))
        self._write_catalogue(day)
        self.landed.append(day)

    # ------------------------------------------------------------------ generators
    def _fx_rate(self, day: date) -> float:
        month = day.strftime("%Y-%m")
        previous = [r for m in sorted(self.fx) for r in self.fx[m].values()]
        last = previous[-1] if previous else 0.8690
        rate = round(last * math.exp(self.rng.gauss(0, 0.003)), 4)
        self.fx.setdefault(month, {})[day.isoformat()] = rate
        path = self.root / "fx" / f"{month}.json"
        path.write_text(
            json.dumps({"base": "EUR", "quote": "GBP", "rates": self.fx[month]}, indent=1)
        )
        return rate

    def _volume(self, day: date) -> int:
        weekday = [1.0, 0.95, 0.95, 1.0, 1.05, 1.1, 1.2][day.weekday()]
        run_up = 1.0 + 0.012 * max(0, (day - date(2026, 11, 1)).days)
        mult = PEAK_DAYS.get(day, 1.0) * weekday * run_up
        return max(1, int(self.orders_per_day * mult * self.rng.uniform(0.93, 1.07)))

    def _orders_for(self, day: date, rate: float) -> list[dict]:
        events: list[dict] = []
        for n in range(self._volume(day)):
            order_id = f"TM{day:%y%m%d}{n:05d}"
            currency = "EUR" if self.rng.random() < 0.12 else "GBP"
            lines = []
            for _ in range(1 + min(3, int(self.rng.expovariate(1.4)))):
                p = self.rng.choice(self.products)
                price = p.price_gbp if currency == "GBP" else round(p.price_gbp / rate, 2)
                if day == GLITCH_DAY and p.seller_id == GLITCH_SELLER:
                    price = round(price * 10, 2)
                lines.append(
                    {
                        "sku": p.sku,
                        "seller_id": p.seller_id,
                        "qty": 1 + int(self.rng.random() < 0.18),
                        "unit_price": price,
                    }
                )
            ts = datetime.combine(day, datetime.min.time()) + timedelta(
                seconds=self.rng.randrange(86_400)
            )
            placed = {
                "event_id": f"E{order_id}P",
                "order_id": order_id,
                "order_date": day.isoformat(),
                "event_type": "placed",
                "event_ts": ts.isoformat(),
                "buyer_id": f"B{self.rng.randrange(90_000):05d}",
                "currency": currency,
                "lines": lines,
            }
            events.append(placed)
            self._late_events(day, placed)
            self._schedule_returns(day, placed)
        return events

    def _late_events(self, day: date, placed: dict) -> None:
        roll = self.rng.random()
        if roll >= 0.05:
            return
        lag = self.rng.choice([0, 1, 1, 2])
        when = datetime.fromisoformat(placed["event_ts"]) + timedelta(days=lag, hours=1)
        event = dict(placed, event_ts=when.isoformat())
        if roll < 0.02:
            event.update(event_id=f"E{placed['order_id']}C", event_type="cancelled")
        else:
            lines = [dict(line) for line in placed["lines"]]
            lines[0]["qty"] = max(1, lines[0]["qty"] + self.rng.choice([-1, 1]))
            event.update(event_id=f"E{placed['order_id']}U", event_type="updated", lines=lines)
        self.pending_events.setdefault(when.date(), []).append(event)

    def _schedule_returns(self, day: date, placed: dict) -> None:
        for line in placed["lines"]:
            if self.rng.random() >= 0.065:
                continue
            lag = min(30, 2 + int(self.rng.expovariate(1 / 7)))
            qty = line["qty"] if self.rng.random() < 0.8 else 1
            if self.rng.random() < 0.004:
                qty = line["qty"] + 2  # data error: more units than bought
            self.pending_returns.setdefault(day + timedelta(days=lag), []).append(
                {
                    "return_id": f"R{placed['order_id']}{line['sku']}",
                    "order_id": placed["order_id"],
                    "sku": line["sku"],
                    "qty": qty,
                    "refund_amount": round(qty * line["unit_price"], 2),
                    "currency": placed["currency"],
                    "reason": self.rng.choice(
                        [
                            "changed_mind",
                            "damaged",
                            "not_as_described",
                            "wrong_size",
                            "late_delivery",
                        ]
                    ),
                }
            )

    def _change_catalogue(self, day: date) -> None:
        for p in self.rng.sample(self.products, 120):
            if self.rng.random() < 0.5:
                p.commission_rate = round(max(0.05, p.commission_rate - 0.02), 3)
            else:
                p.category = self.rng.choice(list(CATEGORIES))
                p.commission_rate = CATEGORIES[p.category]

    # ------------------------------------------------------------------ writers
    @staticmethod
    def _write_jsonl(path: Path, rows: list[dict]) -> None:
        with path.open("w") as fh:
            for row in rows:
                fh.write(json.dumps(row, separators=(",", ":")) + "\n")

    def _write_returns(self, day: date, rows: list[dict]) -> None:
        path = self.root / "returns" / f"{day}.csv"
        fields = ["return_id", "order_id", "sku", "qty", "refund_amount", "currency", "reason"]
        with path.open("w", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            for row in sorted(rows, key=lambda r: r["return_id"]):
                writer.writerow(row)

    def _write_catalogue(self, day: date) -> None:
        # Bulk-load through a temporary CSV: row-by-row inserts would dominate generation time.
        tmp = self.root / "catalogue" / f".{day}.csv"
        with tmp.open("w", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(
                ["sku", "seller_id", "title", "category", "commission_rate", "list_price_gbp"]
            )
            for p in self.products:
                writer.writerow(
                    [
                        p.sku,
                        p.seller_id,
                        p.title,
                        p.category,
                        f"{p.commission_rate:.3f}",
                        f"{p.price_gbp:.2f}",
                    ]
                )
        path = self.root / "catalogue" / f"{day}.parquet"
        con = duckdb.connect()
        con.execute(
            f"""copy (
                select sku, seller_id, title, category,
                    cast(commission_rate as decimal(5, 3)) as commission_rate,
                    cast(list_price_gbp as decimal(10, 2)) as list_price_gbp
                from read_csv('{tmp}', header = true, all_varchar = true)
                order by sku
            ) to '{path}' (format parquet)"""
        )
        con.close()
        tmp.unlink()


def correct_price_glitch(root: Path, day: date = GLITCH_DAY, seller: str = GLITCH_SELLER) -> int:
    """Re-delivers one day's orders file with the mis-keyed prices divided by 10."""
    path = root / "orders" / f"{day}.jsonl"
    fixed = 0
    out: list[str] = []
    for raw in path.read_text().splitlines():
        event = json.loads(raw)
        if event["order_date"] == day.isoformat():
            for line in event["lines"]:
                if line["seller_id"] == seller:
                    line["unit_price"] = round(line["unit_price"] / 10, 2)
                    fixed += 1
        out.append(json.dumps(event, separators=(",", ":")))
    path.write_text("\n".join(out) + "\n")
    return fixed


def generate(root: Path, last_day: date, seed: int = 7, orders_per_day: int = 1800) -> Marketplace:
    market = Marketplace(root, seed=seed, orders_per_day=orders_per_day)
    market.land_until(last_day)
    return market
