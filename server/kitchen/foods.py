"""The list of foods we know, their other names and their weights."""

import csv
from dataclasses import dataclass, field
from fractions import Fraction
from functools import cache
from pathlib import Path

from .units import MILLILITRES, US
from .words import tokens

DATA = Path(__file__).parent / "data"


@dataclass(frozen=True)
class Food:
    """Something you can buy."""

    name: str
    aisle: str
    other_names: tuple = ()
    # Grams in one of each unit, such as {"cup": 125, "piece": 110}.
    weights: dict = field(default_factory=dict, hash=False)

    def grams_per_ml(self):
        """Return how heavy one millilitre is, or None if not known."""
        # The weights come from US data, so they are for US cups.
        for unit in ("cup", "tbsp", "tsp"):
            if unit in self.weights:
                return self.weights[unit] / MILLILITRES[US][unit]
        return None


class FoodList:
    """Finds foods by any of their names."""

    def __init__(self, foods, names):
        self.foods = foods
        self._names = names
        self._longest = max(len(name) for name in names)

    def __getitem__(self, name):
        return self.foods[name]

    def get(self, name):
        """Return the food with exactly this name, or None."""
        return self.foods.get(name)

    def __len__(self):
        return len(self.foods)

    def find(self, words):
        """Return (food, start, end) for the longest name in words."""
        for size in range(min(self._longest, len(words)), 0, -1):
            for start in range(len(words) - size + 1):
                name = tuple(words[start : start + size])
                if name in self._names:
                    food = self.foods[self._names[name]]
                    return food, start, start + size
        return None


def _rows(path):
    for line in path.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            yield [part.strip() for part in line.split("|")]


@cache
def load_foods(folder=DATA):
    """Read the food list and the weights that go with it."""
    weights = {}
    path = folder / "weights.csv"
    if path.exists():
        with path.open(encoding="utf-8", newline="") as file:
            for row in csv.DictReader(file):
                known = weights.setdefault(row["food"], {})
                known[row["unit"]] = Fraction(row["grams"])

    foods, names = {}, {}
    for name, aisle, others in _rows(folder / "foods.txt"):
        others = tuple(o.strip() for o in others.split(",") if o.strip())
        foods[name] = Food(name, aisle, others, weights.pop(name, {}))
        for known_as in (name, *others):
            key = tuple(tokens(known_as))
            if not key:
                continue
            if names.setdefault(key, name) != name:
                raise ValueError(
                    f"{known_as!r} is listed under two foods: "
                    f"{names[key]} and {name}"
                )
    if weights:
        raise ValueError(f"Weights for unknown foods: {sorted(weights)}")
    return FoodList(foods, names)
