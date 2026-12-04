"""The corpus: four dated versions of a fictional home insurance policy wording.

Larkspur Home Insurance is made up. Its wording is written in the style of a UK home policy, and it changes between
versions in the ways real wordings do: excesses go up, limits move, a definition is tightened, a condition is
shortened. Each fact that changes is recorded in ``FACTS`` so the evaluation knows the right answer for any date.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path


@dataclass(frozen=True)
class Version:
    """One edition of the wording and the dates of loss it applies to (``effective_to`` inclusive)."""

    code: str
    effective_from: date
    effective_to: date | None

    def covers(self, day: date) -> bool:
        return self.effective_from <= day and (
            self.effective_to is None or day <= self.effective_to
        )

    @property
    def period(self) -> str:
        end = self.effective_to.strftime("%-d %b %Y") if self.effective_to else "now"
        return f"{self.effective_from.strftime('%-d %b %Y')} to {end}"


@dataclass(frozen=True)
class Clause:
    """A numbered clause of one version. ``cid`` is the citation key, e.g. ``LHI-HOME-2025§4.2``."""

    version: str
    number: str
    section: str
    title: str
    text: str

    @property
    def cid(self) -> str:
        return f"{self.version}§{self.number}"


VERSIONS: tuple[Version, ...] = (
    Version("LHI-HOME-2023", date(2023, 4, 1), date(2024, 3, 31)),
    Version("LHI-HOME-2024", date(2024, 4, 1), date(2024, 12, 31)),
    Version("LHI-HOME-2025", date(2025, 1, 1), date(2026, 1, 31)),
    Version("LHI-HOME-2026", date(2026, 2, 1), None),
)


@dataclass(frozen=True)
class Fact:
    """A value that the wording states, per version, and the clause that states it."""

    key: str
    clause: str
    values: tuple[str, str, str, str]
    topic: str

    def value_for(self, version: str) -> str:
        return self.values[[v.code for v in VERSIONS].index(version)]

    @property
    def varies(self) -> bool:
        return len(set(self.values)) > 1


FACTS: tuple[Fact, ...] = (
    Fact("eow_excess", "3.2", ("£350", "£500", "£500", "£750"), "escape of water excess"),
    Fact("standard_excess", "9.1", ("£100", "£100", "£150", "£150"), "standard excess"),
    Fact("subsidence_excess", "3.6", ("£1,000", "£1,000", "£1,000", "£1,000"), "subsidence excess"),
    Fact("unoccupancy_days", "8.3", ("60 days", "60 days", "45 days", "45 days"), "unoccupancy"),
    Fact("contents_limit", "4.1", ("£75,000", "£75,000", "£100,000", "£100,000"), "contents limit"),
    Fact("single_article", "4.2", ("£2,000", "£2,500", "£2,500", "£3,000"), "single article limit"),
    Fact("trace_access", "3.3", ("£5,000", "£5,000", "£10,000", "£10,000"), "trace and access"),
    Fact("storm_wind", "1.6", ("55 mph", "55 mph", "55 mph", "50 mph"), "storm definition"),
    Fact(
        "alt_accommodation",
        "3.8",
        ("£30,000", "£30,000", "£40,000", "£50,000"),
        "alternative accommodation",
    ),
    Fact("claim_notice", "8.1", ("30 days", "30 days", "30 days", "14 days"), "claim notification"),
    Fact("freezer_limit", "4.5", ("£500", "£500", "£750", "£750"), "freezer contents"),
    Fact("bicycle_limit", "4.6", ("£750", "£750", "£750", "£750"), "bicycles"),
    Fact("garden_limit", "3.9", ("£1,000", "£1,000", "£1,500", "£1,500"), "garden plants"),
)

# Clause bodies. {placeholders} are filled from FACTS; everything else is the same in every version, apart from the
# clauses that only exist in later editions (see ADDED_IN).
WORDING: tuple[tuple[str, str, str, str], ...] = (
    (
        "1.1",
        "Definitions",
        "Buildings",
        "Buildings means the home, its fixtures and fittings, garages, sheds, fixed solar panels, permanent swimming pools, drives, patios, paths, walls, gates and fences at the address shown in the schedule.",
    ),
    (
        "1.2",
        "Definitions",
        "Contents",
        "Contents means household goods, personal possessions, money up to £500, and tenant's fixtures and fittings belonging to you or your family. Contents does not include motor vehicles, caravans, boats or any living creature.",
    ),
    (
        "1.3",
        "Definitions",
        "Home",
        "Home means the private dwelling at the address shown in the schedule, used only for domestic purposes, and its outbuildings.",
    ),
    (
        "1.4",
        "Definitions",
        "Unoccupied",
        "Unoccupied means not lived in by you or your family. A home is lived in only if someone sleeps there on most nights.",
    ),
    (
        "1.5",
        "Definitions",
        "Excess",
        "Excess means the first part of each claim, which you must pay. The amount depends on the cause of the loss and is set out in the relevant section and in section 9.",
    ),
    (
        "1.6",
        "Definitions",
        "Storm",
        "Storm means a period of violent weather with wind speeds of at least {storm_wind}, or torrential rainfall of at least 25 mm per hour, or snow of at least 30 cm in 24 hours, or hail severe enough to damage hard surfaces.",
    ),
    (
        "1.7",
        "Definitions",
        "Valuables",
        "Valuables means jewellery, watches, items of gold, silver or other precious metals, pictures, works of art, furs and collections of stamps, coins or medals.",
    ),
    (
        "2.1",
        "Your cover",
        "What this policy covers",
        "This policy covers loss of or damage to your buildings and contents caused by the insured events in sections 3 and 4, during the period of insurance shown in your schedule, at the home.",
    ),
    (
        "3.1",
        "Buildings cover",
        "Fire, smoke, lightning, explosion and earthquake",
        "We will pay for loss or damage to the buildings caused by fire, smoke, lightning, explosion or earthquake. We will not pay for damage caused by smoke from a fireplace that builds up gradually.",
    ),
    (
        "3.2",
        "Buildings cover",
        "Escape of water",
        "We will pay for damage caused by escape of water from any fixed water or heating installation, washing machine, dishwasher, fridge or freezer, for example a burst or leaking pipe, a split tank or a failed radiator valve. The excess for escape of water claims is {eow_excess}. We will not pay for damage caused by failed grout or sealant around baths and showers.",
    ),
    (
        "3.3",
        "Buildings cover",
        "Trace and access",
        "If water or oil escapes and damages the buildings, we will pay the cost of finding where it came from and of making good the damage caused while doing so. The most we will pay under trace and access for any one claim is {trace_access}.",
    ),
    (
        "3.4",
        "Buildings cover",
        "Storm and flood",
        "We will pay for loss or damage to the buildings caused by storm or flood. We will not pay for damage to fences, gates and hedges caused by storm, or for damage caused by rising groundwater.",
    ),
    (
        "3.5",
        "Buildings cover",
        "Theft and attempted theft",
        "We will pay for damage to the buildings caused by theft or attempted theft. If the home is unoccupied, we will only pay if the thief broke in by force.",
    ),
    (
        "3.6",
        "Buildings cover",
        "Subsidence, heave and landslip",
        "We will pay for damage to the buildings caused by subsidence or heave of the site on which they stand, or landslip. The excess for subsidence, heave or landslip claims is {subsidence_excess}. We will not pay for damage to drives, patios or swimming pools unless the main building is damaged at the same time.",
    ),
    (
        "3.7",
        "Buildings cover",
        "Accidental damage to buildings",
        "If your schedule shows accidental damage cover for buildings, we will pay for sudden and unexpected damage that is not otherwise excluded. Without that cover we will still pay for accidental breakage of fixed glass, sanitary ware and ceramic hobs.",
    ),
    (
        "3.8",
        "Buildings cover",
        "Alternative accommodation",
        "If the home cannot be lived in after damage covered by this policy, we will pay for reasonable alternative accommodation for you, your family and your pets until it is fit to live in again. The most we will pay for alternative accommodation is {alt_accommodation} for any one claim.",
    ),
    (
        "3.9",
        "Buildings cover",
        "Gardens",
        "We will pay for trees, shrubs, plants and lawns in the garden that are damaged by fire, lightning, explosion, theft, vandalism or impact. The most we will pay for gardens is {garden_limit} for any one claim, and no more than £300 for any one tree or plant. We will not pay for damage caused by storm, frost or animals.",
    ),
    (
        "4.1",
        "Contents cover",
        "Contents in the home",
        "We will pay for loss of or damage to contents in the home caused by the insured events listed for buildings. The most we will pay for contents in the home is {contents_limit} for any one claim unless your schedule shows a higher sum.",
    ),
    (
        "4.2",
        "Contents cover",
        "Single articles and valuables",
        "The most we will pay for any one item, pair or set of contents is {single_article}, unless the item is listed separately in your schedule. The most we will pay for all valuables in total is one third of the contents limit.",
    ),
    (
        "4.3",
        "Contents cover",
        "Accidental damage to contents",
        "If your schedule shows accidental damage cover for contents, we will pay for accidental damage to contents in the home. We will not pay for damage caused by pets chewing, scratching or fouling, or for clothing damaged while being worn.",
    ),
    (
        "4.4",
        "Contents cover",
        "Contents away from home",
        "We will pay for loss of or damage to contents temporarily removed from the home to anywhere in the UK, up to 20% of the contents limit. Theft from an unattended vehicle is covered only if the items were hidden from view in a locked boot.",
    ),
    (
        "4.5",
        "Contents cover",
        "Freezer contents",
        "We will pay for food in a freezer at the home spoiled by a change in temperature caused by breakdown or failure of the power supply. The most we will pay for freezer contents is {freezer_limit}. We will not pay if the power company cut the supply on purpose.",
    ),
    (
        "4.6",
        "Contents cover",
        "Bicycles",
        "We will pay for theft of or damage to pedal cycles, including electric bikes, at the home or away from it. The most we will pay for any one bicycle is {bicycle_limit}. Away from the home, a bicycle must be locked to a fixed object.",
    ),
    (
        "4.7",
        "Contents cover",
        "Money and cards",
        "We will pay for loss of money belonging to you up to £500, and for fraudulent use of your bank cards up to £1,000, as long as you have kept to the card issuer's conditions.",
    ),
    (
        "5.1",
        "Liability",
        "Your liability as occupier",
        "We will pay amounts you become legally liable to pay as occupier of the home for accidental injury to other people or damage to their property. The most we will pay for any one incident is £2,000,000.",
    ),
    (
        "6.1",
        "General exclusions",
        "Wear and tear",
        "We will not pay for loss or damage caused by wear and tear, gradual deterioration, rot, damp, condensation, mould, insects or vermin, or by anything that happens gradually over time.",
    ),
    (
        "6.2",
        "General exclusions",
        "Faulty workmanship",
        "We will not pay for the cost of putting right faulty workmanship, design or materials, although we will pay for resulting damage that is otherwise covered.",
    ),
    (
        "6.3",
        "General exclusions",
        "War and terrorism",
        "We will not pay for loss or damage caused by war, invasion, civil war or rebellion, or by terrorism, except as covered by the Pool Re scheme for buildings in Great Britain.",
    ),
    (
        "6.4",
        "General exclusions",
        "Pollution and radioactivity",
        "We will not pay for loss or damage caused by pollution or contamination, unless it was sudden, unexpected and identifiable, or by ionising radiation or radioactive contamination.",
    ),
    (
        "7.1",
        "Policy conditions",
        "Taking care",
        "You must take all reasonable steps to prevent loss or damage and keep the buildings in a good state of repair. If you do not, we may reduce or refuse a claim connected to that failure.",
    ),
    (
        "7.2",
        "Policy conditions",
        "Cancellation",
        "You may cancel this policy within 14 days of receiving it and we will refund the premium in full if you have not made a claim. After that, you may cancel at any time and we will refund the premium for the remaining period, less any claims paid.",
    ),
    (
        "7.3",
        "Policy conditions",
        "Changes you must tell us about",
        "You must tell us if you change address, start using the home for business, let it to someone else, or carry out building work that needs planning permission.",
    ),
    (
        "8.1",
        "Claims conditions",
        "Telling us about a claim",
        "You must tell us about any claim within {claim_notice} of discovering the loss or damage. If you report a theft or malicious damage you must also report it to the police and give us the crime reference number.",
    ),
    (
        "8.2",
        "Claims conditions",
        "Fraud",
        "If a claim is fraudulent in any way, we will not pay it and we may cancel the policy from the date of the fraudulent act.",
    ),
    (
        "8.3",
        "Claims conditions",
        "Unoccupancy",
        "If the home is unoccupied for more than {unoccupancy_days} in a row, we will not pay for loss or damage caused by escape of water, escape of oil, theft, attempted theft, malicious damage or vandalism until it is lived in again. Tell us if you expect it to be unoccupied for longer.",
    ),
    (
        "8.4",
        "Claims conditions",
        "Complaints",
        "If you are unhappy with how we have handled your claim, contact us first. If we cannot resolve your complaint within eight weeks you can refer it to the Financial Ombudsman Service, free of charge.",
    ),
    (
        "9.1",
        "Excesses",
        "Standard excess",
        "Unless another section says otherwise, the excess for each claim is {standard_excess}. The excess applies separately to buildings and to contents if both are claimed for the same incident.",
    ),
    (
        "9.2",
        "Excesses",
        "Voluntary excess",
        "If your schedule shows a voluntary excess, it is added to the excess for every claim, including escape of water and subsidence claims.",
    ),
    (
        "10.1",
        "Home emergency",
        "Home emergency cover",
        "If your schedule shows home emergency cover, we will send a contractor for a failed boiler, blocked drains, a lost key or a pest infestation, and pay up to £500 per call-out including parts.",
    ),
)

# Clauses that a later edition added: clause number -> first version that contains it.
ADDED_IN: dict[str, tuple[str, str, str, str]] = {
    "6.5": (
        "General exclusions",
        "Cyber incidents",
        "We will not pay for loss of or damage to data, software or connected devices caused by a cyber incident, such as malware or hacking, unless it results in fire or explosion.",
        "LHI-HOME-2025",
    ),
    "4.8": (
        "Contents cover",
        "Matching sets",
        "If an item that forms part of a set or suite, such as a bathroom suite or a run of kitchen units, is damaged and a match cannot be found, we will pay up to 50% of the cost of replacing the undamaged items in the same area.",
        "LHI-HOME-2026",
    ),
}


def build_corpus() -> list[Clause]:
    """Every clause of every version, values filled in."""
    order = [v.code for v in VERSIONS]
    clauses: list[Clause] = []
    for version in VERSIONS:
        values = {f.key: f.value_for(version.code) for f in FACTS}
        for number, section, title, body in WORDING:
            clauses.append(Clause(version.code, number, section, title, body.format(**values)))
        for number, (section, title, body, first) in ADDED_IN.items():
            if order.index(version.code) >= order.index(first):
                clauses.append(Clause(version.code, number, section, title, body))
    return clauses


def version(code: str) -> Version:
    for v in VERSIONS:
        if v.code == code:
            return v
    raise KeyError(code)


def in_force(day: date) -> Version | None:
    """The edition that applies to a loss on ``day``, or None before the first edition started."""
    return next((v for v in VERSIONS if v.covers(day)), None)


def write_markdown(folder: Path) -> list[Path]:
    """Writes each version as a Markdown document, the form a policy library would hold it in."""
    folder.mkdir(parents=True, exist_ok=True)
    by_version: dict[str, list[Clause]] = {}
    for c in build_corpus():
        by_version.setdefault(c.version, []).append(c)
    paths = []
    for v in VERSIONS:
        lines = [
            f"# Larkspur Home Insurance policy wording {v.code}",
            "",
            f"Applies to losses from {v.period}.",
            "",
        ]
        section = None
        for c in sorted(
            by_version[v.code], key=lambda c: tuple(int(p) for p in c.number.split("."))
        ):
            if c.section != section:
                section = c.section
                lines += [f"## {section}", ""]
            lines += [f"### {c.number} {c.title}", "", c.text, ""]
        path = folder / f"{v.code}.md"
        path.write_text("\n".join(lines), encoding="utf-8")
        paths.append(path)
    return paths


_HEADING = re.compile(r"^### (\d+\.\d+) (.+)$")


def read_markdown(path: Path) -> list[Clause]:
    """Parses a wording written by :func:`write_markdown` back into clauses (round-trip tested)."""
    code = path.stem
    clauses: list[Clause] = []
    section = ""
    current: tuple[str, str] | None = None
    body: list[str] = []

    def flush() -> None:
        if current:
            clauses.append(
                Clause(code, current[0], section_of[current[0]], current[1], " ".join(body).strip())
            )

    section_of: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
        elif m := _HEADING.match(line):
            flush()
            current, body = (m.group(1), m.group(2)), []
            section_of[m.group(1)] = section
        elif current and line.strip():
            body.append(line.strip())
    flush()
    return clauses
