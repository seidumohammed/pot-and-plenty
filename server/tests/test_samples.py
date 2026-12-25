"""Tests that only read, sharing one set of sample recipes."""

import re

import pytest
from sqlalchemy import event, select, text

from app import create_app
from app.db import session
from app.models import Recipe
from seed.load import load, sample_recipes


def titles(page):
    return re.findall(r'<li>\s*<a href="[^"]+">([^<]+)</a>', page.text)


@pytest.fixture(scope="module")
def full(database):
    app = create_app(
        {"TESTING": True, "SECRET_KEY": "test", "DATABASE_URL": database}
    )
    with app.app_context():
        load(session())
    yield app
    with app.app_context():
        session().execute(text("TRUNCATE recipe CASCADE"))
        session().commit()
    app.extensions["db"].dispose()


def test_every_sample_recipe_loads_once(full):
    assert len(sample_recipes()) == 40
    with full.app_context():
        assert load(session()) == 0
        assert len(session().scalars(select(Recipe)).all()) == 40


def test_every_sample_recipe_opens_at_any_size(full):
    client = full.test_client()
    with full.app_context():
        slugs = session().scalars(select(Recipe.slug)).all()
    for slug in slugs:
        for serves in (1, 7):
            page = client.get(f"/recipes/{slug}?serves={serves}")
            assert page.status_code == 200
            assert "not changed" not in page.text


@pytest.mark.parametrize(
    ("words", "first"),
    [
        ("eggplant", "Aubergine and lentil bake"),
        ("zucchini", "Vegetable stew with basil"),
        ("OKRA", "Coconut fish stew with okra"),
        ("lentil soup", "Carrot and lentil soup"),
        ("a curry with chickpeas", "Weeknight chickpea curry"),
    ],
)
def test_search_knows_other_names(full, words, first):
    page = full.test_client().get("/", query_string={"q": words})
    assert titles(page)[0] == first


def test_filters_work_together(full):
    page = full.test_client().get("/?cuisine=Italian&quick=1")
    assert titles(page) == [
        "Spaghetti with tomato and basil",
        "Spinach pasta with lemon and ricotta",
    ]


@pytest.mark.parametrize("words", ["zzz", "%%%", "' OR 1=1 --", "a:*&!"])
def test_odd_searches_find_nothing_and_do_not_fail(full, words):
    page = full.test_client().get("/", query_string={"q": words})
    assert page.status_code == 200
    assert "Nothing matches" in page.text


def test_the_list_needs_few_database_queries(full):
    client, seen = full.test_client(), []
    engine = full.extensions["db"]
    event.listen(engine, "before_cursor_execute", lambda *a: seen.append(a[2]))
    client.get("/")
    assert len(seen) <= 3


def test_htmx_gets_only_the_part_that_changes(full):
    client = full.test_client()
    part = client.get("/?q=okra", headers={"HX-Target": "results"})
    assert "<html" not in part.text
    assert titles(part) == ["Coconut fish stew with okra"]
    assert "HX-Request" in part.headers["Vary"]
