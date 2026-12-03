"""What the food bank stocks, how long past best-before each kind of food may still be given
out, and how a three-day emergency parcel is made up for a household.

The parcel rules follow the common UK pattern: a standard list scaled by household size,
with substitutions for dietary needs and for households without a working cooker.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum


class Category(StrEnum):
    TINNED_PROTEIN = "tinned_protein"
    TINNED_VEG = "tinned_veg"
    TINNED_FRUIT = "tinned_fruit"
    PASTA_RICE = "pasta_rice"
    CEREAL = "cereal"
    SOUP = "soup"
    SAUCES = "sauces"
    TEA_COFFEE = "tea_coffee"
    UHT_MILK = "uht_milk"
    TOILETRIES = "toiletries"


@dataclass(frozen=True)
class CategoryInfo:
    label: str
    grace_days: int
    """Days past best-before that the food bank's policy still allows the item to be given.
    Best-before is about quality, not safety; milk and toiletries get no grace."""
    shelf_hint: str


CATEGORIES: dict[Category, CategoryInfo] = {
    Category.TINNED_PROTEIN: CategoryInfo("Tinned meat & fish", 90, "tuna, corned beef, chicken"),
    Category.TINNED_VEG: CategoryInfo("Tinned veg & beans", 90, "beans, tomatoes, carrots"),
    Category.TINNED_FRUIT: CategoryInfo("Tinned fruit & custard", 90, "peaches, rice pudding"),
    Category.PASTA_RICE: CategoryInfo("Pasta & rice", 60, "dried pasta, rice, noodles"),
    Category.CEREAL: CategoryInfo("Breakfast cereal", 30, "porridge oats, cornflakes"),
    Category.SOUP: CategoryInfo("Soup", 60, "tinned and packet soup"),
    Category.SAUCES: CategoryInfo("Sauces", 30, "pasta and curry sauces"),
    Category.TEA_COFFEE: CategoryInfo("Tea & coffee", 60, "tea bags, instant coffee"),
    Category.UHT_MILK: CategoryInfo("UHT milk", 0, "long-life milk, plant milk"),
    Category.TOILETRIES: CategoryInfo("Toiletries", 0, "toothpaste, soap, period products"),
}


@dataclass(frozen=True)
class Item:
    sku: str
    name: str
    category: Category
    grams: int
    vegetarian: bool = True
    contains_pork: bool = False
    gluten_free: bool = False
    needs_cooking: bool = False


ITEMS: tuple[Item, ...] = (
    Item("tuna", "Tuna chunks 145g", Category.TINNED_PROTEIN, 145, False, gluten_free=True),
    Item("corned-beef", "Corned beef 340g", Category.TINNED_PROTEIN, 340, False, gluten_free=True),
    Item("chicken-sauce", "Chicken in white sauce 392g", Category.TINNED_PROTEIN, 392, False),
    Item("hot-dogs", "Hot dog sausages 400g", Category.TINNED_PROTEIN, 400, False, True),
    Item(
        "mackerel", "Mackerel in tomato 125g", Category.TINNED_PROTEIN, 125, False, gluten_free=True
    ),
    Item("baked-beans", "Baked beans 415g", Category.TINNED_VEG, 415, gluten_free=True),
    Item("chopped-tomatoes", "Chopped tomatoes 400g", Category.TINNED_VEG, 400, gluten_free=True),
    Item("chickpeas", "Chickpeas 400g", Category.TINNED_VEG, 400, gluten_free=True),
    Item("carrots", "Sliced carrots 300g", Category.TINNED_VEG, 300, gluten_free=True),
    Item("peaches", "Peach slices 410g", Category.TINNED_FRUIT, 410, gluten_free=True),
    Item("rice-pudding", "Rice pudding 400g", Category.TINNED_FRUIT, 400, gluten_free=True),
    Item("custard", "Custard 400g", Category.TINNED_FRUIT, 400),
    Item("pasta", "Fusilli 500g", Category.PASTA_RICE, 500, needs_cooking=True),
    Item(
        "rice",
        "Long grain rice 1kg",
        Category.PASTA_RICE,
        1000,
        gluten_free=True,
        needs_cooking=True,
    ),
    Item("noodles", "Instant noodles 85g", Category.PASTA_RICE, 85),
    Item("porridge", "Porridge oats 1kg", Category.CEREAL, 1000, needs_cooking=True),
    Item("cornflakes", "Cornflakes 500g", Category.CEREAL, 500),
    Item("gf-cereal", "Gluten-free rice pops 300g", Category.CEREAL, 300, gluten_free=True),
    Item("tomato-soup", "Tomato soup 400g", Category.SOUP, 400, gluten_free=True),
    Item("veg-soup", "Vegetable soup 400g", Category.SOUP, 400),
    Item("cup-soup", "Cup soup sachets", Category.SOUP, 100),
    Item("pasta-sauce", "Tomato pasta sauce 500g", Category.SAUCES, 500, gluten_free=True),
    Item("curry-sauce", "Curry sauce 500g", Category.SAUCES, 500),
    Item("tea", "Tea bags x80", Category.TEA_COFFEE, 250, gluten_free=True),
    Item("coffee", "Instant coffee 100g", Category.TEA_COFFEE, 100, gluten_free=True),
    Item("uht-milk", "UHT semi-skimmed 1L", Category.UHT_MILK, 1030, gluten_free=True),
    Item("oat-milk", "Oat drink 1L", Category.UHT_MILK, 1030),
    Item("toothpaste", "Toothpaste 75ml", Category.TOILETRIES, 100, gluten_free=True),
    Item("soap", "Bar soap", Category.TOILETRIES, 100, gluten_free=True),
    Item("period-pads", "Period pads x10", Category.TOILETRIES, 150, gluten_free=True),
)

ITEMS_BY_SKU: dict[str, Item] = {i.sku: i for i in ITEMS}


class Diet(StrEnum):
    VEGETARIAN = "vegetarian"
    NO_PORK = "no_pork"
    GLUTEN_FREE = "gluten_free"
    NO_COOKER = "no_cooker"


def suitable(item: Item, diets: frozenset[Diet]) -> bool:
    """Whether an item may go in a parcel for a household with these needs."""
    if Diet.VEGETARIAN in diets and not item.vegetarian:
        return False
    if Diet.NO_PORK in diets and item.contains_pork:
        return False
    if Diet.GLUTEN_FREE in diets and not item.gluten_free:
        return False
    return not (Diet.NO_COOKER in diets and item.needs_cooking)


# When no suitable stock is left in a category, the packer tries these in order.
SUBSTITUTES: dict[Category, tuple[Category, ...]] = {
    Category.TINNED_PROTEIN: (Category.TINNED_VEG,),
    Category.PASTA_RICE: (Category.SOUP, Category.TINNED_VEG),
    Category.CEREAL: (Category.TINNED_FRUIT,),
    Category.SAUCES: (Category.TINNED_VEG,),
    Category.TINNED_FRUIT: (Category.CEREAL,),
    Category.SOUP: (Category.TINNED_VEG,),
}


@dataclass(frozen=True)
class ParcelLine:
    category: Category
    quantity: int


def parcel_template(adults: int, children: int) -> list[ParcelLine]:
    """The standard three-day parcel for a household, scaled by its size."""
    if adults < 1 or children < 0 or adults + children > 12:
        raise ValueError("a household has 1-12 people including at least one adult")
    people = adults + children
    quantities = {
        Category.TINNED_PROTEIN: max(2, people),
        Category.TINNED_VEG: 2 + people,
        Category.TINNED_FRUIT: 1 + children,
        Category.PASTA_RICE: max(1, math.ceil(people / 2)),
        Category.CEREAL: 1 + (1 if people >= 4 else 0),
        Category.SOUP: people,
        Category.SAUCES: 1 + (1 if people >= 3 else 0),
        Category.TEA_COFFEE: 1,
        Category.UHT_MILK: 1 + (1 if people >= 3 else 0) + children // 2,
        Category.TOILETRIES: 1 + (1 if people >= 4 else 0),
    }
    return [ParcelLine(c, q) for c, q in quantities.items()]
