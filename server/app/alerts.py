"""Telling the owner of the site when a page breaks."""

import time
import traceback
from threading import Lock

from flask import got_request_exception, request

from . import mail

QUIET_SECONDS = 60 * 60
MOST_A_DAY = 10


def init_app(app):
    """Send an email when a page fails."""
    if app.config["CONTACT_EMAIL"]:
        app.extensions["alerts"] = Alerts()
        got_request_exception.connect(_page_failed, app)


class Alerts:
    """Remembers what was reported, so one fault sends one email."""

    def __init__(self):
        """Start with nothing reported."""
        self._sent = {}
        self._lock = Lock()

    def is_new(self, place, now=None):
        """Say whether to report this place, and remember it."""
        now = time.time() if now is None else now
        with self._lock:
            day_ago = now - 24 * 60 * 60
            self._sent = {p: t for p, t in self._sent.items() if t > day_ago}
            if now - self._sent.get(place, 0) < QUIET_SECONDS:
                return False
            if place not in self._sent and len(self._sent) >= MOST_A_DAY:
                return False
            self._sent[place] = now
            return True


def _page_failed(app, exception, **_):
    frame = traceback.extract_tb(exception.__traceback__)[-1]
    place = f"{frame.filename}:{frame.lineno}"
    if not app.extensions["alerts"].is_new(place):
        return
    # Only names of code. The error text could hold somebody's data.
    mail.send(
        app.config["CONTACT_EMAIL"],
        f"Pot & Plenty: {type(exception).__name__}",
        f"A page failed.\n\nPage: {request.method} {request.endpoint}\n"
        f"Error: {type(exception).__name__}\nWhere: {place}\n\n"
        "The full story is in the site's log. The same fault is not "
        "reported again for an hour.\n",
    )
