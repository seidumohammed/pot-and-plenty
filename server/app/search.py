"""Finding recipes by dish, cuisine or ingredient.

Each recipe keeps a list of the words it can be found by. The list
includes the other names of its foods, so "eggplant" finds aubergine.
"""

from sqlalchemy import func, literal_column, select

from kitchen.words import tokens

from .models import IngredientLine, Recipe

QUICK_MINUTES = 30
# "Curry with rice" should not need the word "with".
SMALL_WORDS = set("a an and the with in on for to or some my".split())


def _weighted(text, weight):
    # Our own word list makes words singular. PostgreSQL's "simple"
    # setting then leaves them as they are.
    words = func.to_tsvector("simple", " ".join(tokens(text)))
    # The weight is always A, B, C or D from the code below.
    return func.setweight(words, literal_column(f"'{weight}'"))


def search_words(recipe):
    """Build the words for one recipe, most important first."""
    foods = [r.food for r in (x.reading() for x in recipe.lines) if r.food]
    names = " ".join(food.name for food in foods)
    others = " ".join(n for food in foods for n in food.other_names)
    return (
        _weighted(recipe.title, "A")
        .concat(_weighted(f"{recipe.cuisine} {names}", "B"))
        .concat(_weighted(others, "C"))
        .concat(_weighted(recipe.summary, "D"))
    )


def find_recipes(db, words="", cuisine="", quick=False):
    """Return recipes that match every word, best match first."""
    query = select(Recipe)
    wanted = [w for w in tokens(words) if w not in SMALL_WORDS]
    if words.strip():
        if not wanted:
            return []
        match = func.plainto_tsquery("simple", " ".join(wanted))
        query = query.where(Recipe.search.op("@@")(match)).order_by(
            func.ts_rank(Recipe.search, match).desc()
        )
    if cuisine:
        query = query.where(Recipe.cuisine == cuisine)
    if quick:
        query = query.where(Recipe.minutes <= QUICK_MINUTES)
    return db.scalars(query.order_by(Recipe.title)).all()


def cuisines(db):
    """Return every cuisine in use, in order."""
    query = select(Recipe.cuisine).distinct().order_by(Recipe.cuisine)
    return db.scalars(query).all()


def recipes_to_check(db):
    """Return the ids of recipes with a line nobody has settled."""
    query = select(IngredientLine.recipe_id).where(
        IngredientLine.status == "ask"
    )
    return set(db.scalars(query))
