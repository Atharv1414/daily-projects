"""Who may see what. Row-level security is a set of predicates added to every query."""

from __future__ import annotations

from dataclasses import dataclass


class AccessError(PermissionError):
    """The user does not exist. Unknown users see nothing, not everything."""


@dataclass(frozen=True)
class User:
    name: str
    title: str
    brands: tuple[str, ...] | None = None  # None: every brand
    products: tuple[str, ...] | None = None

    def predicate(self) -> tuple[str, list]:
        """A SQL condition on the brand and product columns, with bound parameters."""
        parts, values = [], []
        for column, allowed in (("brand", self.brands), ("product", self.products)):
            if allowed is not None:
                parts.append(f"{column} in (select unnest(?::varchar[]))")
                values.append(list(allowed))
        return " and ".join(parts) or "true", values


USERS = {
    u.name: u
    for u in (
        User("cro", "Chief risk officer"),
        User("md.tidewell", "Managing director, Tidewell Direct", brands=("TID",)),
        User("head.cards", "Head of credit cards, all brands", products=("CRD",)),
    )
}


def user_named(name: str) -> User:
    try:
        return USERS[name]
    except KeyError:
        raise AccessError(f"no such user: {name} (known: {', '.join(USERS)})") from None
