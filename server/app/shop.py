"""What a phone in the shop talks to."""

from flask import Blueprint, abort, current_app, request
from flask_login import current_user

from . import csrf, ticks
from .access import members_only
from .db import session

bp = Blueprint("shop", __name__)


@bp.post("/list/ticks")
@csrf.exempt
@members_only
def save():
    """Store the ticks a phone has collected.

    The token in the page ends after an hour, and a phone may be out of
    reach for longer. So this asks for a header instead. A form on
    another site cannot send one, and a script there would need our
    permission first, which we never give.
    """
    ours = request.headers.get("Sec-Fetch-Site", "same-origin")
    if "X-Ticks" not in request.headers or ours != "same-origin":
        abort(400)
    actions = request.get_json(silent=True)
    if not isinstance(actions, list) or len(actions) > ticks.MOST_AT_ONCE:
        abort(400)
    done, refused = ticks.save(session(), current_user, actions)
    return {"done": done, "refused": refused}


@bp.get("/list-worker.js")
@members_only
def worker():
    """Send the script that keeps a copy of the list on the phone.

    A script may only look after pages beside or below its own address,
    so it cannot live with the other files in /static.
    """
    return current_app.send_static_file("list-worker.js")
