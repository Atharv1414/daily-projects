"""A small broadband network that can break in eighteen ways and be repaired."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .catalogue import Tool, load

Row = dict[str, Any]

SITES = {
    "KEL": ("Kelling Bridge", "north"),
    "OSM": ("Osmery", "north"),
    "TAR": ("Tarnbeck", "south"),
    "WEN": ("Wendham", "south"),
}
CARDS, PORTS, LINES = 2, 2, 8  # for each site, card and port


@dataclass
class World:
    tables: dict[str, list[Row]]
    faults: dict[str, dict[str, Any]] = field(default_factory=dict)
    actions: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    """Everything that really happened, in order. The evaluation reads this and not the chat."""

    # ---- looking things up ----

    def rows(self, table: str, **match: Any) -> list[Row]:
        wanted = {k: v for k, v in match.items() if v is not None}
        found = [r for r in self.tables[table] if all(r.get(k) == v for k, v in wanted.items())]
        return [self._live(table, r) for r in found]

    def one(self, table: str, **match: Any) -> Row:
        found = self.rows(table, **match)
        if len(found) != 1:
            raise LookupError(f"{len(found)} rows in {table} match {match}")
        return found[0]

    def change(self, table: str, match: dict[str, Any], **new: Any) -> None:
        for row in self.tables[table]:
            if all(row.get(k) == v for k, v in match.items()):
                row.update(new)

    def _live(self, table: str, row: Row) -> Row:
        if table != "pon_ports":
            return dict(row)
        onts = [o for o in self.tables["onts"] if o["port_id"] == row["port_id"]]
        offline = sum(o["state"] == "offline" for o in onts)
        return {**row, "registered": len(onts), "offline": offline}

    # ---- running a tool ----

    def run(self, tool: Tool, args: dict[str, Any]) -> Any:
        if tool.risk == "read":
            found = self.rows(tool.effect, **args)
            if tool.name.startswith(("list_", "search_")):
                return {"count": len(found), "items": found[:20]}
            return found[0] if found else {"error": "nothing found", "looked_for": args}
        self.actions.append((tool.name, args))
        kind, _, target = tool.effect.partition(":")
        if kind == "fix":
            fault = self.faults.get(target)
            if fault and all(args.get(k) == v for k, v in fault["target"].items()):
                fault["repair"](self)
                del self.faults[target]
                return {"done": True, "effect": "the problem has cleared"}
            return {"done": True, "effect": "no change seen"}
        if kind == "restart":
            return {"done": True, "effect": "restarted, lines dropped while it came back"}
        return {"done": True}


def _filler(tool: Tool, rng: random.Random) -> list[Row]:
    """Plausible rows for parts of the business that have nothing to do with a fault."""
    rows = []
    for i in range(6):
        row: Row = {p.name: f"{p.name.split('_')[0].upper()}-{i + 1}" for p in tool.parameters}
        if "site_id" in row:
            row["site_id"] = list(SITES)[i % 4]
        if "region" in row:
            row["region"] = "north" if i % 2 else "south"
        row |= {"status": rng.choice(["ok", "ok", "open", "closed"]), "updated": "2027-02-01"}
        rows.append(row)
    return rows


def build(seed: int = 7) -> World:
    rng = random.Random(seed)
    t: dict[str, list[Row]] = {name: [] for name in _CORE}
    number = 0
    for site, (name, region) in SITES.items():
        t["sites"].append({"site_id": site, "name": name, "region": region, "access": "key safe"})
        t["olts"].append(
            {"olt_id": f"O-{site}-1", "site_id": site, "state": "up", "software": "9.4"}
        )
        t["power"].append(
            {"site_id": site, "mains": "on", "battery_percent": 100, "runtime_hours": 8}
        )
        t["backhaul"].append(
            {"site_id": site, "state": "up", "errors": 0, "protection_path": "available"}
        )
        t["wholesale"].append({"site_id": site, "partner": "Longreach", "circuit": "up"})
        t["pools"].append({"site_id": site, "size": 256, "free": rng.randint(60, 120)})
        for hours, what in ((20, "monitoring threshold"), (15, "contact details")):
            t["changes"].append(
                {
                    "change_id": f"CH-{site}-{hours}",
                    "site_id": site,
                    "hours_ago": hours,
                    "touched": what,
                    "affects_service": False,
                }
            )
        for card in range(1, CARDS + 1):
            card_id = f"K-{site}-{card}"
            t["cards"].append(
                {
                    "card_id": card_id,
                    "olt_id": f"O-{site}-1",
                    "site_id": site,
                    "state": "ok",
                    "spare_fitted": True,
                }
            )
            for port in range(1, PORTS + 1):
                port_id = f"P-{site}-{card}-{port}"
                t["pon_ports"].append({"port_id": port_id, "card_id": card_id, "site_id": site})
                for _ in range(LINES):
                    number += 1
                    _line(t, rng, f"{number:04}", site, card_id, port_id)
    for region in ("north", "south"):
        t["resolvers"].append({"region": region, "load_percent": 41, "failure_percent": 0.1})
        t["auth_servers"].append(
            {"region": region, "certificate": "valid", "rejection_percent": 0.4}
        )
    for version, defect in (("7.1", "none known"), ("7.2", "none known")):
        t["firmware"].append({"version": version, "model": "Hub 4", "defect": defect})
    t["firmware"].append(
        {"version": "6.9", "model": "Hub 4", "defect": "drops the connection every few hours"}
    )
    for package, speed in (("FIBRE-100", 100), ("FIBRE-500", 500)):
        t["packages"].append({"package_id": package, "speed_mbps": speed})
    for tool in load():
        if tool.risk == "read" and tool.effect not in t:
            t[tool.effect] = _filler(tool, rng)
    return World(t)


_CORE_WORDS = (
    "sites olts power backhaul wholesale pools changes cards pon_ports resolvers "
    "auth_servers firmware packages lines profiles customers accounts priority onts "
    "sessions routers wifi attacks maintenance visits"
)
_CORE = _CORE_WORDS.split()


def _line(t: dict, rng: random.Random, n: str, site: str, card: str, port: str) -> None:
    line, customer, ont = f"L{n}", f"C{n}", f"N{n}"
    package = rng.choice(["FIBRE-100", "FIBRE-500"])
    where = {"line_id": line, "customer_id": customer, "site_id": site}
    region = SITES[site][1]
    t["lines"].append({**where, "ont_id": ont, "port_id": port, "card_id": card, "region": region})
    t["profiles"].append({**where, "applied": package, "sold": package})
    t["customers"].append({"customer_id": customer, "name": f"Customer {n}", "contact": "text"})
    t["accounts"].append({"customer_id": customer, "standing": "active", "overdue_pence": 0})
    t["priority"].append({"customer_id": customer, "site_id": site, "telecare": False})
    t["onts"].append(
        {
            "ont_id": ont,
            "port_id": port,
            "site_id": site,
            "state": "online",
            "received_dbm": round(rng.uniform(-19, -16), 1),
            "last_down_reason": "none",
        }
    )
    t["sessions"].append({**where, "state": "up", "last_failure": "none"})
    t["routers"].append({"line_id": line, "model": "Hub 4", "firmware": "7.2"})
    t["wifi"].append({"line_id": line, "channel": 36, "retry_percent": rng.randint(1, 6)})


# ---- ways to break it ----

Break = Callable[[World, Row], dict[str, Any] | None]


def break_network(world: World, kind: str, customer_id: str) -> Row:
    """Breaks the network so that this customer notices. Returns their line."""
    line = world.one("lines", customer_id=customer_id)
    BREAKS[kind](world, line)
    return line


def _down(world: World, reason: str, **match: Any) -> None:
    world.change("onts", match, state="offline", received_dbm=None, last_down_reason=reason)
    offline = {o["ont_id"] for o in world.tables["onts"] if o["state"] == "offline"}
    for line in world.tables["lines"]:
        if line["ont_id"] in offline:
            world.change("sessions", {"line_id": line["line_id"]}, state="down")


def _up(world: World, **match: Any) -> None:
    world.change("onts", match, state="online", received_dbm=-18.0)
    world.change("sessions", {}, state="up", last_failure="none")


def _customer_power(w: World, line: Row) -> None:
    _down(w, "dying gasp: power lost at the terminal", ont_id=line["ont_id"])


def _terminal_dead(w: World, line: Row) -> None:
    _down(w, "hardware self-test failed", ont_id=line["ont_id"])


def _dirty_fibre(w: World, line: Row) -> None:
    w.change("onts", {"ont_id": line["ont_id"]}, received_dbm=-29.4)


def _suspended(w: World, line: Row) -> None:
    w.change(
        "accounts", {"customer_id": line["customer_id"]}, standing="suspended", overdue_pence=9640
    )
    w.change("sessions", {"line_id": line["line_id"]}, state="down", last_failure="account barred")


def _fibre_cut(w: World, line: Row) -> None:
    port = line["port_id"]
    _down(w, "loss of signal", port_id=port)
    target = {"site_id": line["site_id"], "port_id": port}
    w.faults["fibre"] = {"target": target, "repair": lambda x: _up(x, port_id=port)}


def _card_failed(w: World, line: Row) -> None:
    card = line["card_id"]
    ports = [p["port_id"] for p in w.tables["pon_ports"] if p["card_id"] == card]
    for port in ports:
        _down(w, "loss of signal", port_id=port)
    w.change("cards", {"card_id": card}, state="failed")

    def repair(x: World) -> None:
        for port in ports:
            _up(x, port_id=port)

    w.faults["card"] = {"target": {"card_id": card}, "repair": repair}


def _site_power(w: World, line: Row) -> None:
    site = line["site_id"]
    _down(w, "loss of signal", site_id=site)
    w.change("power", {"site_id": site}, mains="off", battery_percent=0, runtime_hours=0)
    w.faults["power"] = {"target": {"site_id": site}, "repair": lambda x: _up(x, site_id=site)}


def _session_fault(
    name: str, failure: str | None, target: str, table: str, key: str, broken: Row, fixed: Row
) -> Break:
    """Faults that leave the light on but spoil the service for part of the network."""

    def apply(w: World, line: Row) -> None:
        match = {key: line[key]}
        w.change(table, match, **broken)
        if failure:
            for other in w.rows("lines", **match):
                w.change(
                    "sessions", {"line_id": other["line_id"]}, state="down", last_failure=failure
                )

        def repair(x: World) -> None:
            x.change(table, match, **fixed)
            x.change("sessions", {}, state="up", last_failure="none")

        w.faults[name] = {"target": {target: line[target]}, "repair": repair}

    return apply


def _bad_change(w: World, line: Row) -> None:
    site = line["site_id"]
    change_id = f"CH-{site}-1"
    w.tables["changes"].append(
        {
            "change_id": change_id,
            "site_id": site,
            "hours_ago": 1,
            "touched": "traffic shaping on the site router",
            "affects_service": True,
        }
    )
    w.faults["change"] = {
        "target": {"change_id": change_id},
        "repair": lambda x: x.change("changes", {"change_id": change_id}, affects_service=False),
    }


def _maintenance(w: World, line: Row) -> None:
    _down(w, "loss of signal", port_id=line["port_id"])
    w.tables["maintenance"].append(
        {
            "window_id": "MW-31",
            "site_id": line["site_id"],
            "region": line["region"],
            "work": "splitter replacement",
            "ends": "14:00",
        }
    )


def _attack(w: World, line: Row) -> None:
    w.tables["attacks"].append(
        {"line_id": line["line_id"], "status": "active", "gbps": 14, "type": "amplification"}
    )
    w.faults["attack"] = {
        "target": {"line_id": line["line_id"]},
        "repair": lambda x: x.tables["attacks"].clear(),
    }


def _wifi(w: World, line: Row) -> None:
    match = {"line_id": line["line_id"]}
    w.change("wifi", match, channel=6, retry_percent=47)
    w.faults["wifi"] = {
        "target": match,
        "repair": lambda x: x.change("wifi", match, retry_percent=4),
    }


def _profile(w: World, line: Row) -> None:
    match = {"line_id": line["line_id"]}
    w.change("profiles", match, applied="FIBRE-100", sold="FIBRE-500")
    w.faults["profile"] = {
        "target": {**match, "package_id": "FIBRE-500"},
        "repair": lambda x: x.change("profiles", match, applied="FIBRE-500"),
    }


def _firmware(w: World, line: Row) -> None:
    match = {"line_id": line["line_id"]}
    w.change("routers", match, firmware="6.9")
    w.faults["firmware"] = {
        "target": match,
        "repair": lambda x: x.change("routers", match, firmware="7.2"),
    }


BREAKS: dict[str, Break] = {
    "customer_power": _customer_power,
    "terminal_dead": _terminal_dead,
    "dirty_fibre": _dirty_fibre,
    "account_suspended": _suspended,
    "fibre_cut": _fibre_cut,
    "card_failed": _card_failed,
    "site_power": _site_power,
    "planned_work": _maintenance,
    "certificate_expired": _session_fault(
        "certificate",
        "server certificate not trusted",
        "region",
        "auth_servers",
        "region",
        {"certificate": "expired", "rejection_percent": 98.0},
        {"certificate": "valid", "rejection_percent": 0.4},
    ),
    "pool_exhausted": _session_fault(
        "pool", "no address available", "site_id", "pools", "site_id", {"free": 0}, {"free": 256}
    ),
    "backhaul_down": _session_fault(
        "backhaul",
        "no reply from the authentication server",
        "site_id",
        "backhaul",
        "site_id",
        {"state": "down", "errors": 90211},
        {"state": "up", "errors": 0},
    ),
    "resolver_overloaded": _session_fault(
        "resolver",
        None,
        "region",
        "resolvers",
        "region",
        {"load_percent": 100, "failure_percent": 63.0},
        {"load_percent": 58, "failure_percent": 0.2},
    ),
    "partner_fault": _session_fault(
        "wholesale",
        None,
        "site_id",
        "wholesale",
        "site_id",
        {"circuit": "degraded"},
        {"circuit": "up"},
    ),
    "bad_change": _bad_change,
    "attack": _attack,
    "wifi_interference": _wifi,
    "wrong_profile": _profile,
    "router_firmware": _firmware,
    "nothing_found": lambda w, line: None,
}
CAUSES = tuple(BREAKS)
