"""Changing a recipe to serve a different number of people."""

from dataclasses import dataclass, replace
from fractions import Fraction

from .reader import READ, Reading
from .units import MEASURED
from .weigh import write_amount, write_number
from .words import plural

# Foods written as "500 g potatoes", not "500 g potato".
COUNTED = {
    " ".join(name.split())
    for name in """
    onion, red onion, spring onion, shallot, leek, carrot, potato,
    sweet potato, parsnip, turnip, radish, tomato, cherry tomato,
    courgette, aubergine, red pepper, green pepper, yellow pepper,
    pepper, chilli, green bean, mushroom, bean sprout, plantain,
    olive, lemon, lime, orange, apple, banana, mango, strawberry,
    blueberry, raspberry, grape, pear, peach, egg, chicken breast,
    chicken thigh, chicken drumstick, chicken wing, sausage, prawn,
    mussel, lasagne sheet, egg noodle, rice noodle, breadcrumb,
    chocolate chip, raisin, sultana, dried apricot, date, almond,
    flaked almond, ground almond, walnut, cashew, peanut, pecan,
    pistachio, pine nut, sesame seed, sunflower seed, pumpkin seed,
    chia seed, chickpea, kidney bean, black bean, black-eyed bean,
    cannellini bean, butter bean, red lentil, green lentil, lentil,
    sardine, anchovy, caper, gherkin, pea, cumin seed, coriander seed,
    mustard seed, fennel seed, sun-dried tomato
    """.split(",")
}
HOLDS_MANY = MEASURED | {"tin", "jar", "packet", "tub", "handful", "bunch"}
# "4 cod" sounds like four whole fish.
SOLD_AS_FILLETS = {"cod", "salmon", "tilapia", "smoked mackerel"}


@dataclass(frozen=True)
class Item:
    """One ingredient, ready to show on a recipe page."""

    status: str
    text: str
    amount: str = ""
    name: str = ""
    note: str = ""
    # True when the amount could not be changed with the others.
    unchanged: bool = False

    @property
    def line(self):
        """The same words on one line, to copy and paste."""
        if not self.amount:
            extra = " (amount not changed)" if self.unchanged else ""
            return self.text + extra
        words = f"{self.amount} {self.name}"
        return f"{words}, {self.note}" if self.note else words


def scale(reading, factor):
    """Multiply the amount in a reading. The result stays exact."""
    if reading.amount is None:
        return reading
    return replace(reading, amount=reading.amount * factor)


def _easy_size(amount, unit):
    """Write 0.8 kg as 800 g, and 1500 ml as 1.5 l."""
    for big, small in (("kg", "g"), ("l", "ml")):
        if unit == big and amount < 1:
            return amount * 1000, small
        if unit == small and amount >= 1000:
            return amount / 1000, big
    return amount, unit


def _amount_words(reading):
    if reading.pack:
        size, unit = reading.pack
        each = f"{write_number(size)} {unit}"
        whole = write_amount(reading.amount, reading.unit)
        number, _, container = whole.partition(" ")
        return f"{number} × {each} {container}".rstrip()
    return write_amount(*_easy_size(reading.amount, reading.unit))


def _food_words(reading):
    name, unit = reading.food.name, reading.unit
    if reading.status != READ:
        return name
    if unit == "piece":
        if name in SOLD_AS_FILLETS:
            name = f"{name} fillet"
        return plural(name) if reading.amount > 1 else name
    if unit in HOLDS_MANY and name in COUNTED:
        return plural(name)
    return name


def show(reading: Reading, factor=Fraction(1)):
    """Turn a reading into words for the page."""
    if reading.food is None:
        has_number = any(c.isnumeric() for c in reading.text)
        return Item(
            reading.status,
            reading.text,
            unchanged=factor != 1 and has_number,
        )
    scaled = scale(reading, factor)
    name, note = scaled.food.name, scaled.note
    if factor != 1:
        # "About 400 g" was true only for the original amount.
        parts = (part.strip() for part in note.split(","))
        note = ", ".join(
            part for part in parts if not any(c.isnumeric() for c in part)
        )
    if scaled.amount is None:
        has_number = any(c.isnumeric() for c in reading.text)
        return Item(
            scaled.status,
            scaled.text,
            name=name,
            note=note,
            unchanged=factor != 1 and has_number,
        )
    return Item(
        scaled.status,
        scaled.text,
        _amount_words(scaled),
        _food_words(scaled),
        note,
    )
