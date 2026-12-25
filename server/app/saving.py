"""Saving recipes: ingredient lines, page addresses and search words."""

import re
import secrets

from sqlalchemy import select

from kitchen.reader import KEPT, read_as_own, read_lines
from kitchen.words import plain

from .models import IngredientLine, Recipe
from .search import search_words


def set_ingredients(recipe, text):
    """Read the pasted text and make it the recipe's lines."""
    # A line the person already chose to keep is not asked about again.
    kept = {line.text for line in recipe.lines if line.status == KEPT}
    readings = [
        read_as_own(r.text) if r.text in kept else r for r in read_lines(text)
    ]
    lines = []
    for position, reading in enumerate(readings):
        line = IngredientLine(position=position)
        line.store(reading)
        lines.append(line)
    recipe.lines = lines


def free_slug(db, title):
    """Make a page address from the title that no recipe has yet."""
    words = re.findall(r"[a-z0-9]+", plain(title))
    base = "-".join(words)[:80].strip("-") or "recipe"
    # "New" is the page for adding a recipe.
    taken = set(
        db.scalars(select(Recipe.slug).where(Recipe.slug.like(f"{base}%")))
    ) | {"new"}
    slug, number = base, 1
    while slug in taken:
        number += 1
        slug = f"{base}-{number}"
    return slug


def private_slug(title):
    """Make an address for a household's own recipe.

    The random ending stops the address from showing whether another
    household has a recipe with the same name.
    """
    words = re.findall(r"[a-z0-9]+", plain(title))
    base = "-".join(words)[:80].strip("-") or "recipe"
    return f"{base}-{secrets.token_hex(4)}"


def copy_recipe(recipe, household_id):
    """Copy a sample recipe, so the household can change it."""
    names = ("title", "summary", "cuisine", "minutes", "servings")
    copy = Recipe(
        slug=private_slug(recipe.title),
        household_id=household_id,
        measures=recipe.measures,
        method=recipe.method,
        **{name: getattr(recipe, name) for name in names},
    )
    for line in recipe.lines:
        new = IngredientLine(position=line.position)
        new.store(line.reading())
        copy.lines.append(new)
    return copy


def save(db, recipe):
    """Save the recipe and refresh the words it is found by.

    Setting the words changes the recipe's own row every time, so the
    version number goes up even when only an ingredient changed.
    """
    recipe.search = search_words(recipe)
    db.add(recipe)
    db.commit()
