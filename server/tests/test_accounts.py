"""Tests for signing up, signing in and staying signed in."""

import re

import pytest

from .conftest import PASSWORD, emailed_link, emails, sign_up

AMA = {"email": "ama@example.com", "password": PASSWORD}


LIVE_SETTINGS = ("MAIL_KEY", "MAIL_FROM", "CONTACT_NAME", "CONTACT_EMAIL")


def sign_in(browser, password=PASSWORD, address="ama@example.com", to=""):
    data = {"email": address, "password": password}
    return browser.post(f"/sign-in{to}", data=data)


def signed_in(browser):
    return browser.get("/household").status_code == 200


@pytest.mark.parametrize("address", ["", "ama", "ama@example", "a b@c.de"])
def test_a_wrong_address_gets_no_email(make_app, address):
    browser = make_app().test_client()
    for page in ("/sign-up", "/forgot"):
        done = browser.post(page, data={"email": address})
        assert done.status_code == 422
    assert emails(browser) == []


@pytest.mark.parametrize(
    "change",
    [
        {"name": " "},
        {"password": "short"},
        {"password": "aaaaaaaaaaaaaaaa"},
        {"password": "my kitchen words"},
        {"password": "long words " * 12},
    ],
)
def test_weak_sign_ups_are_refused(make_app, change):
    browser = make_app().test_client()
    link = emailed_link(browser, "kitchen@example.com")
    data = {"name": "Ama", "password": PASSWORD}
    assert browser.post(link, data={**data, **change}).status_code == 422
    assert not signed_in(browser)
    # A mistake does not use the link up.
    assert browser.post(link, data=data).status_code == 303
    assert signed_in(browser)


def test_a_password_is_never_stored_or_shown(client, make_app):
    from app.db import session
    from app.models import Member

    app = make_app()
    with app.app_context():
        member = session().query(Member).one()
        assert member.password_hash.startswith("$argon2id$")
        assert PASSWORD not in member.password_hash
    page = app.test_client().post("/sign-in", data={**AMA, "email": ""})
    assert PASSWORD not in page.text


def test_a_wrong_password_and_a_wrong_address_look_the_same(client, make_app):
    other = make_app().test_client()
    pages = [
        sign_in(other, "wrong password here"),
        sign_in(other, address="nobody@example.com"),
    ]
    assert {p.status_code for p in pages} == {422}
    for page in pages:
        assert "email address or password is not right" in page.text


def test_guessing_is_stopped_after_ten_tries(client, make_app):
    other = make_app().test_client()
    codes = [sign_in(other, f"guess {n}").status_code for n in range(11)]
    assert codes == [422] * 10 + [429]
    # Even the right password has to wait now.
    assert sign_in(other).status_code == 429


def test_signing_out_ends_the_visit(client):
    assert signed_in(client)
    client.post("/sign-out")
    assert not signed_in(client)


def test_a_new_password_signs_out_other_devices(client, make_app):
    phone = make_app().test_client()
    sign_in(phone)
    new = "five other plain words"
    data = {"current": "not the right one", "password": new}
    assert client.post("/password", data=data).status_code == 422
    assert signed_in(phone)
    data["current"] = PASSWORD
    assert client.post("/password", data=data).status_code == 303
    assert signed_in(client)
    assert not signed_in(phone)
    assert sign_in(phone).status_code == 422
    assert sign_in(phone, new).status_code == 303


@pytest.mark.parametrize(
    ("asked", "sent"),
    [
        ("/recipes/new", "/recipes/new"),
        ("https://evil.example", "/"),
        ("//evil.example", "/"),
        ("/\\evil.example", "/"),
        ("/\t/evil.example", "/"),
        ("javascript:alert(1)", "/"),
    ],
)
def test_signing_in_never_leads_to_another_site(client, asked, sent):
    client.post("/sign-out")
    from urllib.parse import quote

    done = sign_in(client, to=f"?next={quote(asked, safe='')}")
    assert done.location == sent


def test_a_changed_cookie_is_refused(client):
    client.set_cookie("session", "eyJfdXNlcl9pZCI6IjE6eCJ9.aaaa.bbbb")
    assert not signed_in(client)


def test_forged_forms_are_refused(make_app):
    app = make_app(WTF_CSRF_ENABLED=True)
    browser = app.test_client()

    def send(address, data):
        assert browser.post(address, data=data).status_code == 400
        page = browser.get(address).text
        found = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', page)
        return browser.post(address, data={**data, "csrf_token": found[1]})

    send("/sign-up", {"email": AMA["email"]})
    text = emails(browser)[-1]["textContent"]
    link = re.search(r"/start/\S+", text)[0]
    done = send(link, {"name": "Ama", "password": PASSWORD})
    assert done.status_code == 303
    # These have no form class, so check that they are covered as well.
    for address in ("/sign-out", "/household/invitations"):
        assert browser.post(address).status_code == 400
    assert signed_in(browser)


def test_private_pages_are_not_kept_by_the_browser(client):
    assert client.get("/").headers["Cache-Control"] == "no-store"
    client.post("/sign-out")
    assert "no-store" not in client.get("/").headers.get("Cache-Control", "")


def test_a_character_the_database_refuses_is_handled(client):
    assert client.get("/?q=%00").status_code == 400
    assert client.post("/sign-in", data={"email": "\0"}).status_code == 400


def test_the_live_site_uses_secure_cookies_and_links(monkeypatch, make_app):
    monkeypatch.setenv("APP_ENV", "production")
    ready = dict.fromkeys(LIVE_SETTINGS, "x@example.com")
    browser = make_app(**ready, SITE_URL="https://pot.example").test_client()
    https = {"X-Forwarded-Proto": "https", "Host": "evil.example"}
    browser.post("/sign-up", data={"email": AMA["email"]}, headers=https)
    text = emails(browser)[-1]["textContent"]
    assert "evil" not in text
    link = re.search(r"https://pot\.example(/start/\S+)", text)[1]
    done = browser.post(
        link, data={"name": "Ama", "password": PASSWORD}, headers=https
    )
    cookie = done.headers["Set-Cookie"]
    assert all(x in cookie for x in ("Secure", "HttpOnly", "SameSite=Lax"))


def test_two_people_can_start_two_households(client, make_app):
    kofi = sign_up(make_app().test_client(), "Kofi")
    assert "Kofi&#39;s kitchen" in kofi.get("/household").text
    assert "Ama" not in kofi.get("/household").text
