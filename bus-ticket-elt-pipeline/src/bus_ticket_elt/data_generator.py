"""Seeded generator of realistic ticket-machine exports from three bus depots.

The landing zone it writes mimics what a regional bus operator actually receives:

* ``landing/<DEPOT>/<DEPOT>_<yyyymmdd>.csv`` - one ticket file per depot per day,
  each with a ``.ctl.json`` control file (row count and fare total).
* ``reference/routes.csv`` - static route list.
* ``reference/stops/stops_<yyyymmdd>.csv`` - daily delta of the stop register.

and it deliberately plants the problems a pipeline has to survive: about 1% bad
rows, a re-sent duplicate file, an additive schema change (``device_id``), a
breaking one (``fare_pence`` replaced by ``fare_gbp``), a truncated file whose
control totals do not match, and new stops that appear on tickets days before
the stop register lists them.
"""

from __future__ import annotations

import csv
import json
import random
import shutil
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

DEPOTS = ("ABB", "HAL", "KIR")
BASE_COLUMNS = [
    "ticket_id",
    "sold_at",
    "depot",
    "route_id",
    "board_stop",
    "alight_stop",
    "ticket_type",
    "fare_pence",
    "payment_method",
]
TICKET_TYPES = {"single": (180, 320), "return": (340, 560), "day": (480, 650), "weekly": (1900, 2400)}
TYPE_WEIGHTS = [0.55, 0.2, 0.18, 0.07]
PAYMENTS = ["contactless", "cash", "mobile", "smartcard"]
PAYMENT_WEIGHTS = [0.52, 0.18, 0.17, 0.13]
LOCALITIES = {"ABB": "Abbeyfield", "HAL": "Halbrook", "KIR": "Kirkstall Vale"}


@dataclass(frozen=True)
class Scenario:
    """Knobs controlling the planted data problems (day numbers are 1-based)."""

    start: date = date(2026, 12, 1)
    days: int = 14
    duplicate_resend: tuple[str, int] = ("KIR", 5)
    additive_drift: tuple[str, int] = ("KIR", 7)
    breaking_drift: tuple[str, int] = ("HAL", 10)
    truncated_file: tuple[str, int] = ("ABB", 12)
    new_stop_seen_day: int = 3
    new_stop_registered_day: int = 6
    bad_row_rate: float = 0.01


def _routes() -> list[dict[str, str]]:
    routes = []
    for depot in DEPOTS:
        for n in range(1, 5):
            rid = f"{depot[0]}{n}"
            routes.append({"route_id": rid, "route_name": f"{LOCALITIES[depot]} {n}", "depot": depot})
    return routes


def _stops(depot: str) -> list[dict[str, str]]:
    return [
        {
            "stop_code": f"{depot}{i:03d}",
            "stop_name": f"{LOCALITIES[depot]} Stop {i}",
            "locality": LOCALITIES[depot],
        }
        for i in range(1, 21)
    ]


NEW_STOPS = [
    {"stop_code": "KIR901", "stop_name": "Kirkstall Vale Retail Park", "locality": "Kirkstall Vale"},
    {"stop_code": "KIR902", "stop_name": "Kirkstall Vale Hospital", "locality": "Kirkstall Vale"},
]


def _write_csv(path: Path, columns: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _corrupt(row: dict, rng: random.Random, day: date) -> dict:
    kind = rng.choice(["negative_fare", "null_id", "bad_type", "wrong_day", "bad_payment"])
    row = dict(row)
    if kind == "negative_fare":
        row["fare_pence"] = str(-int(row["fare_pence"]))
    elif kind == "null_id":
        row["ticket_id"] = ""
    elif kind == "bad_type":
        row["ticket_type"] = "family??"
    elif kind == "wrong_day":
        row["sold_at"] = (datetime.combine(day, datetime.min.time()) + timedelta(days=3, hours=9)).isoformat()
    else:
        row["payment_method"] = "voucher"
    return row


def generate(out_dir: Path | str, seed: int = 42, scenario: Scenario | None = None) -> Path:
    """Write the landing and reference zones under ``out_dir`` and return it."""
    sc = scenario or Scenario()
    rng = random.Random(seed)
    out = Path(out_dir)
    for sub in ("landing", "reference"):
        shutil.rmtree(out / sub, ignore_errors=True)

    routes = _routes()
    _write_csv(out / "reference" / "routes.csv", ["route_id", "route_name", "depot"], routes)
    stop_cols = ["stop_code", "stop_name", "locality"]
    all_stops = [s for d in DEPOTS for s in _stops(d)]
    seq = 0

    for day_no in range(1, sc.days + 1):
        day = sc.start + timedelta(days=day_no - 1)
        stamp = day.strftime("%Y%m%d")
        delta = all_stops if day_no == 1 else []
        if day_no == sc.new_stop_registered_day:
            delta = NEW_STOPS
        _write_csv(out / "reference" / "stops" / f"stops_{stamp}.csv", stop_cols, delta)

        weekend = day.weekday() >= 5
        for depot in DEPOTS:
            depot_routes = [r["route_id"] for r in routes if r["depot"] == depot]
            stops = [s["stop_code"] for s in _stops(depot)]
            if depot == "KIR" and day_no >= sc.new_stop_seen_day:
                stops += [s["stop_code"] for s in NEW_STOPS]
            n_rows = int(rng.gauss(260 if weekend else 420, 25))
            columns = list(BASE_COLUMNS)
            if depot == sc.additive_drift[0] and day_no >= sc.additive_drift[1]:
                columns.append("device_id")
            breaking = depot == sc.breaking_drift[0] and day_no >= sc.breaking_drift[1]
            if breaking:
                columns[columns.index("fare_pence")] = "fare_gbp"

            rows = []
            for _ in range(n_rows):
                seq += 1
                ttype = rng.choices(list(TICKET_TYPES), TYPE_WEIGHTS)[0]
                lo, hi = TICKET_TYPES[ttype]
                fare = rng.randrange(lo, hi, 10)
                if weekend and ttype == "day":
                    fare -= 50
                sold = datetime.combine(day, datetime.min.time()) + timedelta(
                    minutes=int(rng.triangular(5 * 60 + 30, 23 * 60, 8 * 60 + 15))
                )
                board, alight = rng.sample(stops, 2)
                row = {
                    "ticket_id": f"T{seq:07d}",
                    "sold_at": sold.isoformat(),
                    "depot": depot,
                    "route_id": rng.choice(depot_routes),
                    "board_stop": board,
                    "alight_stop": alight,
                    "ticket_type": ttype,
                    "fare_pence": str(fare),
                    "payment_method": rng.choices(PAYMENTS, PAYMENT_WEIGHTS)[0],
                }
                if rng.random() < sc.bad_row_rate:
                    row = _corrupt(row, rng, day)
                if "device_id" in columns:
                    row["device_id"] = f"ETM-{depot}-{rng.randint(1, 30):02d}"
                if breaking:
                    row["fare_gbp"] = f"{int(row.pop('fare_pence')) / 100:.2f}"
                rows.append(row)

            fare_col = "fare_gbp" if breaking else "fare_pence"
            control = {
                "file": f"{depot}_{stamp}.csv",
                "row_count": len(rows),
                "fare_total": round(sum(float(r[fare_col] or 0) for r in rows), 2),
            }
            if (depot, day_no) == sc.truncated_file:
                rows = rows[: len(rows) - 37]  # transfer cut off; control file still claims the full count
            path = out / "landing" / depot / f"{depot}_{stamp}.csv"
            _write_csv(path, columns, rows)
            path.with_suffix(".ctl.json").write_text(json.dumps(control, indent=2) + "\n", encoding="utf-8")
            if (depot, day_no) == sc.duplicate_resend:
                resend = path.with_name(f"{depot}_{stamp}_resend.csv")
                shutil.copyfile(path, resend)
                shutil.copyfile(path.with_suffix(".ctl.json"), resend.with_suffix(".ctl.json"))
    return out
