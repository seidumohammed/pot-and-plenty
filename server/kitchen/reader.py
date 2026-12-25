"""Reading one ingredient line, such as "2 onions, finely chopped".

The main rule: every word before the first comma must be understood.
If one is not, the reader asks. It does not guess.
"""

import re
from dataclasses import dataclass, replace
from fractions import Fraction

from .amounts import VAGUE, is_unclear, number_words, take_number, tidy
from .foods import Food, load_foods
from .units import (
    CONTAINERS,
    MEASURED,
    ONE_IF_ALONE,
    SMALLER_UNITS,
    UNIT_OF,
)
from .words import plain, singular, tokens

READ = "read"
ASK = "ask"
HEADING = "heading"
# The person chose to keep the line in their own words.
KEPT = "kept"

LONGEST_LINE = 200
LARGEST_AMOUNT = 100_000
LONGEST_DECIMAL = 10_000

# Words that describe a food without changing what you buy.
DESCRIBES = set(
    """
    large medium small big little fat thin thick thumb sized size heaped
    level rounded scant generous good packed whole ripe firm fresh raw
    dry frozen lean chopped sliced diced grated minced crushed crumbled
    shredded cubed peeled deveined halved quartered torn beaten melted
    softened toasted sifted rinsed drained soaked trimmed washed pitted
    stoned deseeded squeezed cracked ready
    rolled skinless boneless skin bone free range organic unwaxed
    quality mixed colour color piece cold warm hot
    optional extra each strong
    """.split()
)
# "Dried basil" is not basil, and dried beans are not tinned beans.
FINE_WHEN_DRIED = {"Rice, pasta and grains", "Baking", "Spices"}
FINE_WHEN_TINNED = {"Tins and jars"}
# "Basil leaf" is basil, but a grape leaf is not a grape.
CUTS = {
    "leaf": {"Fresh herbs"},
    "fillet": {"Meat and fish"},
    "loin": {"Meat and fish"},
    "dried": FINE_WHEN_DRIED,
    "dry": FINE_WHEN_DRIED,
    "tinned": FINE_WHEN_TINNED,
    "canned": FINE_WHEN_TINNED,
}
# After the comma, these mean a different thing to buy.
CHANGES_THE_FOOD = {"cooked", "tinned", "canned", "dried"}

# From one of these words on, the line is only giving advice.
ADVICE = set(
    """
    for with to such plus about until in from at mixed dissolved as if
    including preferably cut on weighing
    """.split()
)

# A unit can follow the food: "3 garlic cloves", "2 celery sticks".
AFTER_FOOD = {"clove", "stick", "slice", "sprig", "sheet", "head"}

# Tomatoes in a tin are bought differently from fresh ones.
WHEN_TINNED = {"tomato": "chopped tomatoes"}
WHEN_LOOSE = {"chopped tomatoes": "tomato"}
# "1 tsp pepper" is the spice. "1 pepper" is the vegetable.
WHEN_A_PINCH = {"pepper": "black pepper"}
PINCHES = {"", "tsp", "tbsp", "pinch", "dash"}
# "2 cups chicken" means cooked meat, not a whole bird.
SOLD_WHOLE = {"whole chicken": {"piece", "g", "kg", "lb"}}

SQUEEZED = re.compile(
    r"(?:(?:the|finely|grated|freshly|squeezed) )*"
    r"(?:zest|juice|rind)(?: (?:and|&) (?:zest|juice|rind))? of "
)
LENGTH = re.compile(r"(?:cm|mm|inch(?:es)?|in|\")\b[\s-]*")
WORD = re.compile(r"([a-z]+)\.?\s*(?:of\b\s*)?")


@dataclass(frozen=True)
class Reading:
    """What we understood from one line, beside the line itself."""

    text: str
    status: str
    amount: Fraction | None = None
    unit: str = ""
    food: Food | None = None
    note: str = ""
    # The size of one tin or packet, such as (400, "g").
    pack: tuple | None = None
    # What to tell the person when we have to ask.
    question: str = ""


def _ask(text, question):
    return Reading(text=text, status=ASK, question=question)


def _is_sensible(amount):
    return (
        0 < amount <= LARGEST_AMOUNT and amount.denominator <= LONGEST_DECIMAL
    )


def _is_heading(text):
    if any(c.isdigit() for c in text):
        return False
    return (
        text.endswith(":")
        or text.lower().startswith(("for the ", "to serve"))
        or (text.isupper() and len(text.split()) > 1)
    )


def _lift_brackets(text):
    """Take "(400 g)" out of the line. Return (line, brackets)."""
    inside = re.findall(r"\(([^()]*)\)", text)
    outside = re.sub(r"\([^()]*\)", " ", text)
    return " ".join(outside.split()).replace(" ,", ","), inside


def _take_unit(text):
    """Return (unit, rest), skipping words such as "heaped"."""
    rest = text
    while match := WORD.match(rest):
        word = singular(plain(match[1]))
        after = rest[match.end() :]
        if word in UNIT_OF:
            return UNIT_OF[word], after
        if word not in DESCRIBES:
            break
        rest = after.lstrip("- ")
    return "", text


def _take_measure(text):
    """Return (amount, unit, rest) for a weight or a volume."""
    amount, rest = take_number(text)
    if amount is None:
        return None, "", text
    match = WORD.match(rest)
    unit = UNIT_OF.get(singular(match[1])) if match else None
    if unit not in MEASURED:
        return None, "", text
    return amount, unit, rest[match.end() :].lstrip("- ")


def _take_amount(text):
    """Return (amount, unit, pack, rest) from the start of a line."""
    amount, unit, rest = _take_measure(text)
    if amount is not None:
        return _after_measure(amount, unit, rest)

    amount, rest = take_number(text)
    if amount is None:
        unit, rest = _take_unit(text)
        if unit in ONE_IF_ALONE:
            return Fraction(1), unit, None, rest
        return None, "", None, text

    if length := LENGTH.match(rest):
        # "2.5 cm piece of ginger" is one piece.
        unit, rest = _take_unit(rest[length.end() :])
        return Fraction(1), unit, None, rest

    # "2 x 400 g tins" and "1 400 ml can".
    rest = packed = re.sub(r"^[x×]\s+|^[x×](?=\d)", "", rest)
    size, size_unit, after = _take_measure(packed)
    if size is not None:
        unit, after = _take_unit(after)
        return amount, unit, (size, size_unit), after

    unit, rest = _take_unit(rest)
    if unit in MEASURED:
        amount, unit, rest = _add_second(amount, unit, rest)
    return amount, unit, None, rest


def _after_measure(amount, unit, rest):
    container, after = _take_unit(rest)
    if container in CONTAINERS:
        # "400 g tin of tomatoes" is one tin.
        return Fraction(1), container, (amount, unit), after
    amount, unit, rest = _add_second(amount, unit, rest)
    if rest.startswith("/"):
        # "225 g/8 oz flour" says the same amount twice.
        _, _, rest = _take_measure(rest[1:].lstrip())
        _, _, rest = _take_measure(rest)
    return amount, unit, None, rest


def _add_second(amount, unit, rest):
    """Join "1 lb 2 oz" and "1 tbsp plus 1 tsp" into one amount."""
    second = re.sub(r"^(?:plus|and|\+)\s+", "", rest)
    more, smaller, after = _take_measure(second)
    times = SMALLER_UNITS.get((unit, smaller))
    if more is None or times is None:
        return amount, unit, rest
    return amount * times + more, smaller, after


def _describes(word, food):
    if word in CUTS:
        return food.aisle in CUTS[word]
    # Words such as "finely" and "roughly".
    return word in DESCRIBES or (word.endswith("ly") and len(word) > 4)


def _match_food(phrase, foods):
    """Return (food, unit after it), or None if a word is unknown."""
    words = tokens(phrase)
    found = foods.find(words)
    if not found:
        return None
    food, start, end = found
    if not all(_describes(word, food) for word in words[:start]):
        return None
    unit = ""
    for place, word in enumerate(words[end:], start=end):
        if word in ADVICE:
            # "2 eggs plus 1 yolk" adds more. "Plus extra" does not.
            more = words[place + 1 : place + 2]
            if word == "plus" and more and more[0][0].isdigit():
                return None
            break
        if UNIT_OF.get(word) in AFTER_FOOD and not unit:
            unit = UNIT_OF[word]
        elif not _describes(word, food):
            return None
    return food, unit


def _names_two_foods(phrase, foods):
    parts = re.split(r"\s+(?:and|&)\s+", phrase)
    return len(parts) > 1 and all(foods.find(tokens(part)) for part in parts)


def _split_phrase(rest, foods):
    """Return (words about the food, note after the comma)."""
    first, _, after = rest.partition(",")
    # "Skinless, boneless chicken" has its comma before the food.
    if after and not foods.find(tokens(first)):
        second, _, later = after.partition(",")
        return f"{first} {second}", later.strip()
    return first.strip(), after.strip()


def read_line(text, foods=None):
    """Read one ingredient line."""
    foods = foods or load_foods()
    text = " ".join(text.split())
    if len(text) > LONGEST_LINE:
        return _ask(text, "This line is too long. Split it up.")
    if _is_heading(text):
        return Reading(text=text, status=HEADING)

    line, brackets = _lift_brackets(tidy(text))
    line = line.lstrip("-*\u2022 ")
    squeezed = SQUEEZED.match(line)
    if squeezed:
        line = line[squeezed.end() :]
    vague = VAGUE.match(line)
    if vague:
        line = line[vague.end() :]
        _, line = _take_unit(line)
    if is_unclear(line):
        return _ask(text, "Write the amount without a dot or comma.")
    try:
        amount, unit, pack, rest = _take_amount(number_words(line))
    except ZeroDivisionError:
        return _ask(text, "We could not read the amount.")
    if amount is not None and not _is_sensible(amount):
        return _ask(text, "Check the amount.")

    phrase, note = _split_phrase(rest, foods)
    if _names_two_foods(phrase, foods):
        return _ask(text, "This names two foods. Put each on its own line.")
    second_amount, second_rest = take_number(
        re.sub(r"^(?:plus|and|\+) ", "", note)
    )
    if second_amount and foods.find(tokens(second_rest)):
        return _ask(
            text, "This looks like two lines. Put each on its own line."
        )

    match, other = _match_food(phrase, foods), ""
    if not match and " or " in phrase:
        phrase, other = phrase.split(" or ", 1)
        match = _match_food(phrase, foods)
    if not match and unit:
        # "4 cloves" is the spice, not a unit of something.
        match = _match_food(f"{unit} {phrase}", foods)
        unit = "" if match else unit
    if not match:
        return _ask(text, _why_not(phrase, foods))
    food, unit_after = match

    if unit == "clove" and food.name != "garlic":
        return _ask(text, "Cloves of what? We only know garlic.")
    unit = unit or unit_after
    if amount is None:
        unit = ""
    elif not unit:
        unit = "piece"
    if unit == "tin":
        food = foods[WHEN_TINNED.get(food.name, food.name)]
    elif unit == "piece":
        food = foods[WHEN_LOOSE.get(food.name, food.name)]
    elif unit in PINCHES:
        food = foods[WHEN_A_PINCH.get(food.name, food.name)]
    if unit and unit not in SOLD_WHOLE.get(food.name, {unit}):
        return _ask(text, f"This may not be the same as {food.name}.")
    changed = CHANGES_THE_FOOD & set(tokens(note))
    if any(not _describes(word, food) for word in changed):
        return _ask(text, f"This may not be the same as {food.name}.")

    pack = pack or _pack_from(brackets, unit)
    if pack and pack == _pack_from(brackets, unit):
        brackets = brackets[1:]
    notes = [_squeezed_note(squeezed), note, *brackets]
    if other:
        notes.append(f"or {other}")
    return Reading(
        text=text,
        status=READ,
        amount=amount,
        unit=unit,
        food=food,
        note=", ".join(part for part in notes if part),
        pack=pack,
    )


def _squeezed_note(squeezed):
    """Turn "finely grated zest and juice of" into a short note."""
    if not squeezed:
        return ""
    parts = re.findall(r"zest|juice|rind", squeezed[0])
    return "for the " + " and ".join(parts)


def _pack_from(brackets, unit):
    """Read the size in "1 (400 g) tin"."""
    if unit in CONTAINERS and unit != "piece" and brackets:
        size, size_unit, rest = _take_measure(brackets[0].strip())
        if size and not rest:
            return size, size_unit
    return None


def _why_not(phrase, foods):
    if not phrase.strip():
        return "Which food is this?"
    words = tokens(phrase)
    # The last word usually names the thing: oat milk is a milk.
    for start in range(len(words) - 1, -1, -1):
        found = foods.find(words[start:])
        if found:
            return (
                "We do not know every word here. "
                f"The closest food is {found[0].name}."
            )
    return "We do not know this food yet."


def read_as_own(text):
    """Keep a line in the person's words, but read its amount.

    "200 ml oat milk" can then still be doubled. If the line holds
    more than one number, we cannot tell which to change, so the
    whole line stays as it is.
    """
    text = " ".join(text.split())
    whole = Reading(
        text=text, status=KEPT, food=Food(text[:LONGEST_LINE], "Other")
    )
    line, _ = _lift_brackets(tidy(text))
    try:
        amount, unit, pack, rest = _take_amount(number_words(line))
    except ZeroDivisionError:
        return whole
    name, _, note = (part.strip() for part in rest.partition(","))
    if (
        amount is None
        or not _is_sensible(amount)
        or not name
        or any(c.isdigit() for c in rest)
        or is_unclear(line)
    ):
        return whole
    return replace(
        whole,
        amount=amount,
        unit=unit or "piece",
        food=Food(name, "Other"),
        note=note,
        pack=pack,
    )


def read_lines(text, foods=None):
    """Read pasted text, one ingredient on each line."""
    return [
        read_line(line, foods) for line in text.splitlines() if line.strip()
    ]
