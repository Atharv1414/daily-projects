"""The glaze library, and what happens when you put one glaze over another.

Studio members ask the same question every week: "can I dip this in Hebble Blue and
then pour Oatmeal over the shoulder?" The honest answer depends on three things —
whether the two glazes mature at the same cone, how much flux ends up in the layer,
and whether two matt glazes will crawl. This module encodes that as a small model
over oxide fractions, so the website can show a prediction beside the test tiles
rather than a shrug.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

# Unity-formula style oxide fractions, rounded to what a studio recipe card shows.
# flux: the melters. stabiliser: alumina, which stiffens the melt. glass: silica.
BASES: tuple[dict[str, Any], ...] = (
    {
        "base": "clear gloss",
        "finish": "gloss",
        "flux": 0.42,
        "stabiliser": 0.11,
        "glass": 0.47,
        "opacity": 0.05,
        "colour": "#e8e4d8",
        "cones": ("04", "02", "1", "5", "6"),
    },
    {
        "base": "satin white",
        "finish": "satin",
        "flux": 0.33,
        "stabiliser": 0.19,
        "glass": 0.48,
        "opacity": 0.72,
        "colour": "#efeae0",
        "cones": ("1", "5", "6", "7"),
    },
    {
        "base": "dolomite matt",
        "finish": "matt",
        "flux": 0.26,
        "stabiliser": 0.27,
        "glass": 0.47,
        "opacity": 0.86,
        "colour": "#e3dccd",
        "cones": ("5", "6", "7", "9"),
    },
    {
        "base": "celadon",
        "finish": "gloss",
        "flux": 0.40,
        "stabiliser": 0.13,
        "glass": 0.47,
        "opacity": 0.18,
        "colour": "#bcd0c0",
        "cones": ("6", "7", "9", "10"),
    },
    {
        "base": "tenmoku",
        "finish": "gloss",
        "flux": 0.44,
        "stabiliser": 0.10,
        "glass": 0.46,
        "opacity": 0.30,
        "colour": "#3a241a",
        "cones": ("9", "10"),
    },
    {
        "base": "ash",
        "finish": "satin",
        "flux": 0.48,
        "stabiliser": 0.12,
        "glass": 0.40,
        "opacity": 0.22,
        "colour": "#9aa38a",
        "cones": ("9", "10"),
    },
    {
        "base": "shino",
        "finish": "satin",
        "flux": 0.30,
        "stabiliser": 0.24,
        "glass": 0.46,
        "opacity": 0.65,
        "colour": "#d9b894",
        "cones": ("9", "10"),
    },
    {
        "base": "honey",
        "finish": "gloss",
        "flux": 0.45,
        "stabiliser": 0.12,
        "glass": 0.43,
        "opacity": 0.10,
        "colour": "#c98a3c",
        "cones": ("04", "02", "1"),
    },
)

COLOURANTS: tuple[dict[str, Any], ...] = (
    {"colourant": "none", "tint": None, "weight": 0.0, "food_safe": True},
    {"colourant": "red iron oxide", "tint": "#8a4a22", "weight": 0.06, "food_safe": True},
    {"colourant": "cobalt carbonate", "tint": "#2a4c86", "weight": 0.02, "food_safe": True},
    {"colourant": "copper carbonate", "tint": "#2f7a62", "weight": 0.03, "food_safe": False},
    {"colourant": "rutile", "tint": "#b08a4e", "weight": 0.05, "food_safe": True},
    {"colourant": "manganese dioxide", "tint": "#5a4250", "weight": 0.04, "food_safe": False},
)

NAME_WORDS = (
    "Hebble",
    "Stillwater",
    "Mill Pond",
    "Weaver",
    "Tarn",
    "Fieldhead",
    "Clough",
    "Bywater",
)


@dataclass(frozen=True)
class Glaze:
    id: str
    name: str
    base: str
    finish: str
    colourant: str
    cones: tuple[str, ...]
    flux: float
    stabiliser: float
    glass: float
    opacity: float
    colour: str
    food_safe: bool
    notes: str

    def to_document(self) -> dict[str, Any]:
        doc = asdict(self)
        doc["_id"] = doc.pop("id")
        doc["cones"] = list(self.cones)
        return doc

    @classmethod
    def from_document(cls, doc: dict[str, Any]) -> Glaze:
        data = dict(doc)
        data["id"] = data.pop("_id", data.get("id"))
        data["cones"] = tuple(data.get("cones", ()))
        data.pop("_hidden", None)
        return cls(**data)


def _blend(colour: str, tint: str | None, weight: float) -> str:
    """Mixes a colourant into a base colour, in plain sRGB: good enough for a swatch."""
    if tint is None or weight <= 0:
        return colour
    share = min(0.85, weight * 9.0)
    out = []
    for i in (1, 3, 5):
        base_channel = int(colour[i : i + 2], 16)
        tint_channel = int(tint[i : i + 2], 16)
        out.append(round(base_channel * (1 - share) + tint_channel * share))
    return "#" + "".join(f"{value:02x}" for value in out)


def build_library() -> tuple[Glaze, ...]:
    """The studio's catalogue: every base with the colourants that suit it.

    Deterministic — no randomness — so the website, the API and the tests all see
    exactly the same glazes in the same order.
    """
    glazes: list[Glaze] = []
    for base_index, base in enumerate(BASES):
        for colour_index, colourant in enumerate(COLOURANTS):
            iron_base = base["base"] in {"tenmoku", "honey"}
            if iron_base and colourant["colourant"] not in {"none", "red iron oxide", "rutile"}:
                continue  # iron glazes take iron and rutile, nothing else
            if base["base"] == "clear gloss" and colourant["colourant"] == "manganese dioxide":
                continue
            word = NAME_WORDS[(base_index * 3 + colour_index) % len(NAME_WORDS)]
            suffix = (
                base["base"].title()
                if colourant["colourant"] == "none"
                else {
                    "red iron oxide": "Iron",
                    "cobalt carbonate": "Blue",
                    "copper carbonate": "Green",
                    "rutile": "Rutile",
                    "manganese dioxide": "Plum",
                }[colourant["colourant"]]
            )
            name = f"{word} {suffix}"
            glaze_id = f"{base['base'].replace(' ', '-')}-{colourant['colourant'].split()[0]}"
            glazes.append(
                Glaze(
                    id=glaze_id,
                    name=name,
                    base=base["base"],
                    finish=base["finish"],
                    colourant=colourant["colourant"],
                    cones=tuple(base["cones"]),
                    flux=base["flux"],
                    stabiliser=base["stabiliser"],
                    glass=base["glass"],
                    opacity=base["opacity"],
                    colour=_blend(base["colour"], colourant["tint"], colourant["weight"]),
                    food_safe=bool(colourant["food_safe"]) and base["finish"] != "matt",
                    notes=(
                        f"{base['base'].capitalize()} base"
                        + (
                            ""
                            if colourant["colourant"] == "none"
                            else f" with {colourant['weight'] * 100:.0f}% {colourant['colourant']}"
                        )
                        + "."
                    ),
                )
            )
    return tuple(glazes)


@dataclass(frozen=True)
class LayerPrediction:
    under: str
    over: str
    cone: str
    verdict: str  # "good", "watch", "no"
    finish: str
    colour: str
    run_risk: float
    crawl_risk: float
    notes: tuple[str, ...]


def predict_layer(under: Glaze, over: Glaze, cone: str) -> LayerPrediction:
    """What two layers are likely to do at a given cone.

    Not a chemistry engine: a rule of thumb a studio technician would recognise,
    written down so the website gives the same advice every time.
    """
    notes: list[str] = []
    verdict = "good"

    if cone not in under.cones and cone not in over.cones:
        verdict = "no"
        notes.append(f"neither glaze is rated for cone {cone}")
    elif cone not in under.cones:
        verdict = "no"
        notes.append(f"{under.name} is not rated for cone {cone}; it will stay dry and rough")
    elif cone not in over.cones:
        verdict = "watch"
        notes.append(f"{over.name} is not rated for cone {cone}; the top layer may blister or run")

    combined_flux = (under.flux + over.flux * 1.4) / 2.4
    run_risk = max(0.0, min(1.0, (combined_flux - 0.36) * 8.0))
    if over.finish == "gloss" and under.finish == "gloss":
        run_risk = min(1.0, run_risk + 0.15)
    crawl_risk = max(0.0, min(1.0, (under.opacity + over.opacity - 1.2) * 1.6))
    if under.finish == "matt" and over.finish == "matt":
        crawl_risk = min(1.0, crawl_risk + 0.25)

    if run_risk > 0.5:
        verdict = "no" if verdict == "no" else "watch"
        notes.append("likely to run: stilt it, or keep the overlap above the foot")
    if crawl_risk > 0.5:
        verdict = "no" if verdict == "no" else "watch"
        notes.append("two thick stiff layers tend to crawl; apply the second thinly")
    if not under.food_safe or not over.food_safe:
        notes.append("not for food surfaces: copper or manganese in the recipe")
    if not notes:
        notes.append("a safe pair at this cone; expect a soft break where they overlap")

    share = 0.55 + 0.4 * over.opacity
    colour = _blend(under.colour, over.colour, share / 9.0)
    finish = over.finish if over.opacity > 0.4 else under.finish
    return LayerPrediction(
        under=under.id,
        over=over.id,
        cone=cone,
        verdict=verdict,
        finish=finish,
        colour=colour,
        run_risk=round(run_risk, 2),
        crawl_risk=round(crawl_risk, 2),
        notes=tuple(notes),
    )
