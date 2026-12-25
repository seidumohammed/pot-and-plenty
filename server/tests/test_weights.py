"""Tests for the food list, the weights and how they are written."""

from fractions import Fraction

import pytest

from kitchen.foods import load_foods
from kitchen.reader import read_line
from kitchen.units import US
from kitchen.weigh import weigh, write_amount, write_grams, write_number


def test_every_food_can_be_found_by_its_own_name():
    foods = load_foods()
    assert len(foods) >= 250
    for name in foods.foods:
        line = read_line(f"500 g {name}")
        assert line.food and line.food.name == name


@pytest.mark.parametrize(
    ("line", "grams", "exact"),
    [
        ("300 g onions", 300, True),
        ("2 onions", 220, False),
        ("3 garlic cloves", 9, False),
        ("2 x 400 g tins chopped tomatoes", 800, True),
        ("1 lb beef", Fraction("453.59237"), True),
        ("4 x 150g cod fillets", 600, True),
    ],
)
def test_weights(line, grams, exact):
    weight = weigh(read_line(line))
    assert (weight.grams, weight.exact) == (grams, exact)


def test_a_us_cup_holds_less_than_a_metric_cup():
    line = read_line("1 cup flour")
    assert weigh(line, US).grams == 125
    assert round(weigh(line).grams) == 132


def test_the_same_volume_weighs_differently_for_each_food():
    flour = weigh(read_line("1 cup flour"), US).grams
    sugar = weigh(read_line("1 cup sugar"), US).grams
    assert (flour, sugar) == (125, 200)


@pytest.mark.parametrize(
    "line",
    ["salt to taste", "1 cup egusi", "1 (400 ml) tin coconut milk"],
)
def test_an_unknown_weight_is_not_invented(line):
    assert weigh(read_line(line)) is None


def test_writing_numbers():
    assert write_number(Fraction(3, 2)) == "1½"
    assert write_number(Fraction(1, 2)) == "½"
    assert write_number(Fraction(12, 5)) == "2.4"
    assert write_amount(Fraction(2), "bunch") == "2 bunches"
    assert write_amount(Fraction(2), "tbsp") == "2 tbsp"
    assert write_grams(Fraction(1500)) == "1.5 kg"
    assert write_grams(Fraction("2.8")) == "2.8 g"
