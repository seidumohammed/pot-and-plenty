"""Add the sample recipes to the database.

    python -m seed.load

Adds only the recipes that are missing, so it is safe to run at every
start. A recipe somebody changed is left alone.
"""

import re
from pathlib import Path

from sqlalchemy import select

from app import create_app
from app.db import session
from app.models import Recipe
from app.saving import free_slug, save, set_ingredients
from kitchen.reader import ASK
from kitchen.units import METRIC

FACTS = re.compile(r"(.+) \| (\d+) minutes \| serves (\d+)")


def read_file(text):
    """Yield one dictionary for each recipe in the file."""
    for block in re.split(r"^= ", text, flags=re.MULTILINE)[1:]:
        title, facts, summary, *rest = block.strip().splitlines()
        cuisine, minutes, servings = FACTS.fullmatch(facts).groups()
        yield {
            "title": title,
            "cuisine": cuisine,
            "minutes": int(minutes),
            "servings": int(servings),
            "summary": summary,
            "ingredients": "\n".join(
                x.removeprefix("- ") for x in rest if x.startswith("- ")
            ),
            "method": "\n".join(
                re.sub(r"^\d+\. ", "", x)
                for x in rest
                if not x.startswith("- ")
            ),
        }


def sample_recipes():
    """Return every sample recipe."""
    files = sorted(Path(__file__).parent.glob("recipes_*.txt"))
    return [
        recipe
        for file in files
        for recipe in read_file(file.read_text(encoding="utf-8"))
    ]


def load(db):
    """Add the missing recipes. Return how many were added."""
    samples = select(Recipe.title).where(Recipe.household_id.is_(None))
    present = set(db.scalars(samples))
    added = 0
    for values in sample_recipes():
        if values["title"] in present:
            continue
        ingredients = values.pop("ingredients")
        recipe = Recipe(
            slug=free_slug(db, values["title"]), measures=METRIC, **values
        )
        set_ingredients(recipe, ingredients)
        unclear = [x.text for x in recipe.lines if x.status == ASK]
        if unclear:
            raise SystemExit(f"{recipe.title}: cannot read {unclear}")
        save(db, recipe)
        added += 1
    return added


if __name__ == "__main__":
    with create_app().app_context():
        print(f"Added {load(session())} recipes")
