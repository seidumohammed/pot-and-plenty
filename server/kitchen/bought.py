"""Comparing what was bought with what the plan needs now.

A tick does not mean "add four". It means "there are now enough for
four". So the largest tick counts, and it does not matter whether one
arrives twice, late, or from two phones.
"""

from dataclasses import dataclass
from fractions import Fraction

from .basket import describe

# For lines such as "parsley, to serve", which give no amount.
SOME = "some"
NOTHING = Fraction(0)


@dataclass(frozen=True)
class Tick:
    """What one tick says there is enough for."""

    ref: str
    # Amounts by kind, such as {"piece": Fraction(4)}.
    amounts: dict
    who: str = ""


@dataclass(frozen=True)
class Progress:
    """How far one line of the list is."""

    # What is still to buy, in words. Empty when there is enough.
    left: str
    # What a tick made now should say.
    enough: dict
    # What was bought already, in words.
    bought: str = ""
    # Bought beyond what the plan needs now.
    spare: str = ""
    # The ticks that make the line done. Unticking removes these.
    ticks: tuple = ()

    @property
    def done(self):
        """Say whether nothing is left to buy."""
        return not self.left


def progress(line, ticks):
    """Compare one line of the list with its ticks."""
    needs = {total.kind: total.need for total in line.totals}
    if line.unmeasured:
        needs[SOME] = Fraction(len(line.unmeasured))
    # What each tick is worth in the units the list uses today.
    worth = [
        (tick, {k: _worth(line.food, tick, k, needs) for k in needs})
        for tick in ticks
    ]
    had = {k: max((w[k] for _, w in worth), default=NOTHING) for k in needs}

    enough, left, bought, spare = {}, [], [], []
    for total in line.totals:
        have = had[total.kind]
        enough[total.kind] = total.buy
        if have:
            bought.append(total.write(have))
        if have > total.buy:
            spare.append(total.write(have - total.buy))
        if have < total.need:
            more = total.round_up(total.need - have)
            enough[total.kind] = have + more
            about = "" if total.exact else "about "
            words = f"{about}{total.write(more)}"
            left.append(f"{words} more" if have else words)
    if SOME in needs:
        enough[SOME] = needs[SOME]
        if had[SOME] < needs[SOME]:
            left.append("some more" if any(had.values()) else SOME)
    if not any(had.values()) and line.totals:
        # Nothing bought yet, so use the line's own words.
        left = [line.words + (" or more" if line.unmeasured else "")]
    bought += _elsewhere(line.food, ticks, needs)
    return Progress(
        " plus ".join(left),
        enough,
        " plus ".join(bought),
        " plus ".join(spare),
        () if left else _deciding(worth, needs),
    )


def summary(food, ticks):
    """Say what was bought of something no longer on the plan."""
    most = _most(ticks)
    words = [
        describe(food, kind, amount)
        for kind, amount in most.items()
        if kind != SOME
    ]
    return " plus ".join(words) or SOME, most


def _most(ticks):
    most = {}
    for tick in ticks:
        for kind, amount in tick.amounts.items():
            most[kind] = max(amount, most.get(kind, NOTHING))
    return most


def _deciding(worth, needs):
    """Choose the fewest ticks whose removal reopens the line."""
    meeting = [
        tuple(tick for tick, amounts in worth if amounts[kind] >= need)
        for kind, need in needs.items()
    ]
    return min(meeting, key=len, default=())


def _worth(food, tick, kind, needs):
    """Say what a tick is worth in a unit it may not have used."""
    if kind in tick.amounts:
        return tick.amounts[kind]
    each = _grams(food, kind)
    if not each:
        return NOTHING
    # An amount that is still needed as it is cannot count twice.
    grams = sum(
        amount * _grams(food, other)
        for other, amount in tick.amounts.items()
        if other not in needs
    )
    return grams / each


def _grams(food, kind):
    """Return what one of a kind weighs, or 0 if we cannot know."""
    if kind == "g":
        return Fraction(1)
    if kind == "ml":
        return Fraction(food.grams_per_ml() or 0)
    return Fraction(food.weights.get(kind, 0))


def _elsewhere(food, ticks, needs):
    """List amounts we cannot compare with today's needs."""
    return [
        describe(food, kind, amount)
        for kind, amount in _most(ticks).items()
        if kind not in needs
        and kind != SOME
        and not (
            _grams(food, kind) and any(_grams(food, other) for other in needs)
        )
    ]
