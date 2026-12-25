"""One database connection pool per app, one session per request."""

from flask import current_app, g
from sqlalchemy import create_engine
from sqlalchemy.orm import Session


def driver_url(url):
    """Hosts give "postgres://". SQLAlchemy needs the driver's name."""
    for start in ("postgresql://", "postgres://"):
        if url.startswith(start):
            return "postgresql+psycopg://" + url.removeprefix(start)
    return url


def init_app(app):
    """Attach the database to the app."""
    # pre_ping replaces a connection the host closed while we slept.
    app.extensions["db"] = create_engine(
        driver_url(app.config["DATABASE_URL"]),
        pool_pre_ping=True,
        pool_size=4,
        max_overflow=2,
    )
    app.teardown_appcontext(_close)


def session():
    """Return this request's session."""
    if "db" not in g:
        g.db = Session(current_app.extensions["db"])
    return g.db


def _close(error):
    # Anything not committed is undone here.
    db = g.pop("db", None)
    if db is not None:
        db.close()
