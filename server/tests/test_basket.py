"""Tests for adding a week of meals into one shopping list."""

from fractions import Fraction
from functools import cache

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from kitchen.basket import LIQUIDS, Use, make_basket
from kitchen.foods import load_foods
from kitchen.reader import HEADING, read_as_own, read_line
from kitchen.units import METRIC, US
from seed.load import sample_recipes


@cache
def read(line):
    # A star marks a line kept in the person's own words.
    return read_as_own(line[1:]) if line[0] == "*" else read_line(line)


def use(line, factor=1, system=METRIC, meal="Meal"):
    return Use(meal, read(line), Fraction(factor), system)


def bought(*lines):
    """Return each food and its amount, as the list shows it."""
    uses = [use(*x) if isinstance(x, tuple) else use(x) for x in lines]
    return {line.name: line.words for line in make_basket(uses).lines}


def test_the_example_in_the_plan():
    uses = [
        use("2 onions", 1, meal="Curry"),
        use("1 onion, finely chopped", Fraction(3, 6), meal="Soup"),
        use("220 g onions", 1, meal="Stew"),
    ]
    [line] = make_basket(uses).lines
    [total] = line.totals
    assert (line.words, line.name) == ("about 5", "onions")
    assert [(s.meal, s.words) for s in total.shares] == [
        ("Curry", "2"),
        ("Soup", "½"),
        ("Stew", "about 2"),
    ]
    assert total.shares[2].how == "220 g, at 110 g each"
    assert total.rounded
    assert total.need_words == "4½"


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        # The same unit, or units that convert exactly.
        (["2 eggs", "3 eggs"], {"eggs": "5"}),
        (["800 g beef", "1 kg beef"], {"beef": "1.8 kg"}),
        (["2 tbsp olive oil", "100 ml olive oil"], {"olive oil": "130 ml"}),
        (["3 tsp paprika"], {"paprika": "1 tbsp"}),
        # A cup is turned into grams for foods sold by weight.
        (["1 cup flour", "200 g flour"], {"plain flour": "about 340 g"}),
        (["1 cup milk"], {"milk": "250 ml"}),
        ([("1 cup milk", 1, US)], {"milk": "240 ml"}),
        # With no weight for a food, the amounts stay apart.
        (
            ["500 g chicken breast", "4 chicken breasts"],
            {"chicken breasts": "4 plus 500 g"},
        ),
        (["2 cups dill"], {"dill": "2 cups"}),
        # Tins count as tins, and different sizes stay apart.
        (
            ["1 (400 g) tin chickpeas", ("1 (400 g) tin chickpeas", 2)],
            {"chickpeas": "3 × 400 g tins"},
        ),
        (
            ["1 (400 g) tin chickpeas", "1 (200 g) tin chickpeas"],
            {"chickpeas": "1 × 200 g tin plus 1 × 400 g tin"},
        ),
        # Similar names are not the same food.
        (
            ["2 onions", "2 spring onions", "200 ml milk", "*200 ml oat milk"],
            {
                "onions": "2",
                "spring onions": "2",
                "milk": "200 ml",
                "oat milk": "200 ml",
            },
        ),
        (["*200 ml oat milk", "*1 l Oat Milk"], {"oat milk": "1.2 l"}),
        # Three halves need two whole ones, not three.
        ([("1 lemon", Fraction(1, 2))] * 3, {"lemons": "2"}),
        (["salt to taste"], {"salt": ""}),
        (["1 tsp salt", "salt to taste"], {"salt": "1 tsp"}),
    ],
)
def test_lines_are_added_or_kept_apart(lines, expected):
    assert bought(*lines) == expected


def test_nothing_is_dropped_in_silence():
    basket = make_basket(
        [
            use("1 cup zorp"),
            use("500 ml water"),
            use("1 tsp salt"),
            use("salt to taste"),
        ]
    )
    assert [share.asked for share in basket.unclear] == ["1 cup zorp"]
    assert [line.name for line in basket.at_home] == ["water"]
    [salt] = basket.lines
    assert [share.asked for share in salt.unmeasured] == ["salt to taste"]


def test_the_list_follows_the_shop():
    uses = [use("1 l milk"), use("2 onions"), use("*1 kg zorp"), use("1 egg")]
    names = [name for name, _ in make_basket(uses).aisles]
    assert names == ["Vegetables", "Dairy and eggs", "Other"]


def test_every_liquid_is_a_food_we_know():
    assert set(load_foods().foods) >= LIQUIDS


# Made-up weeks: lines from the sample recipes, plus awkward ones, for
# any number of people, with metric or US cups.
LINES = sorted(
    {
        line
        for recipe in sample_recipes()
        for line in recipe["ingredients"].splitlines()
    }
) + [
    "220 g onions",
    "1 cup chopped onion",
    "1/3 cup flour",
    "2 tbsp butter",
    "3 sticks celery",
    "1 cup celery",
    "1 cup zorp",
    "*200 ml oat milk",
    "2 lb potatoes",
    "1 oz butter",
]
FACTORS = st.builds(Fraction, st.integers(1, 50), st.integers(1, 12))
WEEKS = st.lists(
    st.builds(
        use, st.sampled_from(LINES), FACTORS, st.sampled_from([METRIC, US])
    ),
    max_size=25,
)


def needs(basket):
    """Return the exact need behind every amount on the list."""
    return {
        (line.name.removesuffix("s"), line.aisle, total.unit): total.need
        for line in (*basket.lines, *basket.at_home)
        for total in line.totals
    }


@settings(max_examples=300, deadline=None)
@given(WEEKS, st.randoms())
def test_the_order_of_meals_changes_nothing(uses, random):
    first = make_basket(uses)
    mixed = list(uses)
    random.shuffle(mixed)
    second = make_basket(mixed)
    assert needs(first) == needs(second)
    assert [(x.name, x.words) for x in first.lines] == [
        (x.name, x.words) for x in second.lines
    ]


@settings(max_examples=300, deadline=None)
@given(WEEKS)
def test_there_is_always_enough_and_never_far_too_much(uses):
    basket = make_basket(uses)
    for line in (*basket.lines, *basket.at_home):
        for total in line.totals:
            assert total.buy >= total.need > 0
            # The shares on the page really do add up to the total.
            assert sum(s.amount for s in total.shares) == total.need
            if total.unit in ("g", "ml"):
                assert total.buy - total.need < max(50, total.need / 20)
            elif total.unit not in ("tsp", "tbsp", "cup"):
                assert total.buy - total.need < 1


@settings(max_examples=300, deadline=None)
@given(WEEKS)
def test_every_ingredient_is_somewhere_on_the_page(uses):
    basket = make_basket(uses)
    shown = len(basket.unclear) + sum(
        len(line.unmeasured) + sum(len(t.shares) for t in line.totals)
        for line in (*basket.lines, *basket.at_home)
    )
    assert shown == sum(use.reading.status != HEADING for use in uses)


@settings(max_examples=200, deadline=None)
@given(st.sampled_from(LINES), FACTORS, FACTORS)
def test_cooking_twice_is_the_same_as_cooking_once_for_more(line, a, b):
    twice = make_basket([use(line, a), use(line, b)])
    once = make_basket([use(line, a + b)])
    assert needs(twice) == needs(once)
