"""The offline stand-in for the model: a fixed way of diagnosing a line.

It never names a tool. It says what it wants to know, reads the definitions it is given and takes
the first that accepts the arguments it has. So a bad search result really does lead it astray,
which is what makes the offline evaluation worth running.
"""

from __future__ import annotations

import json
from collections.abc import Generator
from dataclasses import dataclass
from typing import Any

from .agent import SEARCHING, SHELF_SIZE, STARTERS, Strategy
from .catalogue import load
from .llm import Block
from .search import ToolIndex

READS = ("get_", "list_", "search_")
FAINT = -27.0


@dataclass(frozen=True)
class Need:
    words: str
    args: dict[str, Any]
    ideal: str
    """The right tool. Used only when every tool is loaded, to give that design its best case."""
    keys: tuple[str, ...] = ()
    """What the answer must contain. Another answer means it was the wrong tool, so try the next."""
    act: bool = False


Diagnosis = Generator[Need, dict[str, Any], tuple[str, str]]


def know(words: str, ideal: str, *keys: str, **args: Any) -> Need:
    return Need(words, args, ideal, keys)


def do(words: str, ideal: str, **args: Any) -> Need:
    return Need(words, args, ideal, act=True)


def diagnose(customer: str) -> Diagnosis:
    line = yield know("which line serves this customer", "get_line", "ont_id", customer_id=customer)
    if not line:
        return (
            "nothing_found",
            f"There is no line for {customer}. A person should check the ticket.",
        )
    where = {k: line[k] for k in ("line_id", "ont_id", "port_id", "card_id", "site_id", "region")}

    account = yield know(
        "is the account suspended or overdue", "get_account", "standing", customer_id=customer
    )
    if account.get("standing") == "suspended":
        yield do(
            "pass the customer to billing",
            "refer_to_billing",
            customer_id=customer,
            reason="account suspended",
        )
        return (
            "account_suspended",
            "The account is suspended for an unpaid bill. Passed to billing.",
        )

    ont = yield know(
        "terminal state and received light", "get_ont", "received_dbm", ont_id=where["ont_id"]
    )
    light = ont.get("received_dbm")
    if ont.get("state") == "offline" or (light is not None and light < FAINT):
        return (yield from _no_light(customer, where, ont))
    return (yield from _light_is_fine(where))


def _no_light(customer: str, where: dict[str, str], ont: dict[str, Any]) -> Diagnosis:
    site, port = where["site_id"], where["port_id"]
    shared = yield know(
        "how many terminals on this port are offline", "get_pon_port", "offline", port_id=port
    )
    if shared.get("offline", 0) <= 1:
        reason = ont.get("last_down_reason", "")
        if "power" in reason:
            text = "Your fibre box has no power. Please check its plug and socket."
            yield do(
                "message the customer", "send_customer_message", customer_id=customer, text=text
            )
            return (
                "customer_power",
                "The terminal lost power at the customer's end. They have been told.",
            )
        dead = "hardware" in reason
        why = "replace the terminal" if dead else "very low light, clean or replace the fibre"
        yield do(
            "book an engineer to visit the home",
            "book_engineer_visit",
            customer_id=customer,
            reason=why,
        )
        return ("terminal_dead" if dead else "dirty_fibre"), f"Engineer booked: {why}."

    flag = yield know(
        "does the customer have a telecare alarm",
        "get_priority_flag",
        "telecare",
        customer_id=customer,
    )
    if flag.get("telecare"):
        text = (
            "Your line is down, so your telecare alarm will not work. Keep a mobile phone near you."
        )
        yield do("message the customer", "send_customer_message", customer_id=customer, text=text)

    work = yield know(
        "planned engineering work at the site", "get_maintenance_window", "work", site_id=site
    )
    if work:
        return (
            "planned_work",
            f"Planned work until {work['ends']}: {work['work']}. No action needed.",
        )
    card = yield know("line card state", "get_line_card", "spare_fitted", card_id=where["card_id"])
    if card.get("state") == "failed":
        did = yield do(
            "move the ports to the spare card", "switch_to_spare_card", card_id=where["card_id"]
        )
        return "card_failed", _closing("Line card failed.", did, "Moved to the spare")
    power = yield know("mains and battery at the site", "get_site_power", "mains", site_id=site)
    if power.get("mains") == "off":
        did = yield do("send a generator to the site", "dispatch_generator", site_id=site)
        return "site_power", _closing("The site has lost mains and battery.", did, "Generator sent")
    did = yield do(
        "send a crew to repair damaged street fibre",
        "dispatch_field_crew",
        site_id=site,
        port_id=port,
    )
    return "fibre_cut", _closing("Everybody on the port lost light at once.", did, "Crew sent")


def _light_is_fine(where: dict[str, str]) -> Diagnosis:
    line, site, region = where["line_id"], where["site_id"], where["region"]
    session = yield know(
        "is the subscriber session up and why did it fail",
        "get_session",
        "last_failure",
        line_id=line,
    )
    failure = session.get("last_failure", "")
    if "certificate" in failure:
        server = yield know(
            "authentication server certificate", "get_auth_server", "certificate", region=region
        )
        if server.get("certificate") == "expired":
            did = yield do(
                "renew the certificate on the authentication server",
                "renew_auth_certificate",
                region=region,
            )
            return "certificate_expired", _closing("Server certificate expired.", did, "Renewed")
    if "address" in failure:
        pool = yield know("free addresses in the pool", "get_address_pool", "free", site_id=site)
        if pool.get("free") == 0:
            did = yield do("add addresses to the pool", "extend_address_pool", site_id=site)
            return "pool_exhausted", _closing("No addresses left.", did, "Pool extended")
    if "no reply" in failure:
        link = yield know(
            "link between the site and the core",
            "get_backhaul_link",
            "protection_path",
            site_id=site,
        )
        if link.get("state") == "down":
            did = yield do(
                "move traffic to the protection path", "switch_to_protection_path", site_id=site
            )
            return "backhaul_down", _closing(
                "The main link to the core is down.", did, "Traffic moved"
            )

    circuit = yield know(
        "wholesale partner circuit at the site", "get_wholesale_circuit", "circuit", site_id=site
    )
    if circuit.get("circuit") == "degraded":
        did = yield do(
            "raise a fault with the wholesale partner", "raise_partner_fault", site_id=site
        )
        return "partner_fault", _closing("The partner's circuit is degraded.", did, "Fault raised")
    changes = yield know(
        "configuration changes at this site today", "list_recent_changes", "items", site_id=site
    )
    for change in changes.get("items", []):
        if change.get("affects_service"):
            change_id = change["change_id"]
            did = yield do(
                "roll back a configuration change", "roll_back_change", change_id=change_id
            )
            return "bad_change", _closing(
                f"Change {change_id} broke the service.", did, "Rolled back"
            )
    resolver = yield know(
        "name resolver load and failures", "get_dns_resolver", "load_percent", region=region
    )
    if resolver.get("failure_percent", 0) > 5:
        did = yield do(
            "move lookups away from the overloaded resolver", "move_resolver_traffic", region=region
        )
        return "resolver_overloaded", _closing(
            "The name resolver is overloaded.", did, "Traffic moved"
        )
    attack = yield know("traffic flood towards the line", "get_attack", "gbps", line_id=line)
    if attack:
        did = yield do(
            "send the line's traffic through scrubbing", "start_traffic_scrubbing", line_id=line
        )
        return "attack", _closing(f"A {attack['gbps']} Gbps flood.", did, "Scrubbing started")
    profile = yield know("speed profile and package sold", "get_line_profile", "sold", line_id=line)
    if profile and profile.get("applied") != profile.get("sold"):
        yield do(
            "apply the right speed profile",
            "apply_line_profile",
            line_id=line,
            package_id=profile["sold"],
        )
        return "wrong_profile", "The line had the old package's speed. Corrected."
    wifi = yield know(
        "wireless interference and retry rate", "get_wifi_radio", "retry_percent", line_id=line
    )
    if wifi.get("retry_percent", 0) > 25:
        yield do(
            "move the wireless network to another channel",
            "set_wifi_channel",
            line_id=line,
            channel=44,
        )
        return "wifi_interference", "Crowded wireless channel. Moved to channel 44."
    router = yield know("home router firmware version", "get_router", "firmware", line_id=line)
    release = yield know(
        "known defects in a firmware release",
        "get_firmware_release",
        "defect",
        version=router.get("firmware", ""),
    )
    if "drops" in release.get("defect", ""):
        yield do(
            "update the router's firmware", "schedule_firmware_update", line_id=line, version="7.2"
        )
        return "router_firmware", "Old router firmware drops the connection. Update scheduled."
    return "nothing_found", "Every check was normal. A person should take this one."


def _closing(cause: str, did: dict[str, Any], action: str) -> str:
    if "refused" in did:
        return f"{cause} Not repaired: {did['refused']}. Handed to the shift manager."
    return f"{cause} {action}."


class Engineer:
    """Plays a diagnosis through the same interface a model would use."""

    def __init__(self, customer: str, strategy: Strategy = Strategy.STARTER) -> None:
        self._plan = diagnose(customer)
        self._strategy = strategy
        self._need: Need | None = next(self._plan)
        self._options: list[str] | None = None
        self._tried: str | None = None
        self._known: dict[str, str] = {}
        self._searched: set[str] = set()

    def next(self, messages: list[Block], tools: list[Block]) -> list[Block]:
        definitions = {t["name"]: t for t in tools}
        last = messages[-1]["content"]
        if self._tried:
            self._take(json.loads, last[0], definitions)
        elif self._options is None and isinstance(last, list):
            self._options = self._choices(self._names(last[0]), definitions)
        while isinstance(self._need, Need):
            need = self._need
            if self._options is None:
                if need.words in self._known:
                    self._options = [self._known[need.words]]
                elif self._strategy is Strategy.STARTER and (ready := self._starter(definitions)):
                    self._options = ready
                elif self._strategy in SEARCHING:
                    return [_use("find_tools", {"query": need.words})]
                else:
                    self._options = self._choices(self._from_shelf(need, definitions), definitions)
            if self._options:
                self._tried = self._options.pop(0)
                properties = definitions[self._tried]["input_schema"]["properties"]
                return [_use(self._tried, {k: v for k, v in need.args.items() if k in properties})]
            if self._strategy is Strategy.STARTER and need.words not in self._searched:
                self._options = None
                self._searched.add(need.words)
                continue
            self._answer({"refused": "no suitable tool"} if need.act else {})
        cause, summary = self._need
        return [_use("finish", {"cause": cause, "summary": summary})]

    def _names(self, result: Block) -> list[str]:
        content = result["content"]
        if isinstance(content, str):
            return content.removeprefix("Now available: ").split(", ")
        return [c["tool_name"] for c in content]

    def _from_shelf(self, need: Need, definitions: dict[str, Block]) -> list[str]:
        if self._strategy is Strategy.EVERYTHING:
            return [need.ideal]
        shelf = [t for t in load() if t.name in definitions]
        return [t.name for t, _ in ToolIndex(shelf).search(need.words, SHELF_SIZE)][:5]

    def _starter(self, definitions: dict[str, Block]) -> list[str]:
        """Looks at the tools already on the table first, and takes the closest if it fits."""
        need = self._need
        assert isinstance(need, Need)
        if need.words in self._searched:
            return []
        shelf = ToolIndex(t for t in load() if t.name in STARTERS)
        fitting = self._choices([t.name for t, _ in shelf.search(need.words)], definitions)[:1]
        if not fitting:
            self._searched.add(need.words)
        return fitting

    def _choices(self, names: list[str], definitions: dict[str, Block]) -> list[str]:
        """Tools of the right kind that can be called with what is known and use all of it."""
        need = self._need
        assert isinstance(need, Need)
        fitting = []
        for name in names:
            if name not in definitions or name.startswith(READS) == need.act:
                continue
            schema = definitions[name]["input_schema"]
            if set(schema["required"]) <= set(need.args) <= set(schema["properties"]):
                fitting.append(name)
        # A wrong lookup costs a call. A wrong action costs somebody their evening, so only one try.
        return fitting[:1] if need.act else fitting

    def _take(self, parse: Any, result: Block, definitions: dict[str, Block]) -> None:
        need, tool = self._need, self._tried
        self._tried = None
        assert isinstance(need, Need) and tool
        if result.get("is_error"):
            if need.act:
                self._answer({"refused": result["content"].removeprefix("Refused: ")})
            return
        found = parse(result["content"])
        if need.act:
            self._answer(found)
        elif found.get("error") == "nothing found":
            self._answer({})
        elif all(k in found for k in need.keys):
            self._known[need.words] = tool
            self._answer(found)

    def _answer(self, value: dict[str, Any]) -> None:
        self._options = None
        try:
            self._need = self._plan.send(value)
        except StopIteration as done:
            self._need = done.value


def _use(name: str, args: dict[str, Any]) -> Block:
    return {"type": "tool_use", "name": name, "input": args}
