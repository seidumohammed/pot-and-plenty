"""Rules for ticking things off the shopping list.

A phone may send the same tick twice, or hours late. Nothing here may
depend on the order in which ticks arrive.
"""

import json
import re
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import date
from fractions import Fraction

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import joinedload

from kitchen.bought import Tick, progress, summary
from kitchen.foods import Food, load_foods

from .access import own_ticks
from .households import lock
from .models import BoughtTick
from .planning import is_near

MOST_A_WEEK = 2000
MOST_AT_ONCE = 100
MOST_KINDS = 10
LARGEST = 1_000_000

LINE = re.compile(r"food:.{1,200}|own:.{1,200}")
NUMBER = r"\d{1,12}(?:/[1-9]\d{0,11})?"
AMOUNT = re.compile(NUMBER)
KIND = re.compile(
    rf"[a-z ]{{1,20}}|pack:[a-z ]{{1,20}}:{NUMBER}:[a-z ]{{1,20}}"
)


@dataclass(frozen=True)
class Gone:
    """Something bought that no meal needs any more."""

    key: str
    name: str
    words: str
    enough: dict
    ticks: tuple


@dataclass(frozen=True)
class Ticked:
    """The list beside its ticks."""

    # Progress for each line, by the key of the line.
    lines: dict
    gone: tuple = ()

    @property
    def done(self):
        """Count the lines with nothing left to buy."""
        return sum(line.done for line in self.lines.values())


class TickError(ValueError):
    """A tick that cannot have come from our own page."""


def compare(db, week, basket):
    """Put this week's ticks beside the lines of its list."""
    query = (
        own_ticks()
        .where(BoughtTick.week == week)
        .options(joinedload(BoughtTick.member))
        .order_by(BoughtTick.id)
    )
    found = {}
    for row in db.scalars(query):
        amounts = {k: Fraction(v) for k, v in row.amounts.items()}
        who = row.member.name if row.member else "Somebody who left"
        found.setdefault(row.line, []).append(Tick(row.ref, amounts, who))
    lines = {
        line.key: progress(line, found.pop(line.key, ()))
        for line in basket.lines
    }
    return Ticked(lines, tuple(_gone(*item) for item in found.items()))


def as_json(amounts):
    """Write exact amounts for the page, which sends them back."""
    return json.dumps({k: str(v) for k, v in amounts.items()})


def _gone(key, ticks):
    name = key.split(":", 1)[1]
    food = load_foods().get(name) or Food(name, "Other")
    words, enough = summary(food, ticks)
    return Gone(key, name, words, enough, tuple(ticks))


def save(db, member, actions):
    """Store ticks and unticks. Say which are done and which refused."""
    household_id, done, refused = member.household_id, [], []
    # One phone at a time, so the count below stays right.
    lock(db, household_id)
    room = Counter()
    for action in actions:
        ref = action.get("ref") if isinstance(action, dict) else None
        try:
            _check_ref(ref)
            if "undo" in action:
                _untick(db, household_id, action["undo"])
            else:
                row = _read(action)
                _make_room(db, household_id, row["week"], room)
                query = insert(BoughtTick).values(
                    household_id=household_id, member_id=member.id, **row
                )
                db.execute(
                    query.on_conflict_do_nothing(constraint="tick_once")
                )
            done.append(ref)
        except TickError:
            refused.append(ref)
    db.commit()
    return done, refused


def _make_room(db, household_id, week, room):
    if week not in room:
        query = select(func.count()).where(
            BoughtTick.household_id == household_id, BoughtTick.week == week
        )
        room[week] = MOST_A_WEEK - db.scalar(query.select_from(BoughtTick))
    if room[week] <= 0:
        raise TickError("too many ticks")
    room[week] -= 1


def _untick(db, household_id, refs):
    if not isinstance(refs, list) or len(refs) > MOST_A_WEEK:
        raise TickError("not a list")
    for ref in refs:
        _check_ref(ref)
    db.execute(
        update(BoughtTick)
        .where(
            BoughtTick.household_id == household_id,
            BoughtTick.ref.in_(refs),
            BoughtTick.removed_at.is_(None),
        )
        .values(removed_at=func.now())
    )


def _check_ref(ref):
    try:
        if str(uuid.UUID(ref)) == ref:
            return
    except (ValueError, TypeError, AttributeError):
        pass
    raise TickError("not a reference")


def _read(action):
    """Check a tick. It comes from outside, so nothing is assumed."""
    line, amounts = action.get("line"), action.get("amounts")
    if not (isinstance(line, str) and LINE.fullmatch(line)):
        raise TickError("no line")
    # Control characters would upset the database or the page.
    if not line.isprintable():
        raise TickError("odd characters")
    if not isinstance(amounts, dict) or not 0 < len(amounts) <= MOST_KINDS:
        raise TickError("no amounts")
    for kind, amount in amounts.items():
        if not (
            KIND.fullmatch(kind)
            and isinstance(amount, str)
            and AMOUNT.fullmatch(amount)
            and 0 < Fraction(amount) <= LARGEST
        ):
            raise TickError("odd amount")
    return {
        "ref": action["ref"],
        "week": _week(action.get("week")),
        "line": line,
        "amounts": amounts,
    }


def _week(text):
    try:
        week = date.fromisoformat(text)
    except (ValueError, TypeError):
        raise TickError("no week") from None
    if week.weekday() or not is_near(week):
        raise TickError("not a Monday nearby")
    return week
