"""A real PostgreSQL test database, emptied after every test."""

import os
import re

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app import create_app
from app.db import session

DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql://potandplenty:dev_potandplenty@127.0.0.1:5441"
    "/potandplenty_test",
)


PASSWORD = "four plain words here"


def empty(db):
    """Remove everything. For few rows this is faster than TRUNCATE."""
    for table in (
        "recipe",
        "member",
        "household",
        "attempt",
        "email_link",
    ):
        db.execute(text(f"DELETE FROM {table}"))  # noqa: S608
    db.commit()


def emails(browser):
    """Return every email the site has sent, newest last."""
    return browser.application.extensions.setdefault("outbox", [])


def emailed_link(browser, email, page="/sign-up"):
    """Ask for a link at this page, and read it from the email."""
    assert browser.post(page, data={"email": email}).status_code == 200
    message = emails(browser)[-1]
    assert message["to"] == [{"email": email}]
    found = re.search(r"http://localhost:8100(/\S+)", message["textContent"])
    return found[1]


def finish(browser, link, name):
    """Fill in the form behind an emailed link."""
    return browser.post(link, data={"name": name, "password": PASSWORD})


def sign_up(browser, name):
    """Make an account and a household, and stay signed in."""
    link = emailed_link(browser, f"{name.lower()}@example.com")
    done = finish(browser, link, name)
    assert done.status_code == 303
    return browser


@pytest.fixture(scope="session")
def database():
    """Build the tables the same way the live site does."""
    # The tests empty every table, so never point them anywhere else.
    assert DATABASE_URL.split("?")[0].endswith("_test")
    os.environ["DATABASE_URL"] = DATABASE_URL
    command.upgrade(Config("alembic.ini"), "head")
    return DATABASE_URL


@pytest.fixture
def make_app(database):
    """Return a function that builds an app with extra settings."""
    apps = []

    def build(**config):
        app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test",
                "DATABASE_URL": database,
                "WTF_CSRF_ENABLED": False,
                "ALLOW_ACCOUNTS": True,
                "BEHIND_CLOUDFLARE": False,
                **config,
            }
        )
        apps.append(app)
        return app

    yield build
    for app in apps:
        with app.app_context():
            empty(session())
        app.extensions["db"].dispose()


@pytest.fixture
def client(make_app):
    """Return a browser signed in as Ama, who owns a household."""
    return sign_up(make_app().test_client(), "Ama")
