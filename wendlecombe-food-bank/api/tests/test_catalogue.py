import pytest

from wendlecombe_food_bank.catalogue import (
    ITEMS_BY_SKU,
    Category,
    Diet,
    parcel_template,
    suitable,
)


def quantities(adults, children):
    return {line.category: line.quantity for line in parcel_template(adults, children)}


def test_single_adult_parcel_has_every_category():
    q = quantities(1, 0)
    assert set(q) == set(Category)
    assert q[Category.TINNED_PROTEIN] == 2
    assert q[Category.TEA_COFFEE] == 1
    assert sum(q.values()) == 13


def test_parcel_scales_with_children():
    small, family = quantities(1, 0), quantities(2, 3)
    assert family[Category.TINNED_FRUIT] == 4  # one plus one per child
    assert family[Category.UHT_MILK] == 3
    assert sum(family.values()) > 2 * sum(small.values())


@pytest.mark.parametrize("adults,children", [(0, 2), (1, -1), (8, 5)])
def test_impossible_households_are_rejected(adults, children):
    with pytest.raises(ValueError):
        parcel_template(adults, children)


@pytest.mark.parametrize(
    "sku,diets,ok",
    [
        ("tuna", {Diet.VEGETARIAN}, False),
        ("baked-beans", {Diet.VEGETARIAN}, True),
        ("hot-dogs", {Diet.NO_PORK}, False),
        ("corned-beef", {Diet.NO_PORK}, True),
        ("pasta", {Diet.GLUTEN_FREE}, False),
        ("gf-cereal", {Diet.GLUTEN_FREE}, True),
        ("rice", {Diet.NO_COOKER}, False),
        ("noodles", {Diet.NO_COOKER}, True),
        ("porridge", {Diet.NO_COOKER, Diet.GLUTEN_FREE}, False),
        ("tea", set(), True),
    ],
)
def test_dietary_suitability(sku, diets, ok):
    assert suitable(ITEMS_BY_SKU[sku], frozenset(diets)) is ok
