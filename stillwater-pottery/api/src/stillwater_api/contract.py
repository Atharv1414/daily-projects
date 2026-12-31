"""The shared rulebook.

``contract/kiln-rules.json`` is the single statement of cone temperatures, ramp
limits, kiln sizes and booking rules. The website reads it to draw and validate
the planner; this API reads the same file to decide what it will accept. Nothing
in either codebase is allowed to hard-code a cone temperature.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from .errors import ContractError


def contract_path() -> Path:
    """Where the rulebook lives: an env override, else the sibling folder."""
    override = os.environ.get("STILLWATER_CONTRACT")
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[3] / "contract" / "kiln-rules.json"


@dataclass(frozen=True)
class Cone:
    cone: str
    temperature_c: float
    use: str


@dataclass(frozen=True)
class Kiln:
    id: str
    name: str
    description: str
    capacity_litres: int
    max_cone: str


@dataclass(frozen=True)
class HeatworkModel:
    apparent_activation_energy_j_per_mol: float
    gas_constant_j_per_mol_k: float
    floor_c: float
    reference_rate_c_per_hour: float
    step_minutes: float


@dataclass(frozen=True)
class Limits:
    quartz_inversion_c: tuple[float, float]
    max_rate_through_inversion_c_per_hour: float
    max_rate_c_per_hour: float
    max_segments: int
    max_hold_minutes: float
    min_soak_minutes_for_glaze: float
    max_peak_c: float


@dataclass(frozen=True)
class BookingRules:
    max_litres_per_member_per_firing: int
    min_litres: int
    max_pieces: int
    member_reference_pattern: str
    idempotency_key_length: tuple[int, int]
    cancellation_hours_before: int


@dataclass(frozen=True)
class Contract:
    version: int
    studio: str
    cones: tuple[Cone, ...]
    kilns: tuple[Kiln, ...]
    heatwork: HeatworkModel
    limits: Limits
    booking: BookingRules
    firing_types: tuple[dict[str, Any], ...]

    def cone(self, name: str) -> Cone:
        for cone in self.cones:
            if cone.cone == name:
                return cone
        raise ContractError(f"no cone named {name!r} in the rulebook")

    def kiln(self, kiln_id: str) -> Kiln:
        for kiln in self.kilns:
            if kiln.id == kiln_id:
                return kiln
        raise ContractError(f"no kiln named {kiln_id!r} in the rulebook")

    def cone_order(self, name: str) -> int:
        """Position in the cone sequence, coolest first."""
        for index, cone in enumerate(self.cones):
            if cone.cone == name:
                return index
        raise ContractError(f"no cone named {name!r} in the rulebook")


def _as_pair(values: Any, field: str) -> tuple[float, float]:
    if not isinstance(values, list) or len(values) != 2:
        raise ContractError(f"{field} must be a pair of numbers")
    return (float(values[0]), float(values[1]))


def load_contract(path: Path | None = None) -> Contract:
    """Reads and checks the rulebook. A malformed rulebook is fatal, not patched."""
    path = path or contract_path()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:  # pragma: no cover - environment specific
        raise ContractError(f"rulebook not found at {path}") from exc
    except json.JSONDecodeError as exc:
        raise ContractError(f"rulebook at {path} is not valid JSON: {exc}") from exc

    if raw.get("version") != 1:
        raise ContractError(f"rulebook version {raw.get('version')!r} is not supported")

    cones = tuple(
        Cone(
            cone=str(item["cone"]),
            temperature_c=float(item["temperature_c"]),
            use=str(item["use"]),
        )
        for item in raw["cones"]
    )
    if not cones:
        raise ContractError("the rulebook lists no cones")
    temperatures = [cone.temperature_c for cone in cones]
    if temperatures != sorted(temperatures):
        raise ContractError("cones must be listed coolest first")

    kilns = tuple(
        Kiln(
            id=str(item["id"]),
            name=str(item["name"]),
            description=str(item["description"]),
            capacity_litres=int(item["capacity_litres"]),
            max_cone=str(item["max_cone"]),
        )
        for item in raw["kilns"]
    )
    cone_names = {cone.cone for cone in cones}
    for kiln in kilns:
        if kiln.max_cone not in cone_names:
            raise ContractError(f"kiln {kiln.id} is rated to unknown cone {kiln.max_cone}")
        if kiln.capacity_litres <= 0:
            raise ContractError(f"kiln {kiln.id} has no capacity")

    heat = raw["heatwork"]
    limits = raw["limits"]
    booking = raw["booking"]
    return Contract(
        version=int(raw["version"]),
        studio=str(raw["studio"]),
        cones=cones,
        kilns=kilns,
        heatwork=HeatworkModel(
            apparent_activation_energy_j_per_mol=float(
                heat["apparent_activation_energy_j_per_mol"]
            ),
            gas_constant_j_per_mol_k=float(heat["gas_constant_j_per_mol_k"]),
            floor_c=float(heat["floor_c"]),
            reference_rate_c_per_hour=float(heat["reference_rate_c_per_hour"]),
            step_minutes=float(heat["step_minutes"]),
        ),
        limits=Limits(
            quartz_inversion_c=_as_pair(limits["quartz_inversion_c"], "quartz_inversion_c"),
            max_rate_through_inversion_c_per_hour=float(
                limits["max_rate_through_inversion_c_per_hour"]
            ),
            max_rate_c_per_hour=float(limits["max_rate_c_per_hour"]),
            max_segments=int(limits["max_segments"]),
            max_hold_minutes=float(limits["max_hold_minutes"]),
            min_soak_minutes_for_glaze=float(limits["min_soak_minutes_for_glaze"]),
            max_peak_c=float(limits["max_peak_c"]),
        ),
        booking=BookingRules(
            max_litres_per_member_per_firing=int(booking["max_litres_per_member_per_firing"]),
            min_litres=int(booking["min_litres"]),
            max_pieces=int(booking["max_pieces"]),
            member_reference_pattern=str(booking["member_reference_pattern"]),
            idempotency_key_length=(
                int(booking["idempotency_key_length"][0]),
                int(booking["idempotency_key_length"][1]),
            ),
            cancellation_hours_before=int(booking["cancellation_hours_before"]),
        ),
        firing_types=tuple(raw["firing_types"]),
    )


@lru_cache(maxsize=4)
def get_contract(path: str | None = None) -> Contract:
    """Cached accessor, so a request does not re-read the file."""
    return load_contract(Path(path) if path else None)
