"""Pages about the people in a household."""

from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask import session as cookie
from flask_login import current_user
from sqlalchemy import select

from . import households
from .access import members_only, owner_only
from .db import session
from .models import Invitation

bp = Blueprint("household", __name__, url_prefix="/household")


def _me():
    return current_user._get_current_object()


def _back():
    return redirect(url_for(".show"), 303)


def _other(member_id):
    return households.find_other(session(), _me(), member_id) or abort(404)


@bp.get("")
@members_only
def show():
    """List the people and the open invitations."""
    db, me = session(), _me()
    # We keep only a hash of the link, so it can be shown just once.
    token = cookie.pop("new_invitation", None)
    link = token and url_for("accounts.join", token=token, _external=True)
    invitations = (
        households.open_invitations(db, me.household_id) if me.is_owner else []
    )
    return render_template(
        "household.html",
        people=households.people(db, me.household_id),
        invitations=invitations,
        link=link,
    )


@bp.post("/invitations")
@owner_only
def invite():
    """Make an invitation link."""
    token = households.invite(session(), current_user.household_id)
    if token:
        cookie["new_invitation"] = token
    else:
        flash("Ten invitations are open. Cancel one first.")
    return _back()


@bp.post("/invitations/<int:number>/cancel")
@owner_only
def cancel(number):
    """Stop an invitation from working."""
    db = session()
    invitation = db.scalar(
        select(Invitation).where(
            Invitation.id == number,
            Invitation.household_id == current_user.household_id,
            Invitation.used_at.is_(None),
        )
    )
    db.delete(invitation or abort(404))
    db.commit()
    flash("Invitation cancelled.")
    return _back()


@bp.route("/people/<int:number>/remove", methods=["GET", "POST"])
@owner_only
def remove(number):
    """Ask first, then remove a person."""
    return _confirm(
        _other(number),
        households.send_away,
        title="Remove {name}?",
        text="They lose access to these recipes at once. They keep their "
        "account and get an empty household. Recipes they added stay here. "
        "Open invitation links stop working.",
        button="Remove",
        done="{name} was removed.",
    )


@bp.route("/people/<int:number>/make-owner", methods=["GET", "POST"])
@owner_only
def make_owner(number):
    """Ask first, then hand the household over."""
    me = _me()
    return _confirm(
        _other(number),
        lambda db, member: households.hand_over(db, me, member),
        title="Make {name} the owner?",
        text="They will be able to invite and remove people, including "
        "you. You will become a member.",
        button="Make owner",
        done="{name} is now the owner.",
    )


@bp.route("/leave", methods=["GET", "POST"])
@members_only
def leave():
    """Ask first, then leave for a household of your own."""
    if current_user.is_owner:
        flash("Make somebody else the owner before you leave.")
        return _back()
    return _confirm(
        _me(),
        households.send_away,
        title="Leave this household?",
        text="You get an empty household of your own. Recipes you added "
        "stay here, so copy anything you want to keep first.",
        button="Leave",
        done="You left the household.",
    )


def _confirm(member, act, *, title, text, button, done):
    name = member.name
    if request.method == "POST":
        if act(session(), member):
            flash(done.format(name=name))
        else:
            flash("Something changed at the same moment. Please look again.")
        return _back()
    return render_template(
        "confirm.html",
        title=title.format(name=name),
        text=text,
        button=button,
        cancel=url_for(".show"),
    )
