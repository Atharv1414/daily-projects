from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from worktop_designer import catalogue as cat
from worktop_designer.design import Piece
from worktop_designer.nesting import nest


def test_two_short_pieces_share_one_blank_with_a_kerf():
    result = nest([Piece("A", 1900, 600), Piece("B", 1880, 600)])
    assert len(result.blanks) == 1
    blank = result.blanks[0]
    assert blank.length == 4000
    first, second = blank.placements
    assert first.start == cat.TRIM_MM
    assert second.start == first.start + first.length + cat.TRIM_MM + cat.KERF_MM + cat.TRIM_MM


def test_blank_shrinks_to_shortest_that_fits():
    assert nest([Piece("A", 2400, 620)]).blanks[0].length == 3000
    assert nest([Piece("A", 2981, 620)]).blanks[0].length == 4000  # 2981 + 2 x 10 trim > 3000


def test_deep_pieces_go_on_wide_blanks_separately():
    result = nest([Piece("A", 1500, 900), Piece("B", 1500, 620)])
    assert sorted(b.width for b in result.blanks) == [620, 900]


def test_waste_is_reported_per_mille():
    result = nest([Piece("A", 3000 - 2 * cat.TRIM_MM, 620)])
    assert result.waste_permille == 1000 - (2980 * 620 * 1000) // (3000 * 620)


@settings(max_examples=150, deadline=None)
@given(
    st.lists(
        st.tuples(st.integers(300, cat.MAX_PIECE_MM), st.sampled_from([450, 600, 620, 700, 900])),
        min_size=1,
        max_size=6,
    )
)
def test_every_piece_is_placed_once_without_overlap(specs):
    cut = [Piece(chr(65 + i), length, depth) for i, (length, depth) in enumerate(specs)]
    result = nest(cut)
    placed = [p.name for b in result.blanks for p in b.placements]
    assert sorted(placed) == sorted(p.name for p in cut)
    for b in result.blanks:
        assert b.length in cat.BLANK_LENGTHS
        assert b.used <= b.length
        for p in b.placements:
            assert p.depth <= b.width
        for a, c in zip(b.placements, b.placements[1:], strict=False):
            assert c.start >= a.start + a.length + 2 * cat.TRIM_MM + cat.KERF_MM
    assert 0 <= result.waste_permille < 1000
