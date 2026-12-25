"""Rules for planning meals and turning a week into a list."""

from datetime import UTC, date, datetime, timedelta
from fractions import Fraction

from sqlalchemy.orm import selectinload

from kitchen.basket import Use, make_basket

from .access import own_meals
from .households import lock
from .models import PlannedLine, PlannedMeal

MOST_MEALS_A_DAY = 6
FURTHEST = timedelta(days=366)
USUAL_PEOPLE = 4

FULL = "That day already has six meals."
TWICE = "That recipe is already planned for that day."


def today():
    """Return today's date. The server uses UTC."""
    return datetime.now(UTC).date()


def is_near(day):
    """Say whether a date is within a year of today."""
    return abs(day - today()) <= FURTHEST


def read_day(text):
    """Turn "2026-12-28" into a date. Anything odd means today."""
    try:
        day = date.fromisoformat(text)
    except ValueError:
        return today()
    return day if is_near(day) else today()


def week_of(day):
    """Return the seven dates of a week, Monday first."""
    monday = day - timedelta(days=day.weekday())
    return [monday + timedelta(days=n) for n in range(7)]


def meals_in(db, days, *, lines=False):
    """Return the household's meals between the first and last day."""
    query = (
        own_meals()
        .where(PlannedMeal.day.between(days[0], days[-1]))
        .order_by(PlannedMeal.day, PlannedMeal.id)
        .options(selectinload(PlannedMeal.recipe))
    )
    if lines:
        query = query.options(selectinload(PlannedMeal.lines))
    return db.scalars(query).all()


def usual_people(db):
    """Guess how many are eating from the last meal planned."""
    last = own_meals().order_by(PlannedMeal.id.desc()).limit(1)
    meal = db.scalar(last)
    return meal.people if meal else USUAL_PEOPLE


def _problem(db, day, recipe_id, besides=None):
    query = own_meals().where(PlannedMeal.day == day)
    others = [m for m in db.scalars(query) if m.id != besides]
    if recipe_id and any(m.recipe_id == recipe_id for m in others):
        return TWICE
    if len(others) >= MOST_MEALS_A_DAY:
        return FULL
    return ""


def copy_recipe(meal, recipe):
    """Give the meal its own copy of the recipe's ingredients."""
    meal.recipe_id, meal.recipe_version = recipe.id, recipe.version
    meal.title, meal.servings = recipe.title, recipe.servings
    meal.measures = recipe.measures
    lines = []
    for line in recipe.lines:
        copy = PlannedLine(position=line.position)
        copy.store(line.reading())
        lines.append(copy)
    meal.lines = lines


def plan(db, household_id, recipe, day, people):
    """Add a meal. Return a problem in words, or an empty string."""
    # One at a time, so a double click cannot add the meal twice.
    lock(db, household_id)
    problem = _problem(db, day, recipe.id)
    if not problem:
        meal = PlannedMeal(household_id=household_id, day=day, people=people)
        copy_recipe(meal, recipe)
        db.add(meal)
        db.commit()
    return problem


def change(db, meal, day, people):
    """Move a meal, or cook it for more or fewer people."""
    lock(db, meal.household_id)
    problem = _problem(db, day, meal.recipe_id, besides=meal.id)
    if not problem:
        meal.day, meal.people = day, people
        db.commit()
    return problem


def outdated(db, recipe):
    """Return meals from today on that have an older copy."""
    query = (
        own_meals()
        .where(
            PlannedMeal.recipe_id == recipe.id,
            PlannedMeal.recipe_version != recipe.version,
            PlannedMeal.day >= today(),
        )
        .order_by(PlannedMeal.day)
    )
    return db.scalars(query).all()


def shopping_list(meals):
    """Add up the ingredients of these meals."""
    return make_basket(
        Use(
            meal=f"{meal.day:%a}: {meal.title}, for {meal.people}",
            reading=line.reading(),
            factor=Fraction(meal.people, meal.servings),
            system=meal.measures,
        )
        for meal in meals
        for line in meal.lines
    )
