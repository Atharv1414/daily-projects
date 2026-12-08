"""Builds the reference seeds (airports, aircraft, lines of flying) for the fictional airline.

Block times come from great-circle distance, so the timetable is internally consistent:
every line starts and ends at its base and every scheduled turn is at least the minimum turn
for the aircraft type. Run once; the CSVs it writes are committed under seeds/.

    python3 scripts/build_seeds.py
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

SEEDS = Path(__file__).resolve().parent.parent / "seeds"

# iata, name, region, lat, lon, fog_prone (0-1), atc_constrained (0-1), exposed (0-1, wind)
AIRPORTS = [
    ("EDI", "Edinburgh", "Scotland", 55.950, -3.373, 0.5, 0.4, 0.4),
    ("GLA", "Glasgow", "Scotland", 55.872, -4.433, 0.4, 0.3, 0.4),
    ("ABZ", "Aberdeen", "Scotland", 57.202, -2.198, 0.7, 0.2, 0.5),
    ("INV", "Inverness", "Scotland", 57.542, -4.048, 0.5, 0.1, 0.5),
    ("KOI", "Kirkwall", "Scotland", 58.958, -2.905, 0.6, 0.0, 0.9),
    ("LSI", "Sumburgh", "Scotland", 59.879, -1.296, 0.8, 0.0, 1.0),
    ("SYY", "Stornoway", "Scotland", 58.216, -6.331, 0.5, 0.0, 0.9),
    ("MAN", "Manchester", "England", 53.354, -2.275, 0.4, 0.9, 0.3),
    ("BHX", "Birmingham", "England", 52.454, -1.748, 0.4, 0.6, 0.2),
    ("SOU", "Southampton", "England", 50.950, -1.357, 0.3, 0.3, 0.3),
    ("EXE", "Exeter", "England", 50.734, -3.414, 0.5, 0.1, 0.4),
    ("NQY", "Newquay", "England", 50.441, -4.995, 0.8, 0.0, 0.7),
    ("NCL", "Newcastle", "England", 55.038, -1.692, 0.4, 0.3, 0.4),
    ("LCY", "London City", "England", 51.505, 0.055, 0.3, 1.0, 0.2),
    ("CWL", "Cardiff", "Wales", 51.397, -3.343, 0.5, 0.1, 0.5),
    ("BHD", "Belfast City", "Northern Ireland", 54.618, -5.873, 0.4, 0.2, 0.5),
    ("IOM", "Isle of Man", "Crown Dependencies", 54.083, -4.624, 0.7, 0.0, 0.8),
    ("JER", "Jersey", "Crown Dependencies", 49.208, -2.196, 0.8, 0.1, 0.6),
    ("GCI", "Guernsey", "Crown Dependencies", 49.435, -2.602, 0.9, 0.0, 0.6),
    ("DUB", "Dublin", "Ireland", 53.421, -6.270, 0.3, 0.7, 0.4),
]

# tail, type, seats, base, in service from
AIRCRAFT = [
    ("G-CLAA", "ATR 72-600", 70, "EDI"), ("G-CLAB", "ATR 72-600", 70, "EDI"),
    ("G-CLAC", "ATR 72-600", 70, "EDI"), ("G-CLEA", "E195", 118, "EDI"),
    ("G-CLEB", "E195", 118, "EDI"),
    ("G-CLAD", "ATR 72-600", 70, "GLA"), ("G-CLAE", "ATR 72-600", 70, "GLA"),
    ("G-CLAF", "ATR 72-600", 70, "GLA"), ("G-CLQA", "Dash 8-400", 78, "GLA"),
    ("G-CLQB", "Dash 8-400", 78, "GLA"),
    ("G-CLAG", "ATR 72-600", 70, "ABZ"), ("G-CLAH", "ATR 72-600", 70, "ABZ"),
    ("G-CLQC", "Dash 8-400", 78, "ABZ"), ("G-CLQD", "Dash 8-400", 78, "ABZ"),
    ("G-CLEC", "E195", 118, "MAN"), ("G-CLED", "E195", 118, "MAN"),
    ("G-CLQE", "Dash 8-400", 78, "MAN"), ("G-CLQF", "Dash 8-400", 78, "MAN"),
    ("G-CLQG", "Dash 8-400", 78, "BHD"), ("G-CLQH", "Dash 8-400", 78, "BHD"),
    ("G-CLEE", "E195", 118, "BHD"), ("G-CLQJ", "Dash 8-400", 78, "BHD"),
    ("G-CLAJ", "ATR 72-600", 70, "INV"), ("G-CLAK", "ATR 72-600", 70, "INV"),
    ("G-CLEF", "E195", 118, "BHD"), ("G-CLQK", "Dash 8-400", 78, "GLA"),
    ("G-CLQL", "Dash 8-400", 78, "ABZ"), ("G-CLQM", "Dash 8-400", 78, "MAN"),
]

# Base reassignments (slowly changing dimension history): tail, effective date, new base.
BASE_MOVES = [
    ("G-CLAF", "2026-05-18", "INV"),  # summer island flying from Inverness
    ("G-CLAF", "2026-09-28", "GLA"),
    ("G-CLAK", "2026-01-05", "EDI"),  # winter cover in Edinburgh
    ("G-CLAK", "2026-03-30", "INV"),
]

# line id, base, aircraft type, first departure (local), scheduled turns (minutes), route
LINES = [
    (1, "EDI", "ATR 72-600", "06:30", [30, 35, 30], ["EDI", "KOI", "EDI", "LSI", "EDI"]),
    (2, "EDI", "E195", "06:50", [40, 35, 40], ["EDI", "SOU", "EDI", "BHD", "EDI"]),
    (3, "EDI", "ATR 72-600", "06:40", [30, 45, 30], ["EDI", "BHX", "EDI", "NCL", "EDI"]),
    (4, "EDI", "E195", "07:15", [35, 45, 35], ["EDI", "LCY", "EDI", "CWL", "EDI"]),
    (5, "GLA", "ATR 72-600", "06:45", [25, 30, 25, 30, 25], ["GLA", "SYY", "GLA", "BHD", "GLA", "SYY", "GLA"]),
    (6, "GLA", "Dash 8-400", "07:00", [30, 40, 30], ["GLA", "KOI", "GLA", "SOU", "GLA"]),
    (7, "GLA", "Dash 8-400", "06:50", [35, 40, 30], ["GLA", "EXE", "GLA", "IOM", "GLA"]),
    (8, "GLA", "ATR 72-600", "07:20", [30, 35, 30], ["GLA", "LSI", "GLA", "DUB", "GLA"]),
    (9, "ABZ", "ATR 72-600", "06:30", [25, 30, 25, 35, 30], ["ABZ", "LSI", "ABZ", "KOI", "ABZ", "MAN", "ABZ"]),
    (10, "ABZ", "Dash 8-400", "07:00", [30, 40, 30], ["ABZ", "BHX", "ABZ", "BHD", "ABZ"]),
    (11, "ABZ", "Dash 8-400", "06:40", [35, 40, 30], ["ABZ", "MAN", "ABZ", "DUB", "ABZ"]),
    (12, "MAN", "E195", "06:30", [40, 45, 35], ["MAN", "JER", "MAN", "IOM", "MAN"]),
    (13, "MAN", "Dash 8-400", "07:00", [30, 40, 30], ["MAN", "GCI", "MAN", "NQY", "MAN"]),
    (14, "MAN", "Dash 8-400", "06:45", [30, 30, 35, 30, 30], ["MAN", "EDI", "MAN", "BHD", "MAN", "IOM", "MAN"]),
    (15, "BHD", "Dash 8-400", "06:40", [30, 40, 30], ["BHD", "SOU", "BHD", "EXE", "BHD"]),
    (16, "BHD", "E195", "07:00", [40, 45, 35], ["BHD", "LCY", "BHD", "INV", "BHD"]),
    (17, "BHD", "Dash 8-400", "06:50", [25, 35, 30, 30, 25], ["BHD", "MAN", "BHD", "GLA", "BHD", "IOM", "BHD"]),
    (18, "INV", "ATR 72-600", "07:00", [25, 30, 25, 30, 25], ["INV", "KOI", "INV", "SYY", "INV", "LSI", "INV"]),
]

CRUISE_KMH = {"ATR 72-600": 450, "Dash 8-400": 560, "E195": 720}


def great_circle_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def block_minutes(km: float, aircraft_type: str) -> int:
    """Taxi and climb overheads plus cruise, rounded up to 5 minutes like a real timetable."""
    raw = 22 + km / CRUISE_KMH[aircraft_type] * 60 * 1.08
    return int(math.ceil(raw / 5.0) * 5)


def main() -> None:
    coords = {a[0]: (a[3], a[4]) for a in AIRPORTS}
    with open(SEEDS / "airports.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["iata", "airport_name", "region", "lat", "lon", "fog_prone",
                    "atc_constrained", "wind_exposed"])
        w.writerows(AIRPORTS)
    with open(SEEDS / "aircraft.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["tail", "aircraft_type", "seats", "initial_base"])
        w.writerows(AIRCRAFT)
    with open(SEEDS / "aircraft_base_moves.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["tail", "effective_from", "new_base"])
        w.writerows(BASE_MOVES)
    with open(SEEDS / "lines_of_flying.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["line_id", "base", "aircraft_type", "leg_no", "flight_no", "origin",
                    "destination", "sched_dep_local", "block_minutes", "distance_km"])
        for line_id, base, actype, first, morning_turns, morning in LINES:
            # Four-sector patterns are flown twice a day (morning and afternoon waves, with a
            # 50-minute turn at base in between); six-sector patterns once.
            if len(morning) == 5:
                route = morning + morning[1:]
                turns = morning_turns + [50] + morning_turns
            else:
                route, turns = morning, morning_turns
            assert route[0] == base and route[-1] == base, line_id
            assert len(turns) == len(route) - 2, line_id
            h, m = map(int, first.split(":"))
            t = h * 60 + m
            for leg in range(len(route) - 1):
                o, d = route[leg], route[leg + 1]
                km = great_circle_km(coords[o], coords[d])
                block = block_minutes(km, actype)
                flight_no = f"CL{line_id * 100 + leg + 1}"
                w.writerow([line_id, base, actype, leg + 1, flight_no, o, d,
                            f"{t // 60:02d}:{t % 60:02d}", block, round(km)])
                t += block + (turns[leg] if leg < len(turns) else 0)


if __name__ == "__main__":
    main()
