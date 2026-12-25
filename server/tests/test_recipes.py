"""Tests for the recipe pages, against a real database."""

import re

import pytest

PANCAKES = {
    "title": "Pancakes",
    "summary": "Thin ones, for lemon and sugar.",
    "cuisine": "British",
    "minutes": "20",
    "servings": "4",
    "measures": "metric",
    "ingredients": "200 g plain flour\n2 eggs\n1/3 cup milk",
    "method": "Mix it all.\nFry thinly.",
}


def add(client, **changes):
    return client.post("/recipes/new", data={**PANCAKES, **changes})


def titles(page):
    return re.findall(r'<li>\s*<a href="[^"]+">([^<]+)</a>', page.text)


@pytest.mark.parametrize(
    ("serves", "eggs"),
    [("8", "4"), ("1", "½"), ("0", "½"), ("999", "25"), ("many", "2")],
)
def test_servings_change_the_amounts(client, serves, eggs):
    add(client)
    page = client.get(f"/recipes/pancakes?serves={serves}")
    amounts = re.findall(r'class="amount">([^<]*)<', page.text)
    assert amounts[1] == eggs


def test_a_new_recipe_is_saved_and_can_be_found(client):
    saved = add(client)
    assert saved.status_code == 303
    assert saved.location == "/recipes/pancakes"
    assert titles(client.get("/?q=eggs")) == ["Pancakes"]


def test_two_recipes_can_share_a_name(client):
    add(client)
    assert add(client).location == "/recipes/pancakes-2"
    assert add(client, title="New").location == "/recipes/new-2"


@pytest.mark.parametrize(
    "change",
    [
        {"title": " "},
        {"servings": "0"},
        {"servings": "lots"},
        {"minutes": "5000"},
        {"ingredients": "1 egg\n" * 61},
        {"method": ""},
        {"measures": "cubits"},
    ],
)
def test_mistakes_are_explained_and_nothing_is_saved(client, change):
    page = add(client, **change)
    assert page.status_code == 422
    assert "Nothing has been saved yet" in page.text
    assert titles(client.get("/")) == []


def test_unclear_lines_are_asked_about_and_settled(client, make_app):
    saved = add(client, ingredients="2 eggs\n200 ml oat milk\n1 cup zorp")
    assert saved.location == "/recipes/pancakes/check"
    page = client.get(saved.location)
    first, second = re.findall(r'name="text-(\d+)"', page.text)

    settled = client.post(
        saved.location,
        data={
            f"choice-{first}": "keep",
            f"choice-{second}": "again",
            f"text-{second}": "1 cup flour",
        },
    )
    assert settled.location == "/recipes/pancakes"
    page = client.get("/recipes/pancakes?serves=8")
    assert "400 ml" in page.text
    assert "oat milk" in page.text
    assert "2 cups" in page.text


def test_a_kept_line_is_not_asked_about_again(client):
    add(client, ingredients="200 ml oat milk")
    page = client.get("/recipes/pancakes/check")
    line = re.search(r'name="text-(\d+)"', page.text)[1]
    client.post("/recipes/pancakes/check", data={f"choice-{line}": "keep"})
    again = client.post(
        "/recipes/pancakes/edit",
        data={**PANCAKES, "ingredients": "2 eggs\n200 ml oat milk"},
    )
    assert again.location == "/recipes/pancakes"


def test_editing_keeps_the_page_address(client):
    add(client)
    client.post("/recipes/pancakes/edit", data={**PANCAKES, "title": "Crepes"})
    assert "Crepes" in client.get("/recipes/pancakes").text
    assert titles(client.get("/?q=pancakes")) == []


def test_deleting_asks_first(client):
    add(client)
    assert "cannot be undone" in client.get("/recipes/pancakes/delete").text
    assert client.get("/recipes/pancakes").status_code == 200
    client.post("/recipes/pancakes/delete")
    assert client.get("/recipes/pancakes").status_code == 404


def test_typed_code_is_shown_and_never_run(client):
    bad = "<script>alert(1)</script>"
    add(client, title=bad, summary=bad, method=bad, ingredients="1 egg")
    for address in ("/", "/recipes/script-alert-1-script"):
        page = client.get(address)
        assert page.status_code == 200
        assert "<script>alert" not in page.text


def test_the_public_site_cannot_be_changed(make_app):
    editor = make_app().test_client()
    add(editor)
    visitor = make_app(ALLOW_EDITING=False).test_client()
    assert "Edit recipe" not in visitor.get("/recipes/pancakes").text
    assert "Add a recipe" not in visitor.get("/").text
    for address in ("new", "pancakes/edit", "pancakes/check"):
        assert visitor.get(f"/recipes/{address}").status_code == 404
        assert visitor.post(f"/recipes/{address}").status_code == 404
    assert visitor.post("/recipes/pancakes/delete").status_code == 404
    assert visitor.get("/recipes/pancakes").status_code == 200


def test_editing_is_off_unless_asked_for(monkeypatch, database):
    from app import create_app

    monkeypatch.setenv("ALLOW_EDITING", "")
    assert create_app().config["ALLOW_EDITING"] is False


def test_the_health_check_answers(client):
    assert client.get("/healthz").json == {"status": "ok"}
