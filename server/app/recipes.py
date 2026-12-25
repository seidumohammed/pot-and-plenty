"""Pages for finding, reading, adding and correcting recipes."""

from fractions import Fraction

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
from sqlalchemy.orm.exc import StaleDataError
from wtforms import (
    HiddenField,
    IntegerField,
    RadioField,
    StringField,
    TextAreaField,
)
from wtforms.fields.choices import SelectChoice
from wtforms.validators import (
    DataRequired,
    InputRequired,
    Length,
    NumberRange,
)

from kitchen.reader import ASK, LONGEST_LINE, read_as_own, read_line
from kitchen.scale import show as show_item
from kitchen.units import METRIC, US

from . import planning, saving
from .access import members_only, own_recipes, visible_recipes
from .db import session
from .models import Recipe
from .reader import LONGEST_PASTE, check_lines
from .search import cuisines, find_recipes, recipes_to_check

MOST_SERVINGS = 50

bp = Blueprint("recipes", __name__)


def _strip(value):
    return value.strip() if value else value


class RecipeForm(FlaskForm):
    """Everything about a recipe that a person types."""

    version = HiddenField()

    title = StringField(
        "Name", [DataRequired("Give it a name."), Length(max=80)], [_strip]
    )
    summary = StringField(
        "One sentence about it",
        [DataRequired("Say what it is in one sentence."), Length(max=200)],
        [_strip],
    )
    cuisine = StringField(
        "Cuisine",
        [DataRequired("Add a cuisine, such as Italian."), Length(max=40)],
        [_strip],
    )
    minutes = IntegerField(
        "Minutes, start to finish",
        [
            InputRequired("How many minutes does it take?"),
            NumberRange(1, 1440, "Use a number from 1 to 1440."),
        ],
    )
    servings = IntegerField(
        "Serves",
        [
            InputRequired("How many people does it serve?"),
            NumberRange(1, MOST_SERVINGS, "Use a number from 1 to 50."),
        ],
    )
    measures = RadioField(
        "Cups and spoons",
        choices=[
            SelectChoice(METRIC, "Metric (250 ml cup)"),
            SelectChoice(US, "US (237 ml cup)"),
        ],
        default=METRIC,
    )
    ingredients = TextAreaField(
        "Ingredients, one on each line",
        [
            DataRequired("Add at least one ingredient."),
            Length(max=LONGEST_PASTE),
            check_lines,
        ],
    )
    method = TextAreaField(
        "Method, one step on each line",
        [DataRequired("Add at least one step."), Length(max=10_000)],
    )


def _get_recipe(slug, among):
    query = among.where(Recipe.slug == slug)
    query = query.options(selectinload(Recipe.lines))
    return session().scalar(query) or abort(404)


@bp.get("/")
def index():
    """List recipes, or the ones that match a search."""
    db = session()
    words = request.args.get("q", "")[:100]
    cuisine = request.args.get("cuisine", "")
    quick = request.args.get("quick") == "1"
    values = {
        "recipes": find_recipes(db, visible_recipes(), words, cuisine, quick),
        "to_check": recipes_to_check(db, visible_recipes()),
        "words": words,
        "cuisine": cuisine,
        "quick": quick,
    }
    # HTMX asks for the results alone. A normal visit gets the page.
    if request.headers.get("HX-Target") == "results":
        return render_template("_results.html", **values)
    return render_template(
        "index.html", cuisines=cuisines(db, visible_recipes()), **values
    )


def _wanted_servings(recipe):
    try:
        wanted = int(request.args.get("serves", ""))
    except ValueError:
        return recipe.servings
    return min(max(wanted, 1), MOST_SERVINGS)


@bp.get("/recipes/<slug>")
def show(slug):
    """Show a recipe for the number of people asked for."""
    recipe = _get_recipe(slug, visible_recipes())
    serves = _wanted_servings(recipe)
    factor = Fraction(serves, recipe.servings)
    values = {
        "recipe": recipe,
        "serves": serves,
        "most": MOST_SERVINGS,
        "items": [show_item(x.reading(), factor) for x in recipe.lines],
    }
    if request.headers.get("HX-Target") == "ingredients":
        return render_template("_ingredients.html", **values)
    return render_template("recipe.html", **values)


def _save_form(form, recipe):
    for name in (
        "title",
        "summary",
        "cuisine",
        "minutes",
        "servings",
        "measures",
        "method",
    ):
        setattr(recipe, name, form[name].data)
    saving.set_ingredients(recipe, form.ingredients.data)
    saving.save(session(), recipe)
    return _after_saving(recipe)


def _after_saving(recipe):
    if any(line.status == ASK for line in recipe.lines):
        return redirect(url_for(".check", slug=recipe.slug), 303)
    flash("Recipe saved.")
    if planning.outdated(session(), recipe):
        return redirect(url_for("week.update", slug=recipe.slug), 303)
    return redirect(url_for(".show", slug=recipe.slug), 303)


@bp.route("/recipes/new", methods=["GET", "POST"])
@members_only
def new():
    """Add a recipe."""
    form = RecipeForm()
    if form.validate_on_submit():
        slug = saving.private_slug(form.title.data)
        home = current_user.household_id
        return _save_form(form, Recipe(slug=slug, household_id=home))
    status = 422 if form.errors else 200
    return render_template("edit.html", form=form, recipe=None), status


@bp.route("/recipes/<slug>/edit", methods=["GET", "POST"])
@members_only
def edit(slug):
    """Change a recipe. Its page address stays the same."""
    recipe = _get_recipe(slug, own_recipes())
    form, conflict = RecipeForm(obj=recipe), False
    if form.validate_on_submit():
        try:
            if form.version.data == str(recipe.version):
                return _save_form(form, recipe)
        except StaleDataError:
            # Somebody saved between our check and our own save.
            session().rollback()
            recipe = _get_recipe(slug, own_recipes())
        conflict = True
        # Saving again now means they have seen the warning.
        form.version.data = str(recipe.version)
    if not form.is_submitted():
        form.ingredients.data = "\n".join(x.text for x in recipe.lines)
    status = 409 if conflict else 422 if form.errors else 200
    return render_template(
        "edit.html", form=form, recipe=recipe, conflict=conflict
    ), status


@bp.post("/recipes/<slug>/copy")
@members_only
def copy(slug):
    """Copy a sample recipe into the household, ready to change."""
    recipe = _get_recipe(slug, visible_recipes())
    own = saving.copy_recipe(recipe, current_user.household_id)
    saving.save(session(), own)
    flash("This copy belongs to your household. Change what you like.")
    return redirect(url_for(".edit", slug=own.slug), 303)


@bp.route("/recipes/<slug>/check", methods=["GET", "POST"])
@members_only
def check(slug):
    """Settle the lines we could not read."""
    recipe = _get_recipe(slug, own_recipes())
    unclear = [line for line in recipe.lines if line.status == ASK]
    if not unclear:
        return redirect(url_for(".show", slug=slug), 303)
    # An empty form still carries the token that stops forged posts.
    form = FlaskForm()
    if form.validate_on_submit():
        for line in unclear:
            if request.form.get(f"choice-{line.id}") == "keep":
                line.store(read_as_own(line.text))
                continue
            text = request.form.get(f"text-{line.id}", "").strip()
            if text and len(text) <= LONGEST_LINE:
                line.store(read_line(text))
        saving.save(session(), recipe)
        return _after_saving(recipe)
    return render_template(
        "check.html",
        form=form,
        recipe=recipe,
        unclear=unclear,
        longest=LONGEST_LINE,
    )


@bp.route("/recipes/<slug>/delete", methods=["GET", "POST"])
@members_only
def delete(slug):
    """Ask first, then delete a recipe. Planned meals stay."""
    recipe = _get_recipe(slug, own_recipes())
    form = FlaskForm()
    if form.validate_on_submit():
        db = session()
        db.delete(recipe)
        db.commit()
        flash(f"{recipe.title} was deleted.")
        return redirect(url_for(".index"), 303)
    return render_template("delete.html", form=form, recipe=recipe)
