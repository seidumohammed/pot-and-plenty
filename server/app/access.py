"""Who may see and change what.

Every page starts its queries here, so no page can forget the rule. A
recipe from another household is "not found", never "not allowed",
because that would tell people it exists.
"""

from functools import wraps

from flask import abort, current_app, redirect, request, url_for
from flask_login import current_user
from sqlalchemy import or_, select

from .models import BoughtTick, PlannedMeal, Recipe


def members_only(view):
    """Send visitors to the sign-in page first."""

    @wraps(view)
    def guarded(*args, **kwargs):
        if not current_app.config["ALLOW_ACCOUNTS"]:
            abort(404)
        if not current_user.is_authenticated:
            # Only a page can be opened again later, not a button press.
            back = request.path if request.method == "GET" else None
            return redirect(url_for("accounts.sign_in", next=back), 303)
        return view(*args, **kwargs)

    return guarded


def owner_only(view):
    """Allow only the household's owner."""

    @members_only
    @wraps(view)
    def guarded(*args, **kwargs):
        if not current_user.is_owner:
            abort(403)
        return view(*args, **kwargs)

    return guarded


def visible_recipes():
    """Select the sample recipes, plus the household's own."""
    samples = Recipe.household_id.is_(None)
    if not current_user.is_authenticated:
        return select(Recipe).where(samples)
    own = Recipe.household_id == current_user.household_id
    return select(Recipe).where(or_(samples, own))


def own_recipes():
    """Select only recipes that this household may change."""
    # With no household, the check below would match the samples.
    if not current_user.is_authenticated:
        raise PermissionError("Sign in before asking for own recipes.")
    return select(Recipe).where(
        Recipe.household_id == current_user.household_id
    )


def own_meals():
    """Select only meals that this household planned."""
    return select(PlannedMeal).where(
        PlannedMeal.household_id == current_user.household_id
    )


def own_ticks():
    """Select only what this household ticked, and did not untick."""
    return select(BoughtTick).where(
        BoughtTick.household_id == current_user.household_id,
        BoughtTick.removed_at.is_(None),
    )
