"""Tests for changing how many people a recipe serves."""

from fractions import Fraction

import pytest
from hypothesis import given
from hypothesis import strategies as st

from kitchen.foods import load_foods
from kitchen.reader import KEPT, read_as_own, read_line
from kitchen.scale import COUNTED, scale, show


def shown(line, factor=1):
    item = show(read_line(line), Fraction(factor))
    return f"{item.amount} {item.name}".strip()


@pytest.mark.parametrize(
    ("line", "factor", "expected"),
    [
        ("2 onions", 2, "4 onions"),
        ("2 onions", Fraction(1, 2), "1 onion"),
        ("1 cup flour", Fraction(3, 2), "1½ cups plain flour"),
        ("500 g potatoes", 1, "500 g potatoes"),
        ("1.6 kg whole chicken", Fraction(1, 2), "800 g whole chicken"),
        ("700 ml milk", 2, "1.4 l milk"),
        ("2 (400 g) tins chickpeas", 1, "2 × 400 g tins chickpeas"),
        ("4 cod fillets", 1, "4 cod fillets"),
        ("salt to taste", 3, "salt"),
    ],
)
def test_amounts_read_naturally(line, factor, expected):
    assert shown(line, factor) == expected


@given(st.integers(1, 50), st.integers(1, 50))
def test_changing_servings_and_back_loses_nothing(before, after):
    start = read_line("1/3 cup sugar")
    there = scale(start, Fraction(after, before))
    back = scale(there, Fraction(before, after))
    assert back.amount == Fraction(1, 3)


def test_a_note_with_a_number_is_dropped_when_it_stops_being_true():
    line = read_line("2 sweet potatoes (about 400 g), cubed")
    assert show(line).note == "cubed, about 400 g"
    assert show(line, Fraction(2)).note == "cubed"


def test_a_line_kept_as_it_is_can_still_be_doubled():
    line = read_as_own("200 ml oat milk")
    item = show(line, Fraction(2))
    assert (line.status, item.amount, item.name) == (
        KEPT,
        "400 ml",
        "oat milk",
    )


def test_a_line_that_cannot_be_doubled_says_so():
    for reading in (
        read_as_own("3 onions 2 carrots"),
        read_line("3 onions 2 carrots"),
    ):
        assert show(reading, Fraction(2)).unchanged
        assert not show(reading).unchanged


def test_every_counted_food_is_on_the_list():
    assert all(load_foods().get(name) for name in COUNTED)
