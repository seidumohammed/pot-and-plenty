"""Turning text into plain, singular words that can be compared."""

import re
import unicodedata

IRREGULAR = {
    "leaves": "leaf",
    "halves": "half",
    "loaves": "loaf",
    "chillies": "chilli",
    "chilies": "chili",
    "chiles": "chile",
}
# Words that end in s but are already singular.
ALREADY_SINGULAR = ("ss", "us", "is")

TOKEN = re.compile(r"\d+(?:[./]\d+)?|[a-z]+")


def plain(text):
    """Lower case, without accents or apostrophes."""
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub("['\u2019]", "", text)


def singular(word):
    """Give the singular of an English kitchen word."""
    if word in IRREGULAR:
        return IRREGULAR[word]
    if len(word) < 4 or word.endswith(ALREADY_SINGULAR):
        return word
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith(("oes", "ches", "shes", "sses", "xes")):
        return word[:-2]
    return word.removesuffix("s")


PLURALS = {
    "leaf": "leaves",
    "loaf": "loaves",
    "chilli": "chillies",
}
# Foods whose name does not change when there are two.
SAME_PLURAL = {
    "corn on the cob",
    "garlic",
    "goat meat",
    "pak choi",
    "star anise",
    "chopped tomatoes",
}


def plural(name):
    """Give the plural of a food, such as "bay leaves"."""
    if name in SAME_PLURAL:
        return name
    start, space, last = name.rpartition(" ")
    if last in PLURALS:
        last = PLURALS[last]
    elif last.endswith("y") and last[-2:-1] not in set("aeiou"):
        last = last[:-1] + "ies"
    elif last in ("potato", "tomato", "mango") or last.endswith(
        ("s", "x", "ch", "sh")
    ):
        last += "es"
    else:
        last += "s"
    return start + space + last


def tokens(text):
    """Split text into singular words, leaving out "of"."""
    found = TOKEN.findall(plain(text))
    return [singular(word) for word in found if word != "of"]
