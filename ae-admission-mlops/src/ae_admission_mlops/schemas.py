"""Request schema for scoring one attendance at triage, with input validation."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from .generator import COMPLAINTS

Complaint = Literal[COMPLAINTS]  # type: ignore[valid-type]


class TriageAttendance(BaseModel):
    """What is known about a patient at the end of triage. Extra fields are rejected so that a
    typo cannot silently fall back to an imputed value."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    attendance_id: str = Field(min_length=3, max_length=32)
    arrival_at: datetime
    age: int = Field(ge=0, le=110)
    sex: Literal["F", "M"]
    arrival_mode: Literal["ambulance", "walk_in", "gp_referral", "other"]
    triage_category: int = Field(ge=1, le=5)
    news2: int | None = Field(default=None, ge=0, le=20)
    complaint_group: Complaint
    imd_decile: int | None = Field(default=None, ge=1, le=10)
    prior_attendances_12m: int = Field(default=0, ge=0, le=100)
    care_home: bool = False

    def to_frame(self) -> pd.DataFrame:
        row = self.model_dump()
        row["age"] = float(row["age"])
        row["news2"] = float("nan") if row["news2"] is None else float(row["news2"])
        row["imd_decile"] = float("nan") if row["imd_decile"] is None else float(row["imd_decile"])
        return pd.DataFrame([row])


class RiskResponse(BaseModel):
    attendance_id: str
    model_version: str
    admission_probability: float
    flag_for_bed_team: bool
