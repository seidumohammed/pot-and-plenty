"""Tests for ticks when the plan has changed since they were made."""

from fractions import Fraction
from itertools import permutations

from hypothesis import given
from hypothesis import strategies as st

from kitchen.basket import Use, make_basket
from kitchen.bought import Tick, progress, summary
from kitchen.reader import read_line


def line(*texts):
    """Return the only line of a list made from these texts."""
    basket = make_basket(Use("Meal", read_line(text)) for text in texts)
    (only,) = basket.lines
    return only


def tick(shown, *earlier, ref="a"):
    """Tick a line the way the page does."""
    return Tick(ref, progress(shown, earlier).enough)


def left(shown, *ticks):
    return progress(shown, ticks).left


def test_a_tick_settles_the_line():
    onions = line("4 onions")
    assert left(onions) == "4"
    assert left(onions, tick(onions)) == ""


def test_a_new_need_comes_back_as_the_rest():
    first = tick(line("4 onions"))
    more = line("4 onions", "2 onions")
    assert left(more, first) == "2 more"
    second = tick(more, first, ref="b")
    assert second.amounts == {"piece": 6}
    assert left(more, first, second) == ""
    # Unticking takes back only the last two onions.
    assert progress(more, [first, second]).ticks == (second,)


def test_a_smaller_need_stays_ticked():
    now = progress(line("3 onions"), [tick(line("4 onions"))])
    assert now.done
    assert (now.bought, now.spare) == ("4", "1")


def test_the_rest_is_rounded_up():
    assert left(line("4 1/2 onions"), tick(line("4 onions"))) == "1 more"


def test_two_people_ticking_the_same_line_count_once():
    onions = line("4 onions")
    ticks = [tick(onions, ref="a"), tick(onions, ref="b")]
    assert left(line("6 onions"), *ticks) == "2 more"
    assert len(progress(onions, ticks).ticks) == 2


def test_an_older_tick_that_arrives_late_changes_nothing():
    small, large = tick(line("4 onions")), tick(line("6 onions"), ref="b")
    for order in permutations([small, large]):
        assert left(line("6 onions"), *order) == ""


def test_grams_bought_count_when_the_list_starts_counting():
    bought = tick(line("220 g onions"))
    assert left(line("220 g onions", "2 onions"), bought) == "about 2 more"


def test_an_amount_we_cannot_compare_is_shown():
    bought = tick(line("2 x 400 g tins chopped tomatoes"))
    now = progress(line("100 g chopped tomatoes"), [bought])
    assert now.left == "100 g"
    assert "tin" in now.bought


def test_lines_without_an_amount():
    parsley = line("parsley, to serve")
    first = tick(parsley)
    assert left(parsley) == "some"
    assert left(parsley, first) == ""
    twice = line("parsley, to serve", "fresh parsley, to garnish")
    assert left(twice, first) == "some more"


def test_something_no_longer_planned_keeps_its_words():
    onions = line("4 onions")
    assert summary(onions.food, [tick(onions)])[0] == "4"
    tins = line("2 x 400 g tins chopped tomatoes")
    assert summary(tins.food, [tick(tins)])[0] == tins.words


amounts = st.fractions(
    min_value=Fraction(1, 4), max_value=40, max_denominator=8
)


@given(st.lists(amounts, min_size=1, max_size=5), amounts, st.randoms())
def test_order_and_repeats_never_matter(bought, need, chance):
    ticks = [Tick(str(i), {"piece": a}) for i, a in enumerate(bought)]
    shown = line(f"{need} onions")
    mixed = ticks + ticks[:2]
    chance.shuffle(mixed)
    assert left(shown, *mixed) == left(shown, *ticks)
    assert progress(shown, ticks).done == (max(bought) >= need)


@given(amounts, amounts)
def test_ticking_what_is_shown_always_settles_the_line(before, need):
    shown, old = line(f"{need} onions"), Tick("old", {"piece": before})
    new = tick(shown, old, ref="new")
    assert left(shown, old, new) == ""
    done = progress(shown, [old, new])
    kept = [t for t in (old, new) if t not in done.ticks]
    assert left(shown, *kept) != ""
