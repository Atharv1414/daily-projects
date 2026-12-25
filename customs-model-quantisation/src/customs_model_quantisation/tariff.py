"""The goods the model knows, and the rules that give each one its six-digit code.

The codes are real headings from the Harmonised System (HS 2022). The rules are cut down to the few
facts that decide between neighbouring codes here: material, wearer, print, pack size. They are for
a demonstration and are not customs advice.
"""

from __future__ import annotations

from dataclasses import dataclass

NATURAL_WORDS: dict[str, tuple[str, ...]] = {
    "cotton": ("cotton", "100% cotton", "cttn", "organic cotton"),
    "wool": ("wool", "merino wool", "lambswool"),
    "synthetic": ("polyester", "polyamide", "nylon", "poly"),
    "silk": ("silk", "pure silk"),
    "leather": ("leather", "genuine leather", "lthr", "cowhide"),
    "plastic": ("plastic", "pvc", "faux leather", "polyurethane"),
    "textile": ("canvas", "textile", "mesh"),
    "porcelain": ("porcelain", "bone china"),
    "ceramic": ("stoneware", "earthenware", "ceramic"),
    "steel": ("stainless steel", "s/steel"),
    "wood": ("oak", "pine", "wooden", "walnut"),
    "metal": ("steel frame", "metal", "iron"),
}


@dataclass(frozen=True)
class Goods:
    """One kind of product. ``codes`` maps the deciding facts, joined by ``/``, to an HS code."""

    names: tuple[str, ...]
    codes: dict[str, str]


GOODS: tuple[Goods, ...] = (
    Goods(
        ("t-shirt", "tshirt", "tee", "t shirt"),
        {"cotton": "610910", "synthetic": "610990", "wool": "610990"},
    ),
    Goods(
        ("jumper", "knitted sweater", "pullover", "cardigan"),
        {"wool": "611011", "cotton": "611020", "synthetic": "611030"},
    ),
    Goods(
        ("trousers", "chinos", "work trousers"),
        {
            "men/cotton": "620342",
            "men/synthetic": "620343",
            "men/wool": "620341",
            "women/cotton": "620462",
            "women/synthetic": "620463",
            "women/wool": "620461",
        },
    ),
    Goods(
        ("woven dress", "summer dress", "dress"),
        {"cotton": "620442", "synthetic": "620443", "silk": "620449"},
    ),
    Goods(
        ("shirt", "dress shirt", "formal shirt"),
        {
            "men/cotton": "620520",
            "men/synthetic": "620530",
            "women/cotton": "620630",
            "women/synthetic": "620640",
            "women/silk": "620610",
        },
    ),
    Goods(("boots", "ankle boots"), {"leather": "640391"}),
    Goods(("shoes", "loafers"), {"leather": "640399", "textile": "640419"}),
    Goods(("trainers", "running shoes", "sports shoes"), {"textile": "640411"}),
    Goods(
        ("handbag", "shoulder bag", "ladies bag"),
        {"leather": "420221", "plastic": "420222", "textile": "420222"},
    ),
    Goods(
        ("wallet", "purse", "card holder"),
        {"leather": "420231", "plastic": "420232", "textile": "420232"},
    ),
    Goods(
        ("dinner plate", "plate set", "bowl", "tableware"),
        {
            "porcelain": "691110",
            "ceramic": "691200",
            "plastic": "392410",
            "steel": "732393",
        },
    ),
    Goods(
        ("bed frame", "bedside table", "wardrobe"),
        {"wood": "940350", "metal": "940320"},
    ),
    Goods(("office desk", "filing cabinet"), {"wood": "940330", "metal": "940310"}),
    Goods(("coffee table", "bookcase", "shelving"), {"wood": "940360", "metal": "940320"}),
    Goods(
        ("upholstered armchair", "upholstered chair", "padded dining chair"),
        {"wood": "940161", "metal": "940171"},
    ),
    Goods(
        ("duvet cover", "bed linen", "pillowcase", "bed sheet"),
        {
            "printed/cotton": "630221",
            "printed/synthetic": "630222",
            "plain/cotton": "630231",
            "plain/synthetic": "630232",
        },
    ),
    Goods(("terry towel", "bath towel"), {"cotton": "630260"}),
    Goods(
        ("coffee", "coffee beans"),
        {
            "green": "090111",
            "green decaf": "090112",
            "roasted": "090121",
            "roasted decaf": "090122",
        },
    ),
    Goods(
        ("tea", "loose tea"),
        {
            "green/small": "090210",
            "green/bulk": "090220",
            "black/small": "090230",
            "black/bulk": "090240",
        },
    ),
    Goods(
        ("red wine", "white wine", "wine"),
        {"bottle": "220421", "box": "220422", "keg": "220429"},
    ),
    Goods(("sparkling wine", "prosecco"), {"any": "220410"}),
    Goods(("laptop", "notebook computer"), {"any": "847130"}),
    Goods(("smartphone", "mobile phone"), {"any": "851713"}),
    Goods(("headphones", "earphones"), {"any": "851830"}),
    Goods(("bicycle", "mountain bike", "road bike"), {"any": "871200"}),
    Goods(("electric bike", "e-bike"), {"any": "871160"}),
    Goods(("toy car", "teddy bear", "jigsaw puzzle", "doll"), {"any": "950300"}),
)

CODES: tuple[str, ...] = tuple(sorted({code for goods in GOODS for code in goods.codes.values()}))

COUNTRIES: dict[str, tuple[str, ...]] = {
    "CN": ("china", "prc"),
    "VN": ("vietnam", "viet nam"),
    "IN": ("india",),
    "BD": ("bangladesh",),
    "TR": ("turkey", "turkiye"),
    "IT": ("italy", "italia"),
    "PT": ("portugal",),
    "PL": ("poland",),
    "DE": ("germany",),
    "FR": ("france",),
    "ES": ("spain",),
    "KE": ("kenya",),
}

NO_ORIGIN = "--"
"""Written when the line does not say where the goods were made. The model must not guess."""
