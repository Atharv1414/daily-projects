"""The heatwork model: what a firing schedule actually does to the clay.

A kiln controller is told a sequence of ramps and holds. Potters do not care about
the peak temperature on its own — a cone is bent by *heatwork*, the combination of
temperature and time, which is why the same cone bends at 1,186 C on a slow ramp and
needs more than 1,200 C on a fast one.

The model here is a single-Arrhenius integral:

    phi = sum over minutes of exp(-Ea / (R * T))      (T in kelvin, above a floor)

with the apparent activation energy fitted so that the rate dependence matches the
Orton self-supporting cone tables: about 30 C between a 15 C/h and a 150 C/h ramp for
midrange cones. Each cone's threshold is then calibrated by integrating the reference
60 C/h ramp up to that cone's published temperature, so by construction the standard
ramp reaches exactly the published cone.

This is a teaching model, not a kiln simulator: it ignores the kiln's thermal mass,
the difference between set point and ware temperature, and anything to do with
atmosphere. The limitations are listed in docs/ARCHITECTURE.md.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache

from .contract import Contract, get_contract
from .errors import ValidationError

START_TEMPERATURE_C = 20.0
KELVIN = 273.15


@dataclass(frozen=True)
class Segment:
    """One line of a kiln programme: climb to `to_c`, then hold."""

    to_c: float
    rate_c_per_hour: float
    hold_minutes: float = 0.0

    def validate(self, contract: Contract, index: int) -> None:
        where = f"segment {index + 1}"
        if self.rate_c_per_hour <= 0:
            raise ValidationError(f"{where}: the ramp rate must be above zero")
        if self.rate_c_per_hour > contract.limits.max_rate_c_per_hour:
            raise ValidationError(
                f"{where}: {self.rate_c_per_hour:.0f} C/h is above the kiln's "
                f"{contract.limits.max_rate_c_per_hour:.0f} C/h limit"
            )
        if self.hold_minutes < 0 or self.hold_minutes > contract.limits.max_hold_minutes:
            raise ValidationError(
                f"{where}: holds run from 0 to {contract.limits.max_hold_minutes:.0f} minutes"
            )
        if self.to_c > contract.limits.max_peak_c:
            raise ValidationError(
                f"{where}: {self.to_c:.0f} C is above the {contract.limits.max_peak_c:.0f} C "
                "ceiling"
            )


@dataclass(frozen=True)
class Warning_:
    """A caution with a place to look, not just a message."""

    code: str
    message: str
    segment: int | None = None


@dataclass(frozen=True)
class Assessment:
    peak_c: float
    total_minutes: float
    heatwork: float
    #: Heatwork on the Orton cone scale, interpolated: 6.4 means "a little past cone
    #: 6". Negative numbers are the low cones, written 06, 04 and so on.
    cone_equivalent: float
    cone_reached: str | None
    cone_margin_c: float
    soak_minutes: float
    warnings: tuple[Warning_, ...] = field(default_factory=tuple)

    @property
    def total_hours(self) -> float:
        return self.total_minutes / 60.0


def _arrhenius_step(contract: Contract, temperature_c: float, minutes: float) -> float:
    """Heatwork contributed by `minutes` held at a temperature."""
    if temperature_c <= contract.heatwork.floor_c:
        return 0.0
    exponent = -contract.heatwork.apparent_activation_energy_j_per_mol / (
        contract.heatwork.gas_constant_j_per_mol_k * (temperature_c + KELVIN)
    )
    return math.exp(exponent) * minutes


def heatwork_of_ramp(
    contract: Contract, from_c: float, to_c: float, rate_c_per_hour: float
) -> tuple[float, float]:
    """Heatwork and minutes for a straight climb, integrated a minute at a time."""
    if to_c <= from_c:
        return (0.0, 0.0)
    minutes_total = (to_c - from_c) / rate_c_per_hour * 60.0
    step = contract.heatwork.step_minutes
    total = 0.0
    elapsed = 0.0
    while elapsed < minutes_total:
        slice_minutes = min(step, minutes_total - elapsed)
        midpoint = from_c + rate_c_per_hour / 60.0 * (elapsed + slice_minutes / 2.0)
        total += _arrhenius_step(contract, midpoint, slice_minutes)
        elapsed += slice_minutes
    return (total, minutes_total)


@lru_cache(maxsize=64)
def cone_thresholds(contract_version: int = 1) -> dict[str, float]:
    """Heatwork needed to bend each cone, from the reference ramp.

    Calibrated once per process: climb from the floor to the cone's published
    temperature at the reference rate and record the heatwork that took.
    """
    contract = get_contract()
    assert contract.version == contract_version
    thresholds: dict[str, float] = {}
    for cone in contract.cones:
        total, _ = heatwork_of_ramp(
            contract,
            contract.heatwork.floor_c,
            cone.temperature_c,
            contract.heatwork.reference_rate_c_per_hour,
        )
        thresholds[cone.cone] = total
    return thresholds


def cone_number(name: str) -> int:
    """The Orton number behind a cone's label: "06" is minus six, "6" is six."""
    if name.startswith("0") and len(name) > 1:
        return -int(name[1:])
    return int(name)


def cone_equivalent(contract: Contract, heatwork: float) -> float:
    """Heatwork placed on the cone scale, interpolated between the bending points.

    Potters talk in cones, not joules, and "cone 6 and a bit" is a real distinction:
    it is the difference between a glaze that has healed and one that has run. The
    interpolation is linear in log heatwork, because heatwork rises roughly
    exponentially with temperature.
    """
    thresholds = cone_thresholds()
    if heatwork <= 0:
        return float(cone_number(contract.cones[0].cone) - 1)
    ordered = [(cone.cone, thresholds[cone.cone]) for cone in contract.cones]
    if heatwork < ordered[0][1]:
        return round(float(cone_number(ordered[0][0])) - 1.0, 2)
    for (low_name, low_phi), (high_name, high_phi) in zip(ordered, ordered[1:], strict=False):
        if low_phi <= heatwork < high_phi:
            span = math.log(high_phi) - math.log(low_phi)
            share = 0.0 if span == 0 else (math.log(heatwork) - math.log(low_phi)) / span
            low_n, high_n = cone_number(low_name), cone_number(high_name)
            return round(low_n + share * (high_n - low_n), 2)
    return float(cone_number(ordered[-1][0]))


def cone_for_heatwork(contract: Contract, heatwork: float) -> str | None:
    """The hottest cone the firing has earned, or None if it reached none."""
    reached: str | None = None
    for cone in contract.cones:
        if heatwork >= cone_thresholds()[cone.cone]:
            reached = cone.cone
        else:
            break
    return reached


def temperature_for_cone(contract: Contract, cone_name: str, rate_c_per_hour: float) -> float:
    """What peak temperature this ramp rate needs to bend a given cone.

    The headline number for the planner: at 150 C/h a cone 6 glaze firing has to go
    appreciably hotter than the 1,222 C on the box.
    """
    target = cone_thresholds()[contract.cone(cone_name).cone]
    low, high = contract.heatwork.floor_c + 1.0, contract.limits.max_peak_c + 100.0
    for _ in range(60):  # bisection: the integral is monotonic in the peak
        mid = (low + high) / 2.0
        total, _ = heatwork_of_ramp(contract, contract.heatwork.floor_c, mid, rate_c_per_hour)
        if total < target:
            low = mid
        else:
            high = mid
    return round(high, 1)


def evaluate(
    segments: list[Segment], contract: Contract | None = None, *, glaze_firing: bool = True
) -> Assessment:
    """Runs a programme through the model and reports what it would achieve."""
    contract = contract or get_contract()
    if not segments:
        raise ValidationError("a programme needs at least one segment")
    if len(segments) > contract.limits.max_segments:
        raise ValidationError(
            f"a programme may have at most {contract.limits.max_segments} segments"
        )

    warnings: list[Warning_] = []
    temperature = START_TEMPERATURE_C
    heatwork = 0.0
    minutes = 0.0
    inversion_low, inversion_high = contract.limits.quartz_inversion_c

    for index, segment in enumerate(segments):
        segment.validate(contract, index)
        if segment.to_c < temperature:
            raise ValidationError(
                f"segment {index + 1}: the programme may not go downwards "
                f"({segment.to_c:.0f} C after {temperature:.0f} C)"
            )

        crosses_inversion = segment.to_c > inversion_low and temperature < inversion_high
        if crosses_inversion and (
            segment.rate_c_per_hour > contract.limits.max_rate_through_inversion_c_per_hour
        ):
            warnings.append(
                Warning_(
                    code="quartz_inversion_rate",
                    message=(
                        f"{segment.rate_c_per_hour:.0f} C/h through the quartz inversion "
                        f"({inversion_low:.0f}-{inversion_high:.0f} C); keep it under "
                        f"{contract.limits.max_rate_through_inversion_c_per_hour:.0f} C/h or "
                        "thick work will crack"
                    ),
                    segment=index + 1,
                )
            )

        ramp_heat, ramp_minutes = heatwork_of_ramp(
            contract, temperature, segment.to_c, segment.rate_c_per_hour
        )
        heatwork += ramp_heat
        minutes += ramp_minutes
        temperature = max(temperature, segment.to_c)

        if segment.hold_minutes:
            heatwork += _arrhenius_step(contract, segment.to_c, segment.hold_minutes)
            minutes += segment.hold_minutes

    peak = temperature
    soak = segments[-1].hold_minutes
    cone = cone_for_heatwork(contract, heatwork)

    if glaze_firing and soak < contract.limits.min_soak_minutes_for_glaze:
        warnings.append(
            Warning_(
                code="short_soak",
                message=(
                    f"a glaze firing wants at least "
                    f"{contract.limits.min_soak_minutes_for_glaze:.0f} minutes at the top for "
                    "the melt to heal; this one holds " + f"{soak:.0f}"
                ),
                segment=len(segments),
            )
        )
    if cone is None:
        warnings.append(
            Warning_(
                code="no_cone",
                message="this programme does not reach the coolest cone in the rulebook",
            )
        )

    margin = 0.0
    if cone is not None:
        needed = temperature_for_cone(contract, cone, segments[-1].rate_c_per_hour)
        margin = round(peak - needed, 1)

    return Assessment(
        peak_c=round(peak, 1),
        total_minutes=round(minutes, 1),
        heatwork=heatwork,
        cone_equivalent=cone_equivalent(contract, heatwork),
        cone_reached=cone,
        cone_margin_c=margin,
        soak_minutes=soak,
        warnings=tuple(warnings),
    )


def suggested_programme(
    contract: Contract, cone_name: str, *, careful: bool = True
) -> list[Segment]:
    """A sensible starting programme for a cone: slow through the inversion, soak at the top."""
    cone = contract.cone(cone_name)
    through_inversion = min(
        contract.limits.max_rate_through_inversion_c_per_hour, 100.0 if careful else 120.0
    )
    return [
        Segment(to_c=120.0, rate_c_per_hour=60.0, hold_minutes=30.0 if careful else 0.0),
        Segment(to_c=600.0, rate_c_per_hour=through_inversion),
        Segment(to_c=cone.temperature_c - 60.0, rate_c_per_hour=150.0),
        Segment(to_c=cone.temperature_c, rate_c_per_hour=60.0, hold_minutes=15.0),
    ]
