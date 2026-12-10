"""Request bodies. Pydantic rejects anything malformed before it reaches the services."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Slug = Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=60)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoanIn(Strict):
    varieties: list[Slug] = Field(min_length=1, max_length=12)

    @field_validator("varieties")
    @classmethod
    def one_packet_each(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("one packet of each variety, please")
        return value


class ReturnIn(Strict):
    variety: Slug
    packets: int = Field(ge=1, le=40)
    plants: int = Field(ge=1, le=500, description="how many plants the seed was saved from")
    nearest_m: int | None = Field(default=None, ge=0, le=5000)
    protected: bool = False
    note: str = Field(default="", max_length=280)


class ReviewIn(Strict):
    decision: Literal["shelve", "reject"]


class GerminationIn(Strict):
    sown: int = Field(ge=10, le=400)
    sprouted: int = Field(ge=0, le=400)

    @field_validator("sprouted")
    @classmethod
    def not_more_than_sown(cls, value: int, info) -> int:
        if "sown" in info.data and value > info.data["sown"]:
            raise ValueError("more seeds sprouted than were sown")
        return value
