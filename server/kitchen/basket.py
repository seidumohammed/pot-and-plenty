"""Turning a week of meals into one shopping list.

Amounts stay exact fractions until the very end. Each total is rounded
once, always up, so there is enough. Every line keeps the shares that
made it, so the page can show the whole sum.
"""

from dataclasses import dataclass, field
from fractions import Fraction
from math import ceil

from .foods import Food, load_foods
from .reader import ASK, HEADING, KEPT, READ, Reading
from .scale import scale, show
from .units import GRAMS, METRIC, MILLILITRES
from .weigh import weigh, write_amount, write_grams
from .words import tokens

# Things you count. If one of these is asked for and we know what it
# weighs, "220 g onions" is turned into onions as well.
COUNTED_UNITS = (
    "piece",
    "head",
    "bunch",
    "stick",
    "clove",
    "slice",
    "sprig",
)
LIQUID_AISLES = {"Oils and sauces", "Drinks"}
LIQUIDS = {
    "milk",
    "buttermilk",
    "double cream",
    "single cream",
    "coconut milk",
    "passata",
    "lemon juice",
    "lime juice",
    "maple syrup",
    "golden syrup",
    "vanilla extract",
}
SPOONS_AND_CUPS = {"tsp", "tbsp", "cup"}
AT_HOME = "At home"
OTHER = "Other"

TSP = MILLILITRES[METRIC]["tsp"]
TBSP = MILLILITRES[METRIC]["tbsp"]
CUP = MILLILITRES[METRIC]["cup"]
# Below four tablespoons, spoons are easier to picture than ml.
SPOON_LIMIT = 4 * TBSP


@dataclass(frozen=True)
class Use:
    """One ingredient of one meal, as the recipe has it."""

    meal: str
    reading: Reading
    # People eating, divided by the number the recipe serves.
    factor: Fraction = Fraction(1)
    system: str = METRIC


@dataclass(frozen=True)
class Share:
    """What one meal adds to a line of the list."""

    meal: str
    asked: str
    # The amount in the unit of the total. None when none was given.
    amount: Fraction | None = None
    words: str = ""
    # How it was converted, such as "220 g, at 110 g each".
    how: str = ""


@dataclass(frozen=True)
class Total:
    """One amount to buy, and the exact need behind it."""

    need: Fraction
    buy: Fraction
    unit: str
    words: str
    need_words: str
    exact: bool
    shares: tuple
    # What is being counted, such as "piece" or "pack:tin:400:g".
    kind: str = ""
    # The rest is needed to write other amounts in the same unit.
    size: Fraction = Fraction(1)
    pack: tuple | None = None
    food: Food | None = None

    def write(self, amount):
        """Write another amount in the unit of this total."""
        return _write(self.food, amount / self.size, self.unit, self.pack)

    def round_up(self, amount):
        """Round another amount up, the way this total was."""
        size = self.size
        return _round_up(amount / size, self.unit, self.exact) * size

    @property
    def rounded(self):
        """Say whether rounding made a difference worth showing."""
        return self.need_words != self.words and (
            self.buy - self.need > self.need / 50
        )


@dataclass(frozen=True)
class Line:
    """One thing to buy."""

    name: str
    aisle: str
    totals: tuple = ()
    # Meals that ask for some, but do not say how much.
    unmeasured: tuple = ()
    # The same for the same thing, however much of it is needed.
    key: str = ""
    food: Food | None = None

    @property
    def about(self):
        """Say whether a typical weight was used."""
        return any(not total.exact for total in self.totals)

    @property
    def words(self):
        """Write the amount, such as "2 tins plus 100 g"."""
        words = " plus ".join(total.words for total in self.totals)
        return f"about {words}" if self.about else words


@dataclass(frozen=True)
class Basket:
    """The whole list."""

    # Pairs of an aisle and its lines, in the order of a shop.
    aisles: tuple = ()
    at_home: tuple = ()
    # Shares whose line nobody has settled yet.
    unclear: tuple = ()

    @property
    def lines(self):
        """Every line to buy."""
        return [line for _, lines in self.aisles for line in lines]


@dataclass
class _Group:
    key: str
    food: Food
    uses: list = field(default_factory=list)
    unmeasured: list = field(default_factory=list)


@dataclass(frozen=True)
class _Part:
    """An amount on its way to a total."""

    use: Use
    reading: Reading
    kind: tuple
    amount: Fraction
    exact: bool = True
    how: str = ""


def make_basket(uses):
    """Add up every ingredient of every meal."""
    groups, unclear = {}, []
    for use in uses:
        reading = use.reading
        if reading.status == HEADING:
            continue
        if reading.status == ASK or reading.food is None:
            unclear.append(Share(use.meal, reading.text))
            continue
        # A line kept in the person's own words joins only lines with
        # the same words. "Oat milk" never becomes milk.
        name = reading.food.name
        key = f"food:{name}"
        if reading.status == KEPT:
            key = f"own:{' '.join(tokens(name)) or name}"
        group = groups.setdefault(key, _Group(key, reading.food))
        if reading.amount is None:
            group.unmeasured.append(Share(use.meal, reading.text))
        else:
            group.uses.append(use)
    return _arrange([_add_up(group) for group in groups.values()], unclear)


def _arrange(lines, unclear):
    shop = dict.fromkeys(food.aisle for food in load_foods().foods.values())
    aisles = {aisle: [] for aisle in (*shop, OTHER)}
    for line in sorted(lines, key=lambda line: (line.name, line.words)):
        aisles[line.aisle].append(line)
    at_home = aisles.pop(AT_HOME)
    return Basket(
        tuple((name, tuple(lines)) for name, lines in aisles.items() if lines),
        tuple(at_home),
        tuple(unclear),
    )


def _kind(reading):
    """Say which amounts can be added without converting."""
    if reading.pack:
        return ("pack", reading.unit, reading.pack)
    if reading.unit in GRAMS:
        return ("g",)
    if reading.unit in MILLILITRES[METRIC]:
        return ("ml",)
    return (reading.unit or "piece",)


def _measure(use):
    reading = scale(use.reading, use.factor)
    kind, amount = _kind(reading), reading.amount
    if kind == ("g",):
        amount *= GRAMS[reading.unit]
    elif kind == ("ml",):
        amount *= MILLILITRES[use.system][reading.unit]
    return _Part(use, reading, kind, amount)


def _add_up(group):
    food = group.food
    parts = _convert(food, [_measure(use) for use in group.uses])
    totals = {}
    for part in parts:
        totals.setdefault(part.kind, []).append(part)
    # A fixed order, so the order of the meals changes nothing.
    totals = tuple(
        _total(food, kind, totals[kind])
        for kind in sorted(totals, key=_counted_first)
    )
    return Line(
        _name(food, totals),
        food.aisle,
        totals,
        tuple(group.unmeasured),
        group.key,
        food,
    )


def _counted_first(kind):
    return kind != ("piece",), str(kind)


def _convert(food, parts):
    """Bring amounts of one food to the same unit, where we can."""
    kinds = {part.kind for part in parts}
    if len(kinds) > 1:
        whole = next(
            (u for u in COUNTED_UNITS if (u,) in kinds and u in food.weights),
            None,
        )
        if whole:
            return [_to_whole(part, whole, food) for part in parts]
        if ("g",) in kinds:
            return [_to_grams(part) for part in parts]
    volume = sum(part.amount for part in parts if part.kind == ("ml",))
    liquid = food.aisle in LIQUID_AISLES or food.name in LIQUIDS
    if volume >= SPOON_LIMIT and not liquid:
        # Flour is sold by weight, not by the cup.
        return [_to_grams(part) for part in parts]
    return parts


def _to_grams(part):
    if part.kind != ("ml",):
        return part
    weight = weigh(part.reading, part.use.system)
    if weight is None:
        return part
    return _Part(
        part.use, part.reading, ("g",), weight.grams, False, weight.sum
    )


def _to_whole(part, unit, food):
    if part.kind == (unit,) or part.kind[0] == "pack":
        return part
    weight = weigh(part.reading, part.use.system)
    if weight is None:
        return part
    each = food.weights[unit]
    how = f"{weight.sum}, at {write_grams(each)} each"
    amount = weight.grams / each
    return _Part(part.use, part.reading, (unit,), amount, False, how)


def _total(food, kind, parts):
    need = sum(part.amount for part in parts)
    exact = all(part.exact for part in parts)
    # Here we do not know the weight. Keep cups if cups were asked for.
    cups = {part.reading.unit for part in parts} & SPOONS_AND_CUPS
    size, unit = _unit_for(food, kind, need, cups)
    pack = kind[2] if kind[0] == "pack" else None
    buy = _round_up(need / size, unit, exact) * size
    if unit == "tsp" and buy == TBSP:
        size, unit = TBSP, "tbsp"

    def words(amount):
        return _write(food, amount / size, unit, pack)

    shares = tuple(
        Share(
            part.use.meal,
            _asked(part.reading),
            part.amount,
            words(part.amount)
            if part.exact
            else f"about {words(part.amount)}",
            part.how,
        )
        for part in parts
    )
    return Total(
        need,
        buy,
        unit,
        words(buy),
        words(need),
        exact,
        shares,
        kind_text(kind),
        size,
        pack,
        food,
    )


def kind_text(kind):
    """Write a kind as text, to be stored and compared later."""
    if kind[0] == "pack":
        amount, unit = kind[2]
        return f"pack:{kind[1]}:{amount}:{unit}"
    return kind[0]


def describe(food, text, amount):
    """Write an amount of a stored kind, such as "2 x 400 g tins"."""
    kind = (text,)
    if text.startswith("pack:"):
        _, unit, size, size_unit = text.split(":")
        kind = ("pack", unit, (Fraction(size), size_unit))
    size, unit = _unit_for(food, kind, amount)
    pack = kind[2] if kind[0] == "pack" else None
    return _write(food, amount / size, unit, pack)


def _unit_for(food, kind, need, cups=False):
    """Choose the unit to show, and how much of the total it holds."""
    if kind[0] == "pack":
        return Fraction(1), kind[1]
    if kind != ("ml",):
        return Fraction(1), kind[0]
    if need < TBSP:
        return TSP, "tsp"
    if need < SPOON_LIMIT:
        return TBSP, "tbsp"
    liquid = food.aisle in LIQUID_AISLES or food.name in LIQUIDS
    if cups and not liquid:
        return CUP, "cup"
    return Fraction(1), "ml"


def _round_up(amount, unit, exact):
    if unit in ("g", "ml"):
        if exact and amount < 1000 and amount.denominator == 1:
            return amount
        if amount < 20:
            step = Fraction(1)
        elif exact:
            step = Fraction(5 if amount < 1000 else 10)
        else:
            step = Fraction(10 if amount < 1000 else 50)
    else:
        step = {
            "tsp": Fraction(1, 4),
            "tbsp": Fraction(1, 2),
            "cup": Fraction(1, 4),
        }.get(unit, Fraction(1))
    return ceil(amount / step) * step


def _write(food, amount, unit, pack):
    if unit in ("g", "ml"):
        big = {"g": "kg", "ml": "l"}[unit]
        if amount >= 1000:
            return f"{_decimal(amount / 1000, 2)} {big}"
        return f"{_decimal(amount, 0 if amount >= 10 else 1)} {unit}"
    if pack:
        reading = Reading("", READ, amount, unit, food, pack=pack)
        return show(reading).amount
    return write_amount(amount, unit)


def _decimal(value, places):
    number = f"{float(value):.{places}f}"
    return number.rstrip("0").rstrip(".") if places else number


def _asked(reading):
    item = show(reading)
    return f"{item.amount} {item.name}".strip()


def _name(food, totals):
    """Write "onions" for two, and "onion" for one."""
    if not totals:
        return food.name
    total = next((t for t in totals if t.unit == "piece"), totals[0])
    # The words for one tin or kilogram do not depend on its size.
    amount = total.buy if total.unit == "piece" else Fraction(1)
    return show(Reading("", READ, amount, total.unit, food)).name
