"""Working out what an ingredient weighs, and saying how."""

from dataclasses import dataclass
from fractions import Fraction

from .units import GRAMS, METRIC, MILLILITRES

FRACTIONS = {
    Fraction(1, 2): "½",
    Fraction(1, 3): "⅓",
    Fraction(2, 3): "⅔",
    Fraction(1, 4): "¼",
    Fraction(3, 4): "¾",
    Fraction(1, 8): "⅛",
    Fraction(3, 8): "⅜",
    Fraction(5, 8): "⅝",
    Fraction(7, 8): "⅞",
}
PLURALS = {
    "bunch": "bunches",
    "pinch": "pinches",
    "dash": "dashes",
    "splash": "splashes",
    "loaf": "loaves",
}
NEVER_PLURAL = {"g", "kg", "oz", "lb", "ml", "cl", "l", "fl oz"} | {
    "tsp",
    "tbsp",
}


@dataclass(frozen=True)
class Weight:
    """A weight in grams, and the sum that gave it."""

    grams: Fraction
    # False when a typical weight was used.
    exact: bool
    sum: str


def weigh(reading, system=METRIC):
    """Return the Weight of a reading, or None if we cannot know."""
    amount, unit = reading.amount, reading.unit
    if amount is None:
        return None
    if unit in GRAMS:
        grams = amount * GRAMS[unit]
        return Weight(grams, True, write_amount(amount, unit))
    if reading.pack:
        size, size_unit = reading.pack
        if size_unit not in GRAMS:
            return None
        each = size * GRAMS[size_unit]
        return _times(amount, unit, each, exact=True)

    known = reading.food.weights
    if unit in MILLILITRES[system]:
        per_ml = reading.food.grams_per_ml()
        if per_ml is None:
            return None
        # A cup is not the same size in every country, so the weight
        # of one is worked out from the millilitres it holds.
        each = MILLILITRES[system][unit] * per_ml
        return _times(amount, unit, each)
    if unit in known:
        return _times(amount, unit, known[unit])
    return None


def _times(amount, unit, each, exact=False):
    how = f"{write_amount(amount, unit)} × {write_grams(each)}"
    return Weight(amount * each, exact, how)


def write_number(value):
    """Write 3/2 as 1½. Other numbers get up to two decimals."""
    whole, part = divmod(value, 1)
    if part in FRACTIONS:
        return f"{int(whole) or ''}{FRACTIONS[part]}"
    return f"{float(value):.2f}".rstrip("0").rstrip(".")


def write_amount(amount, unit):
    """Write an amount with its unit, such as "2 tins"."""
    number = write_number(amount)
    if unit in ("", "piece"):
        return number
    if amount > 1 and unit not in NEVER_PLURAL:
        unit = PLURALS.get(unit, f"{unit}s")
    return f"{number} {unit}"


def write_grams(grams):
    """Write a weight the way a kitchen scale would show it."""
    if grams >= 1000:
        return f"{float(grams / 1000):.2f}".rstrip("0").rstrip(".") + " kg"
    if grams >= 10:
        return f"{int(grams + Fraction(1, 2))} g"
    return f"{float(grams):.1f}".removesuffix(".0") + " g"
