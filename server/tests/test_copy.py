"""Tests for copying a recipe's ingredients."""

import html
import re
from fractions import Fraction

import pytest

from kitchen.reader import read_lines
from kitchen.scale import show
from seed.load import sample_recipes

from .test_recipes import add


def copied(client, address):
    page = client.get(address).text
    return html.unescape(re.search(r'data-copy="([^"]*)"', page)[1])


def test_the_copy_matches_the_servings_on_show(client):
    recipe = add(
        client,
        servings="2",
        ingredients="For the sauce:\n2 onions, chopped\nsalt to taste",
    ).location
    assert copied(client, recipe) == (
        "For the sauce:\n2 onions, chopped\nsalt to taste"
    )
    assert "3 onions, chopped" in copied(client, f"{recipe}?serves=3")


def test_typed_code_stays_inside_the_button(client):
    recipe = add(client, ingredients='2 eggs, "><script>x</script>').location
    assert "<script>x" not in client.get(recipe).text
    assert "<script>x" in copied(client, recipe)


@pytest.mark.parametrize("factor", [Fraction(1), Fraction(3, 4), Fraction(2)])
def test_a_copied_line_means_the_same_when_read_again(factor):
    for recipe in sample_recipes():
        for reading in read_lines(recipe["ingredients"]):
            shown = show(reading, factor)
            [again] = read_lines(shown.line)
            assert again.food == reading.food, shown.line
            assert again.status == reading.status, shown.line
            assert show(again).amount == shown.amount
