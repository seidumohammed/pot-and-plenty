"""Units of measure, and how much each one holds."""

from fractions import Fraction

METRIC = "metric"
US = "us"

# Every spelling we accept, in the singular, and the unit it means.
SPELLINGS = {
    "g": "g gram gramme gm gr",
    "kg": "kg kilo kilogram kilogramme",
    "oz": "oz ozs ounce",
    "lb": "lb lbs pound",
    "ml": "ml millilitre milliliter",
    "cl": "cl centilitre centiliter",
    "l": "l litre liter ltr",
    "fl oz": "floz",
    "tsp": "tsp teaspoon",
    "tbsp": "tbsp tablespoon tblsp tbs",
    "cup": "cup",
    "pint": "pint",
    "clove": "clove",
    "stick": "stick stalk rib",
    "slice": "slice rasher",
    "sprig": "sprig",
    "bunch": "bunch",
    "head": "head bulb",
    "handful": "handful",
    "pinch": "pinch",
    "dash": "dash",
    "splash": "splash",
    "drizzle": "drizzle",
    "knob": "knob",
    "nest": "nest",
    "loaf": "loaf",
    "sheet": "sheet",
    "tin": "tin can",
    "jar": "jar",
    "packet": "packet pack package sachet bag box",
    "tub": "tub pot carton",
    "bottle": "bottle",
    "piece": "piece thumb ball block fillet",
}
UNIT_OF = {
    spelling: unit
    for unit, spellings in SPELLINGS.items()
    for spelling in spellings.split()
}

# Things you pick up whole. "400 g tin" means one tin of 400 g.
CONTAINERS = {
    "tin",
    "jar",
    "packet",
    "tub",
    "bottle",
    "sheet",
    "loaf",
    "piece",
    "bunch",
}
# "Handful of basil" means one handful, even with no number.
ONE_IF_ALONE = {
    "handful",
    "pinch",
    "dash",
    "splash",
    "drizzle",
    "knob",
    "bunch",
}

GRAMS = {
    "g": Fraction(1),
    "kg": Fraction(1000),
    "oz": Fraction("28.349523125"),
    "lb": Fraction("453.59237"),
}
_US_CUP = Fraction("236.5882365")
MILLILITRES = {
    METRIC: {
        "ml": Fraction(1),
        "cl": Fraction(10),
        "l": Fraction(1000),
        "fl oz": Fraction("28.4130625"),
        "tsp": Fraction(5),
        "tbsp": Fraction(15),
        "cup": Fraction(250),
        "pint": Fraction("568.26125"),
    },
    US: {
        "ml": Fraction(1),
        "cl": Fraction(10),
        "l": Fraction(1000),
        "fl oz": _US_CUP / 8,
        "tsp": _US_CUP / 48,
        "tbsp": _US_CUP / 16,
        "cup": _US_CUP,
        "pint": _US_CUP * 2,
    },
}
MEASURED = set(GRAMS) | set(MILLILITRES[METRIC])

# For lines such as "1 lb 2 oz" and "1 tbsp plus 1 tsp".
SMALLER_UNITS = {
    ("kg", "g"): 1000,
    ("l", "ml"): 1000,
    ("lb", "oz"): 16,
    ("cup", "tbsp"): 16,
    ("cup", "tsp"): 48,
    ("tbsp", "tsp"): 3,
}
