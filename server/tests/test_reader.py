"""Tests for reading one ingredient line."""

import hashlib
from fractions import Fraction
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from kitchen.reader import ASK, HEADING, READ, read_line, read_lines
from tools.score import score

LINES = Path(__file__).parent / "lines"
LOCKED = "4fdffd1053a83af6ac8cbbe63ceebae41eb6ae11552a128110cc24f693ecc407"


def read(text):
    r = read_line(text)
    assert r.status == READ, r.question
    return r.amount, r.unit, r.food.name


@pytest.mark.parametrize("name", ["practice.txt", "locked.txt"])
def test_every_checked_line_is_still_right(name):
    _, asked, wrong = score(LINES / name)
    assert asked == []
    assert wrong == []


def test_the_locked_answers_have_not_been_edited():
    data = (LINES / "locked.txt").read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(data).hexdigest() == LOCKED


def test_a_tin_is_one_tin_and_not_400():
    r = read_line("1 (400 g) tin chopped tomatoes")
    assert (r.amount, r.unit, r.pack) == (1, "tin", (400, "g"))


@pytest.mark.parametrize(
    "line",
    [
        "2 cups oat milk",
        "200g vegan butter",
        "1 cup almond milk",
        "100g onion rings",
        "1 cup chicken soup",
        "100g grape leaves",
        "2 tbsp dried parsley",
        "1 cup dried chickpeas",
        "1 cup rice, cooked",
        "2 cups chicken, shredded",
        "1 tbsp onion salt",
    ],
)
def test_similar_foods_are_never_mixed_up(line):
    assert read_line(line).status == ASK


@pytest.mark.parametrize(
    "line",
    [
        "3 onions 2 carrots",
        "2 eggs, 3 onions",
        "2 eggs plus 1 yolk",
        "1 egg, plus 1 egg yolk",
        "salt and pepper",
        "1 onion 200g",
    ],
)
def test_nothing_is_dropped_in_silence(line):
    assert read_line(line).status == ASK


@pytest.mark.parametrize(
    "line", ["1/0 cup milk", "0 onions", "1.000 g flour", "9999999 onions"]
)
def test_strange_amounts_are_questioned(line):
    assert read_line(line).status == ASK


def test_pepper_can_be_a_spice_or_a_vegetable():
    assert read("1 tsp pepper") == (1, "tsp", "black pepper")
    assert read("1 pepper") == (1, "piece", "pepper")


def test_capital_t_is_a_tablespoon():
    assert read("1 T sugar") == (1, "tbsp", "sugar")
    assert read("1 t sugar") == (1, "tsp", "sugar")


def test_the_question_names_the_closest_food():
    question = read_line("2 cups oat milk").question
    assert question.endswith("The closest food is milk.")


def test_the_original_words_are_kept():
    line = "2 Onions,  finely chopped"
    assert read_line(line).text == "2 Onions, finely chopped"


def test_headings_and_blank_lines():
    found = read_lines("For the sauce:\n\n2 onions\n")
    assert [r.status for r in found] == [HEADING, READ]


@given(st.text(max_size=300))
def test_no_text_can_crash_the_reader(text):
    read_line(text)


@given(
    st.integers(0, 50),
    st.sampled_from(["", "1/2", "1/3", "3/4", "2/3", "1/8"]),
    st.sampled_from(["cup", "tbsp", "tsp"]),
)
def test_any_fraction_is_read_exactly(whole, part, unit):
    amount = whole + Fraction(part or 0)
    if amount:
        text = f"{whole or ''} {part}".strip()
        expected = (amount, unit, "plain flour")
        assert read(f"{text} {unit} flour") == expected


@given(st.integers(1, 40), st.integers(1, 40))
def test_a_range_gives_enough(low, high):
    amount, _, _ = read(f"{low}-{high} carrots")
    assert amount == max(low, high)
