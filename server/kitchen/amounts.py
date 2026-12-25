"""Reading the amount at the start of an ingredient line."""

import re
from fractions import Fraction

VULGAR = {
    "½": "1/2",
    "⅓": "1/3",
    "⅔": "2/3",
    "¼": "1/4",
    "¾": "3/4",
    "⅕": "1/5",
    "⅖": "2/5",
    "⅗": "3/5",
    "⅘": "4/5",
    "⅙": "1/6",
    "⅚": "5/6",
    "⅛": "1/8",
    "⅜": "3/8",
    "⅝": "5/8",
    "⅞": "7/8",
}
NUMBER_WORDS = (
    "one two three four five six seven eight nine ten eleven twelve"
).split()

# Checked in order, so longer phrases come first.
OPENINGS = [
    (r"half a dozen\b", "6"),
    (r"(?:(?:a|one) )?dozen\b", "12"),
    (r"(?:one|1) and a half\b", "3/2"),
    (r"three[ -]quarters(?: of)?(?: an?)?\b", "3/4"),
    (r"(?:(?:a|one) )?half(?: of)?(?: an?)?\b", "1/2"),
    (r"(?:(?:a|one) )?quarter(?: of)?(?: an?)?\b", "1/4"),
    (r"a couple(?: of)?\b", "2"),
    *(
        (rf"{word}\b", str(value))
        for value, word in enumerate(NUMBER_WORDS, start=1)
    ),
    (r"an?\b", "1"),
]
VAGUE = re.compile(r"(?:a few|a little|some|several)\b\s*")

NUMBER = r"(?:\d+ \d+/\d+|\d+/\d+|\d*\.\d+|\d+)"
# "2-3", "2 to 3" and "2 or 3" all mean "up to 3".
RANGE = re.compile(
    rf"({NUMBER})\s*(?:(?:-|to|or)\s*({NUMBER}))?(?![\d/])\s*-?\s*"
)


def tidy(text):
    """Write every number in the line the same way."""
    # A capital T is a tablespoon and a small t is a teaspoon.
    text = re.sub(r"(?<=\d)\s*T\b", " tbsp", text)
    text = re.sub(r"(?<=\d)\s*t\b", " tsp", text)
    text = text.lower().replace("\u2044", "/")
    text = re.sub(r"\b(?:fl\.? ?oz|fluid ounces?)\b", "floz", text)
    for sign, written in VULGAR.items():
        text = text.replace(sign, f" {written}")
    text = re.sub("[\u2012-\u2015]", "-", text)
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    text = re.sub(r"(?<=\d),(?=\d)", ".", text)
    text = re.sub(r"(?<=\d)\s*/\s*(?=\d)", "/", text)
    return " ".join(text.split())


def is_unclear(text):
    """Say if "1.000" could mean either one or one thousand."""
    return bool(re.search(r"\b\d{1,3}\.\d{3}\b", text))


def number_words(text):
    """Swap a number written in words at the start for digits."""
    for pattern, digits in OPENINGS:
        match = re.match(pattern, text)
        if match:
            return f"{digits} {text[match.end() :].lstrip()}"
    return text


def to_fraction(text):
    """Turn "1 1/2" into an exact fraction."""
    return sum((Fraction(part) for part in text.split()), Fraction(0))


def take_number(text):
    """Return (amount, rest). A range gives its larger number."""
    match = RANGE.match(text)
    if not match:
        return None, text
    values = [to_fraction(part) for part in match.groups() if part]
    return max(values), text[match.end() :]
