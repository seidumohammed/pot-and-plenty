"""Tests that households stay private, and that people can share one."""

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import func, select, update

from app.db import session
from app.models import Household, Invitation, Member, Recipe

from .conftest import emailed_link, finish, sign_up
from .test_recipes import add, change, titles

# Pages that a person without an account may open.
PUBLIC = {
    "static",
    "_healthy",
    "recipes.index",
    "recipes.show",
    "reader.read",
    "accounts.sign_up",
    "accounts.sign_in",
    "accounts.sign_out",
    "accounts.join",
    "accounts.start",
    "accounts.forgot",
    "accounts.reset",
    "_privacy",
}


@pytest.fixture
def app(make_app):
    return make_app()


@pytest.fixture
def ama(app):
    return sign_up(app.test_client(), "Ama")


@pytest.fixture
def kofi(app):
    return sign_up(app.test_client(), "Kofi")


def every_address(app, **values):
    """Yield each page's name, method and address."""
    with app.test_request_context():
        adapter = app.create_url_adapter(None) or app.url_map.bind("localhost")
        for rule in app.url_map.iter_rules():
            chosen = {name: values[name] for name in rule.arguments}
            for method in rule.methods - {"HEAD", "OPTIONS"}:
                yield (
                    rule.endpoint,
                    method,
                    adapter.build(rule.endpoint, chosen, method),
                )


def invitation(owner):
    owner.post("/household/invitations")
    page = owner.get("/household").text
    return re.search(r'value="http://localhost(/join/[^"]+)"', page)[1]


def join(app, link, name):
    browser = app.test_client()
    page = browser.get(link)
    if page.status_code == 410:
        return browser, page
    start = emailed_link(browser, f"{name.lower()}@example.com", link)
    return browser, finish(browser, start, name)


def member_id(app, name):
    with app.app_context():
        return session().scalar(select(Member.id).where(Member.name == name))


def values_for(app, recipe):
    with app.app_context():
        invited = session().scalar(select(Invitation.id))
    return {
        "slug": recipe.rsplit("/", 1)[1],
        "number": invited or 1,
        "token": "wrong",
        "filename": "style.css",
    }


def test_every_page_is_closed_to_visitors_unless_listed(app, ama):
    recipe = add(ama).location
    visitor = app.test_client()
    checked = 0
    for name, method, address in every_address(app, **values_for(app, recipe)):
        if name in PUBLIC:
            continue
        page = visitor.open(address, method=method)
        assert page.status_code == 303, (method, address)
        assert page.location.startswith("/sign-in"), (method, address)
        checked += 1
    assert checked >= 15
    assert visitor.get(recipe).status_code == 404


def test_another_household_cannot_open_or_change_a_recipe(app, ama, kofi):
    recipe = add(ama).location
    ama.get("/")  # Shows the "saved" message, which appears once.
    before = ama.get(recipe).text
    checked = 0
    for name, method, address in every_address(app, **values_for(app, recipe)):
        if "recipes." not in name or recipe not in address:
            continue
        page = kofi.open(address, method=method)
        assert page.status_code == 404, (method, address)
        checked += 1
    assert checked >= 8
    assert ama.get(recipe).text == before
    assert titles(kofi.get("/")) == []
    assert titles(kofi.get("/?q=pancakes")) == []
    assert "British" not in kofi.get("/").text


def test_an_owner_has_no_power_in_another_household(app, ama, kofi):
    invitation(ama)
    with app.app_context():
        invited = session().scalar(select(Invitation.id))
    who = member_id(app, "Ama")
    for address in (
        f"invitations/{invited}/cancel",
        f"people/{who}/remove",
        f"people/{who}/make-owner",
    ):
        assert kofi.post(f"/household/{address}").status_code == 404
    assert "Waiting to be used" in ama.get("/household").text


def test_a_member_shares_recipes_but_cannot_manage_people(app, ama):
    recipe = add(ama).location
    esi, done = join(app, invitation(ama), "Esi")
    assert done.status_code == 303
    assert titles(esi.get("/")) == ["Pancakes"]
    assert change(esi, recipe, title="Crepes").status_code == 303
    assert titles(ama.get("/")) == ["Crepes"]
    who = member_id(app, "Ama")
    assert esi.post("/household/invitations").status_code == 403
    assert esi.post(f"/household/people/{who}/remove").status_code == 403
    assert esi.post(f"/household/people/{who}/make-owner").status_code == 403


def test_an_invitation_works_once(app, ama):
    link = invitation(ama)
    assert "/join/" not in ama.get("/household").text
    assert join(app, link, "Esi")[1].status_code == 303
    assert join(app, link, "Yaw")[1].status_code == 410
    assert member_id(app, "Yaw") is None


def test_two_people_cannot_use_one_invitation_together(app, ama):
    for turn in range(3):
        link = invitation(ama)
        names = [f"One{turn}", f"Two{turn}"]
        browser = app.test_client()
        starts = [
            emailed_link(browser, f"{name.lower()}@example.com", link)
            for name in names
        ]
        with ThreadPoolExecutor(2) as pool:
            done = pool.map(
                lambda x, n: finish(app.test_client(), x, n), starts, names
            )
        assert sorted(x.status_code for x in done) == [303, 410]


def test_the_database_never_holds_a_working_link(app, ama):
    token = invitation(ama).rsplit("/", 1)[1]
    with app.app_context():
        stored = session().scalar(select(Invitation.token_hash))
    assert token not in stored
    assert app.test_client().get(f"/join/{stored}").status_code == 410


def test_old_and_cancelled_invitations_do_not_work(app, ama):
    old = invitation(ama)
    with app.app_context():
        days = Invitation.expires_at - timedelta(days=7)
        session().execute(update(Invitation).values(expires_at=days))
        session().commit()
    assert join(app, old, "Esi")[1].status_code == 410
    new = invitation(ama)
    page = ama.get("/household").text
    cancel = re.search(r'action="([^"]+/cancel)"', page)[1]
    assert ama.post(cancel).status_code == 303
    assert join(app, new, "Esi")[1].status_code == 410


def test_only_ten_invitations_can_wait(app, ama):
    for _ in range(12):
        ama.post("/household/invitations")
    with app.app_context():
        assert session().scalar(select(func.count(Invitation.id))) == 10


def test_somebody_alone_brings_their_recipes(app, ama, kofi):
    add(kofi, title="Kofi's stew")
    link = invitation(ama)
    assert "Join Ama&#39;s kitchen?" in kofi.get(link).text
    assert kofi.post(link).status_code == 303
    assert titles(ama.get("/")) == ["Kofi&#39;s stew"]
    with app.app_context():
        assert session().scalar(select(func.count(Household.id))) == 1


def test_somebody_who_shares_must_leave_first(app, ama, kofi):
    join(app, invitation(kofi), "Esi")
    link = invitation(ama)
    page = kofi.post(link)
    assert "Leave your household first" in page.text
    assert "Kofi" not in ama.get("/household").text
    # The link was not used up.
    assert join(app, link, "Yaw")[1].status_code == 303


def test_an_owner_cannot_use_their_own_link(ama):
    link = invitation(ama)
    assert "already in" in ama.post(link).text


def test_a_removed_person_loses_access_at_once(app, ama):
    recipe = add(ama).location
    esi, _ = join(app, invitation(ama), "Esi")
    mine = add(esi, title="Esi's soup").location
    spare = invitation(ama)
    who = member_id(app, "Esi")
    assert "Remove Esi?" in ama.get(f"/household/people/{who}/remove").text
    ama.post(f"/household/people/{who}/remove")
    assert esi.get(recipe).status_code == 404
    assert esi.get(mine).status_code == 404
    assert ama.get(mine).status_code == 200
    # They may have seen a link, so the open ones stop as well.
    assert esi.get(spare).status_code == 410
    assert "Esi&#39;s kitchen" in esi.get("/household").text


def test_the_owner_hands_over_and_leaves(app, ama):
    esi, _ = join(app, invitation(ama), "Esi")
    ama.post("/household/leave")
    assert "Esi" in ama.get("/household").text
    who = member_id(app, "Esi")
    ama.post(f"/household/people/{who}/make-owner")
    assert ama.post("/household/invitations").status_code == 403
    assert esi.post("/household/invitations").status_code == 303
    ama.post("/household/leave")
    assert "Esi" not in ama.get("/household").text


def test_a_sample_can_be_copied_but_not_changed(app, ama, kofi):
    sample = add(ama).location
    with app.app_context():
        session().execute(update(Recipe).values(household_id=None))
        session().commit()
    for page in ("edit", "check", "delete"):
        assert ama.post(f"{sample}/{page}").status_code == 404
    assert "Make our own copy" in ama.get(sample).text
    copied = ama.post(f"{sample}/copy").location.removesuffix("/edit")
    assert change(ama, copied, title="Our pancakes").status_code == 303
    assert titles(ama.get("/?q=eggs")) == ["Our pancakes", "Pancakes"]
    assert titles(kofi.get("/")) == ["Pancakes"]


def test_the_public_site_has_no_accounts(make_app, ama):
    app = make_app(ALLOW_ACCOUNTS=False)
    visitor = app.test_client()
    assert "Sign in" not in visitor.get("/").text
    values = {
        "slug": "x",
        "number": 1,
        "token": "x",
        "filename": "style.css",
    }
    open_pages = {
        "static",
        "_healthy",
        "_privacy",
        "recipes.index",
        "reader.read",
    }
    for name, method, address in every_address(app, **values):
        if name not in open_pages:
            page = visitor.open(address, method=method)
            assert page.status_code == 404, (method, address)


def test_accounts_are_off_unless_asked_for(monkeypatch, database):
    from app import create_app

    monkeypatch.setenv("ALLOW_ACCOUNTS", "")
    assert create_app().config["ALLOW_ACCOUNTS"] is False
