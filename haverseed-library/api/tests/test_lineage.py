import pytest

from haverseed_library.errors import NotFound
from haverseed_library.lineage import ancestry, family_tree, living_lines

from .conftest import add_batch


@pytest.fixture
def family(db):
    """        A
           / \\
          B   C
          |   |
          D   E (rejected)
          |
          F (the only packets)            """
    add_batch(db, "A", packets=0)
    add_batch(db, "B", "A", packets=0)
    add_batch(db, "C", "A", packets=0)
    add_batch(db, "D", "B", packets=0)
    add_batch(db, "E", "C", status="rejected", packets=0)
    add_batch(db, "F", "D", packets=4)
    add_batch(db, "X", variety="other-bean")
    return db


def test_ancestry_runs_back_to_the_founder(family):
    assert [n["id"] for n in ancestry(family, "F")] == ["F", "D", "B", "A"]
    assert [n["id"] for n in ancestry(family, "A")] == ["A"]
    with pytest.raises(NotFound):
        ancestry(family, "nope")


def test_tree_holds_one_variety_with_parents_first(family):
    tree = family_tree(family, "test-bean")
    ids = [n["id"] for n in tree["batches"]]
    assert sorted(ids) == list("ABCDEF")
    assert tree["generations"] == 3
    for node in tree["batches"]:
        assert node["parent"] is None or ids.index(node["parent"]) < ids.index(node["id"])


def test_living_lines_mark_seed_and_its_ancestors(family):
    assert living_lines(family_tree(family, "test-bean")["batches"]) == {"F", "D", "B", "A"}


def test_unknown_variety_has_an_empty_tree(db):
    assert family_tree(db, "nothing")["batches"] == []


def test_a_long_line_is_followed_to_the_end(db):
    add_batch(db, "G0")
    for i in range(1, 40):
        add_batch(db, f"G{i}", f"G{i - 1}")
    assert len(ancestry(db, "G39")) == 40
    assert family_tree(db, "test-bean")["generations"] == 39
