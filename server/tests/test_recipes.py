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


def version(client, recipe):
    page = client.get(f"{recipe}/edit").text
    return re.search(r'name="version"[^>]*value="(\d+)"', page)[1]


def change(client, recipe, number=None, **changes):
    number = number or version(client, recipe)
    data = {**PANCAKES, "version": number, **changes}
    return client.post(f"{recipe}/edit", data=data)


def titles(page):
    return re.findall(r'<li>\s*<a href="[^"]+">([^<]+)</a>', page.text)


@pytest.mark.parametrize(
    ("serves", "eggs"),
    [("8", "4"), ("1", "½"), ("0", "½"), ("999", "25"), ("many", "2")],
)
def test_servings_change_the_amounts(client, serves, eggs):
    page = client.get(f"{add(client).location}?serves={serves}")
    amounts = re.findall(r'class="amount">([^<]*)<', page.text)
    assert amounts[1] == eggs


def test_a_new_recipe_is_saved_and_can_be_found(client):
    saved = add(client)
    assert saved.status_code == 303
    assert re.fullmatch("/recipes/pancakes-[0-9a-f]{8}", saved.location)
    assert titles(client.get("/?q=eggs")) == ["Pancakes"]


def test_two_recipes_can_share_a_name(client):
    assert add(client).location != add(client).location
    assert titles(client.get("/")) == ["Pancakes", "Pancakes"]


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


def test_unclear_lines_are_asked_about_and_settled(client):
    saved = add(client, ingredients="2 eggs\n200 ml oat milk\n1 cup zorp")
    assert saved.location.endswith("/check")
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
    assert f"{settled.location}/check" == saved.location
    page = client.get(f"{settled.location}?serves=8")
    assert "400 ml" in page.text
    assert "oat milk" in page.text
    assert "2 cups" in page.text


def test_a_kept_line_is_not_asked_about_again(client):
    check = add(client, ingredients="200 ml oat milk").location
    page = client.get(check)
    line = re.search(r'name="text-(\d+)"', page.text)[1]
    recipe = client.post(check, data={f"choice-{line}": "keep"}).location
    again = change(client, recipe, ingredients="2 eggs\n200 ml oat milk")
    assert again.location == recipe


def test_editing_keeps_the_page_address(client):
    recipe = add(client).location
    assert change(client, recipe, title="Crepes").location == recipe
    assert "Crepes" in client.get(recipe).text
    assert titles(client.get("/?q=pancakes")) == []


def test_two_people_cannot_overwrite_each_other(client):
    recipe = add(client).location
    seen = version(client, recipe)
    # Only an amount changes, which must still count as a change.
    more = PANCAKES["ingredients"].replace("2 eggs", "3 eggs")
    assert change(client, recipe, seen, ingredients=more).status_code == 303
    late = change(client, recipe, seen, title="Late pancakes")
    assert late.status_code == 409
    assert "Late pancakes" in late.text
    assert titles(client.get("/")) == ["Pancakes"]
    assert "3" in client.get(recipe).text
    # Saving again, after the warning, replaces the other version.
    number = re.search(r'name="version"[^>]*value="(\d+)"', late.text)[1]
    assert change(client, recipe, number, title="Mine").status_code == 303


def test_deleting_asks_first(client):
    recipe = add(client).location
    assert "cannot be undone" in client.get(f"{recipe}/delete").text
    assert client.get(recipe).status_code == 200
    client.post(f"{recipe}/delete")
    assert client.get(recipe).status_code == 404


def test_typed_code_is_shown_and_never_run(client):
    bad = "<script>alert(1)</script>"
    saved = add(
        client, title=bad, summary=bad, method=bad, ingredients="1 egg"
    )
    for address in ("/", saved.location):
        page = client.get(address)
        assert page.status_code == 200
        assert "<script>alert" not in page.text


def test_the_health_check_answers(client):
    assert client.get("/healthz").json == {"status": "ok"}
