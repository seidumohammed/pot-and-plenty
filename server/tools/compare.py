"""Score the ingredient-parser-nlp library on the same lines.

The library gives a food name in its own words, so we look that name up
in our food list. Without this step it could never match our answers.
Install it in an environment of its own, then run from server:
    python -m tools.compare tests/lines/practice.txt
"""

import sys
from fractions import Fraction

from ingredient_parser import parse_ingredient

from kitchen.foods import load_foods
from kitchen.reader import AFTER_FOOD, WHEN_TINNED
from kitchen.units import (
    CONTAINERS,
    MEASURED,
    SMALLER_UNITS,
    UNIT_OF,
)
from kitchen.words import tokens
from tools.score import score, show

FOODS = load_foods()
ALSO_UNITS = AFTER_FOOD | {"nest"}


def _units(amount):
    words = tokens(str(amount.unit))
    return [UNIT_OF[w] for w in words if w in UNIT_OF]


def _unit(amount):
    return (_units(amount) or ["piece"])[-1]


def _amounts(parsed):
    """Give every amount, opening up joined ones such as 1 lb 2 oz."""
    for amount in parsed.amount:
        if hasattr(amount, "amounts"):
            yield from amount.amounts
        else:
            yield amount


def library_answer(line):
    """Return the library's answer in the same form as ours."""
    parsed = parse_ingredient(line, string_units=True)
    if not parsed.name:
        return None
    # It may offer more than one food. Take its first, as we do.
    found = FOODS.find(tokens(parsed.name[0].text))
    if not found:
        return None
    food = found[0].name
    amounts = list(_amounts(parsed))
    if not amounts:
        return None, "", food
    # Prefer "1 tin" to the 400 g inside it, as our answers do.
    best = next(
        (a for a in amounts if _unit(a) in CONTAINERS - {"piece"}),
        amounts[0],
    )
    value = best.quantity_max
    if _unit(best) in CONTAINERS and MEASURED & set(_units(best)):
        # It gives "300 ml pot" as 300. We count that as one pot.
        value = 1
    if not isinstance(value, (int, float, Fraction)):
        return None, "", food
    unit = _unit(best)
    if unit == "piece":
        size = " ".join([parsed.size.text if parsed.size else "", line])
        unit = next(
            (u for w in tokens(size) if (u := UNIT_OF.get(w)) in ALSO_UNITS),
            unit,
        )
    if len(amounts) > 1:
        # "2 cups plus 2 tablespoons" is one amount in our answers.
        smaller = _unit(amounts[1])
        if times := SMALLER_UNITS.get((unit, smaller)):
            value = value * times + amounts[1].quantity_max
            unit = smaller
    if unit in tokens(food):
        # A cinnamon stick is one piece, not a stick of something.
        unit = "piece"
    if unit == "tin":
        food = WHEN_TINNED.get(food, food)
    return Fraction(value).limit_denominator(100), unit, food


def main():
    """Print the library's score on one file of lines."""
    right, asked, wrong = score(sys.argv[1], library_answer)
    total = len(right) + len(asked) + len(wrong)
    print(f"Library right: {len(right)} of {total}")
    print(f"Gave no food we know: {len(asked)}")
    print(f"Different answer: {len(wrong)}")
    for line, expected, got in [*asked, *wrong]:
        print(f"  {line}: expected {show(expected)}, got {show(got)}")


if __name__ == "__main__":
    main()
