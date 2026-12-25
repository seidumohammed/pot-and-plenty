"""Pages for the week plan and its shopping list."""

from datetime import UTC, datetime, timedelta

from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user
from flask_wtf import FlaskForm
from sqlalchemy.orm import selectinload
from wtforms import DateField, IntegerField, SelectField
from wtforms.validators import InputRequired, NumberRange, ValidationError

from . import planning, ticks
from .access import members_only, own_meals, own_recipes, visible_recipes
from .db import session
from .models import PlannedMeal, Recipe

MOST_PEOPLE = 50

bp = Blueprint("week", __name__)


class MealForm(FlaskForm):
    """A day, and how many people are eating."""

    day = DateField("Day", [InputRequired("Choose a day.")])
    people = IntegerField(
        "People eating",
        [
            InputRequired("How many people are eating?"),
            NumberRange(1, MOST_PEOPLE, "Use a number from 1 to 50."),
        ],
    )

    def validate_day(self, field):
        """Refuse dates that are surely a slip."""
        if field.data and not planning.is_near(field.data):
            raise ValidationError("Choose a day within a year of today.")


class AddForm(MealForm):
    """The same, with a recipe to choose."""

    recipe = SelectField("Recipe")


def _to_week(day):
    return redirect(url_for(".show", day=day.isoformat()), 303)


def _asked_week():
    return planning.week_of(planning.read_day(request.args.get("day", "")))


def _around(days):
    """Give the pages their links to the weeks before and after."""
    return {
        "days": days,
        "before": days[0] - timedelta(days=7),
        "after": days[0] + timedelta(days=7),
        "today": planning.today(),
    }


@bp.get("/week")
@members_only
def show():
    """Show seven days and what is planned for each."""
    days = _asked_week()
    meals = {day: [] for day in days}
    for meal in planning.meals_in(session(), days):
        meals[meal.day].append(meal)
    return render_template("week.html", meals=meals, **_around(days))


@bp.get("/list")
@members_only
def shopping():
    """Show one shopping list for the week, and what is bought."""
    days = _asked_week()
    meals = planning.meals_in(session(), days, lines=True)
    basket = planning.shopping_list(meals)
    return render_template(
        "list.html",
        meals=meals,
        basket=basket,
        ticked=ticks.compare(session(), days[0], basket),
        as_json=ticks.as_json,
        made_at=datetime.now(UTC),
        **_around(days),
    )


def _choices(recipes):
    groups = {"Your household's recipes": [], "Sample recipes": []}
    own, samples = groups.values()
    for recipe in recipes:
        (own if recipe.household_id else samples).append(
            (recipe.slug, recipe.title)
        )
    return {name: found for name, found in groups.items() if found}


@bp.route("/week/add", methods=["GET", "POST"])
@members_only
def add():
    """Choose a recipe, a day and how many are eating."""
    db = session()
    recipes = db.scalars(visible_recipes().order_by(Recipe.title)).all()
    form = AddForm()
    form.recipe.choices = _choices(recipes)
    if form.validate_on_submit():
        slug = form.recipe.data
        recipe = db.scalar(
            visible_recipes()
            .where(Recipe.slug == slug)
            .options(selectinload(Recipe.lines))
        )
        problem = planning.plan(
            db,
            current_user.household_id,
            recipe or abort(404),
            form.day.data,
            form.people.data,
        )
        if not problem:
            flash(f"{recipe.title} is planned.")
            return _to_week(form.day.data)
        form.day.errors = [problem]
    elif not form.is_submitted():
        form.day.data = planning.read_day(request.args.get("day", ""))
        form.recipe.data = request.args.get("recipe", "")
        form.people.data = request.args.get(
            "people", planning.usual_people(db), int
        )
    status = 422 if form.errors else 200
    return render_template("meal_add.html", form=form), status


def _get_meal(number):
    query = own_meals().where(PlannedMeal.id == number)
    return session().scalar(query) or abort(404)


@bp.route("/week/meals/<int:number>", methods=["GET", "POST"])
@members_only
def meal(number):
    """Move a meal, or change how many are eating."""
    planned = _get_meal(number)
    form = MealForm(obj=planned)
    if form.validate_on_submit():
        problem = planning.change(
            session(), planned, form.day.data, form.people.data
        )
        if not problem:
            flash("Meal changed.")
            return _to_week(planned.day)
        form.day.errors = [problem]
    status = 422 if form.errors else 200
    return render_template("meal.html", form=form, meal=planned), status


@bp.post("/week/meals/<int:number>/remove")
@members_only
def remove(number):
    """Take a meal off the plan. It is quick to add again."""
    planned, db = _get_meal(number), session()
    title, day = planned.title, planned.day
    db.delete(planned)
    db.commit()
    flash(f"{title} was taken off the plan.")
    return _to_week(day)


@bp.route("/week/update/<slug>", methods=["GET", "POST"])
@members_only
def update(slug):
    """Ask whether planned meals should follow a changed recipe."""
    db = session()
    recipe = db.scalar(own_recipes().where(Recipe.slug == slug)) or abort(404)
    meals = planning.outdated(db, recipe)
    if request.method == "POST":
        for planned in meals:
            planning.copy_recipe(planned, recipe)
        db.commit()
        flash("Planned meals updated.")
    elif meals:
        return render_template("meal_update.html", recipe=recipe, meals=meals)
    return redirect(url_for("recipes.show", slug=slug), 303)
