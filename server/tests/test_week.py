"""Tests for planning a week and reading its shopping list."""

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest
from sqlalchemy import event, func, select

from app.db import session
from app.models import PlannedMeal
from app.planning import today, week_of

from .conftest import sign_up
from .test_households import invitation, join
from .test_recipes import add, change

NOW = today()


@pytest.fixture
def app(make_app):
    return make_app()


@pytest.fixture
def ama(app):
    return sign_up(app.test_client(), "Ama")


@pytest.fixture
def kofi(app):
    return sign_up(app.test_client(), "Kofi")


def plan(browser, recipe, day=NOW, people=4):
    slug = recipe.rsplit("/", 1)[1]
    data = {"recipe": slug, "day": str(day), "people": people}
    return browser.post("/week/add", data=data)


def shopping(browser, day=NOW):
    """Return the list as {food: amount}."""
    page = browser.get(f"/list?day={day}").text
    rows = re.findall(
        r'class="food">([^<]+)</span>\s*<span class="amount">([^<]+)<', page
    )
    return dict(rows)


def meal_links(browser, day=NOW):
    return re.findall(
        r'href="(/week/meals/\d+)"', browser.get(f"/week?day={day}").text
    )


def test_a_week_becomes_one_list(ama):
    curry = add(ama, title="Curry", ingredients="2 onions").location
    soup = add(
        ama, title="Soup", servings="6", ingredients="1 onion, chopped"
    ).location
    stew = add(ama, title="Stew", ingredients="220 g onions").location
    plan(ama, curry, people=4)
    plan(ama, soup, people=3)
    assert plan(ama, stew, people=4).location == f"/week?day={NOW}"
    assert shopping(ama) == {"onions": "about 5"}
    page = ama.get("/list").text
    assert "Rounded up from 4½" in page
    assert "220 g, at 110 g each" in page
    assert f"{NOW:%a}: Soup, for 3" in page
    assert shopping(ama, NOW + timedelta(days=7)) == {}


def test_a_week_runs_from_monday_to_sunday():
    days = week_of(date(2026, 12, 31))
    assert (days[0], days[-1]) == (date(2026, 12, 28), date(2027, 1, 3))
    assert week_of(days[0]) == week_of(days[-1]) == days


@pytest.mark.parametrize(
    "day", ["", "soon", "0001-01-01", "9999-12-31", "2026-02-30"]
)
def test_odd_dates_show_this_week(ama, day):
    for page in ("week", "list", "week/add"):
        assert ama.get(f"/{page}?day={day}").status_code == 200
    assert "This week" in ama.get(f"/week?day={day}").text


@pytest.mark.parametrize(
    "wrong",
    [
        {"people": 0},
        {"people": 51},
        {"people": "many"},
        {"day": "soon"},
        {"day": "2001-01-01"},
        {"recipe": "/recipes/not-there"},
    ],
)
def test_mistakes_are_explained(ama, wrong):
    recipe = add(ama).location
    values = {"recipe": recipe, **wrong}
    assert plan(ama, **values).status_code == 422
    assert shopping(ama) == {}


def test_a_meal_can_be_changed_moved_and_removed(ama):
    plan(ama, add(ama, ingredients="2 eggs").location)
    [link] = meal_links(ama)
    later = NOW + timedelta(days=7)
    done = ama.post(link, data={"day": str(later), "people": 8})
    assert done.location == f"/week?day={later}"
    assert shopping(ama) == {}
    assert shopping(ama, later) == {"eggs": "4"}
    ama.post(f"{link}/remove")
    assert shopping(ama, later) == {}


def test_the_same_meal_is_not_planned_twice_on_a_day(app, ama):
    recipe = add(ama).location
    with ThreadPoolExecutor(2) as pool:
        copy = app.test_client()
        copy.post(
            "/sign-in",
            data={
                "email": "ama@example.com",
                "password": "four plain words here",
            },
        )
        done = list(pool.map(lambda b: plan(b, recipe), (ama, copy)))
    assert sorted(x.status_code for x in done) == [303, 422]
    plan(ama, recipe, NOW + timedelta(days=7))
    [link] = meal_links(ama)
    moved = {"day": str(NOW + timedelta(days=7)), "people": 2}
    assert ama.post(link, data=moved).status_code == 422


def test_a_day_holds_six_meals(ama):
    codes = [
        plan(ama, add(ama, title=f"Dish {n}").location).status_code
        for n in range(7)
    ]
    assert codes == [303] * 6 + [422]


def test_changing_a_recipe_asks_about_planned_meals(ama):
    recipe = add(ama, ingredients="2 eggs").location
    assert change(ama, recipe, ingredients="3 eggs").location == recipe
    plan(ama, recipe)
    asked = change(ama, recipe, ingredients="5 eggs").location
    assert asked.startswith("/week/update/")
    assert f"{NOW:%A}" in ama.get(asked).text
    # Nothing changes until the person says yes.
    assert shopping(ama) == {"eggs": "3"}
    assert "Recipe changed" in ama.get("/list").text
    ama.post(asked)
    assert shopping(ama) == {"eggs": "5"}
    assert "Recipe changed" not in ama.get("/week").text


def test_deleting_a_recipe_keeps_the_planned_meal(ama):
    recipe = add(ama, ingredients="2 eggs").location
    plan(ama, recipe)
    ama.post(f"{recipe}/delete")
    assert shopping(ama) == {"eggs": "2"}
    assert "Pancakes" in ama.get("/week").text


def test_unclear_lines_are_shown_and_not_added(ama):
    saved = add(ama, ingredients="2 eggs\n1 cup zorp").location
    plan(ama, saved.removesuffix("/check"))
    page = ama.get("/list").text
    assert "Check these" in page
    assert "1 cup zorp" in page
    assert shopping(ama) == {"eggs": "2"}


def test_us_cups_are_measured_as_us_cups(ama):
    plan(ama, add(ama, measures="us", ingredients="1 cup milk").location)
    assert shopping(ama) == {"milk": "240 ml"}


def test_plans_are_private(app, ama, kofi):
    recipe = add(ama, title="Secret stew").location
    plan(ama, recipe)
    [link] = meal_links(ama)
    data = {"day": str(NOW), "people": 1}
    assert kofi.get(link).status_code == 404
    assert kofi.post(link, data=data).status_code == 404
    assert kofi.post(f"{link}/remove").status_code == 404
    assert "Secret" not in kofi.get("/week").text + kofi.get("/list").text
    assert "Secret" not in kofi.get("/week/add").text
    assert plan(kofi, recipe).status_code == 422
    assert meal_links(ama) == [link]


def test_a_household_shares_its_plan(app, ama, kofi):
    plan(ama, add(ama, ingredients="2 eggs").location)
    esi, _ = join(app, invitation(ama), "Esi")
    assert shopping(esi) == {"eggs": "2"}
    # Somebody who was alone brings their plan along.
    plan(kofi, add(kofi, title="Stew", ingredients="1 egg").location)
    kofi.post(invitation(ama))
    assert shopping(ama) == {"eggs": "3"}


def test_the_list_needs_few_database_queries(app, ama):
    for n in range(6):
        plan(ama, add(ama, title=f"Dish {n}").location)
    with app.app_context():
        assert session().scalar(select(func.count(PlannedMeal.id))) == 6
    seen = []
    engine = app.extensions["db"]
    event.listen(engine, "before_cursor_execute", lambda *a: seen.append(a[2]))
    ama.get("/list")
    assert len(seen) <= 5
