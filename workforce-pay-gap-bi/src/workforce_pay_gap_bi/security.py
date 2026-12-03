"""Row-level security: who may see which part of the organisation, and whether they may
see pay. Scope is expressed as organisation units; a unit grants its whole subtree through
the materialised org_path (a prefix match), so moving a team moves its access with it."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import duckdb

Role = Literal["executive", "hr_business_partner", "line_manager"]


class AccessDenied(PermissionError):
    pass


@dataclass(frozen=True)
class User:
    user_id: str
    name: str
    role: Role
    units: tuple[str, ...] = ()
    can_see_pay: bool = False


USERS: dict[str, User] = {
    "exec.ceo": User("exec.ceo", "Group Chief Executive", "executive", ("U000",), True),
    "hrbp.frontline": User(
        "hrbp.frontline",
        "HR Business Partner, frontline",
        "hr_business_partner",
        ("U001", "U036"),
        True,
    ),
    "hrbp.support": User(
        "hrbp.support",
        "HR Business Partner, support functions",
        "hr_business_partner",
        ("U043", "U055"),
        True,
    ),
    "mgr.calder-park": User(
        "mgr.calder-park",
        "Site manager, Calder Park DC",
        "line_manager",
        ("U022",),
        False,
    ),
}


def scope_paths(con: duckdb.DuckDBPyConnection, user: User) -> list[str]:
    if not user.units:
        raise AccessDenied(f"{user.user_id} has no organisation scope")
    placeholders = ", ".join("?" for _ in user.units)
    rows = con.execute(
        f"SELECT org_path FROM dim_org WHERE unit_id IN ({placeholders})", list(user.units)
    ).fetchall()
    if len(rows) != len(set(user.units)):
        raise AccessDenied(f"{user.user_id} refers to an organisation unit that does not exist")
    return sorted(r[0] for r in rows)


def predicate(paths: list[str], column: str = "org_path") -> tuple[str, list[str]]:
    """A parameterised filter; paths never enter the SQL text."""
    clause = " OR ".join(f"starts_with({column}, ?)" for _ in paths)
    return f"({clause})", list(paths)


def describe_scope(con: duckdb.DuckDBPyConnection, user: User) -> list[str]:
    placeholders = ", ".join("?" for _ in user.units)
    return [
        r[0]
        for r in con.execute(
            f"SELECT name FROM dim_org WHERE unit_id IN ({placeholders}) ORDER BY name",
            list(user.units),
        ).fetchall()
    ]
