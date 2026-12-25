"""A real PostgreSQL test database, emptied after every test."""

import os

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
                "ALLOW_EDITING": True,
                **config,
            }
        )
        apps.append(app)
        return app

    yield build
    for app in apps:
        with app.app_context():
            session().execute(text("TRUNCATE recipe CASCADE"))
            session().commit()
        app.extensions["db"].dispose()


@pytest.fixture
def client(make_app):
    """Return a browser for an app that allows editing."""
    return make_app().test_client()
