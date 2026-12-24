"""Request bodies. Everything a visitor or volunteer can send is checked here first."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .catalogue import BY_ID

Text = Annotated[str, StringConstraints(strip_whitespace=True)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BookingIn(Strict):
    session: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    item: str
    part: str
    start: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    name: Text = Field(min_length=1, max_length=40)
    note: Text = Field(default="", max_length=280)

    @model_validator(mode="after")
    def known_part(self) -> BookingIn:
        item = BY_ID.get(self.item)
        if item is None:
            raise ValueError("we don't have a page for that item")
        if item.part(self.part) is None:
            raise ValueError(f"{item.a_name} has no part called {self.part}")
        return self


class OutcomeIn(Strict):
    outcome: Literal["fixed", "advice", "beyond"]
    note: Text = Field(min_length=8, max_length=280)
