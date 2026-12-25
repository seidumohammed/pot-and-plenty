"""Tests for emailed links, limits, alerts and deleting an account."""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import func, select, update

from app import mail
from app.alerts import Alerts
from app.db import session
from app.models import (
    Attempt,
    EmailLink,
    Household,
    Member,
    PlannedMeal,
    Recipe,
)

from .conftest import PASSWORD, emailed_link, emails, finish, sign_up
from .test_accounts import LIVE_SETTINGS, sign_in, signed_in
from .test_households import invitation, join
from .test_recipes import add
from .test_week import plan

AMA = "ama@example.com"
NEW = "five other plain words"


@pytest.fixture
def app(make_app):
    return make_app()


@pytest.fixture
def ama(app):
    return sign_up(app.test_client(), "Ama")


def count(app, table):
    with app.app_context():
        return session().scalar(select(func.count()).select_from(table))


def test_no_account_exists_before_the_link_is_used(app):
    browser = app.test_client()
    link = emailed_link(browser, AMA)
    # Mail scanners open links, so opening one must change nothing.
    assert AMA in browser.get(link).text
    assert count(app, Member) == 0
    assert finish(browser, link, "Ama").status_code == 303
    assert count(app, Member) == 1
    assert finish(app.test_client(), link, "Eve").status_code == 410


def test_the_pages_never_say_who_has_an_account(app, ama):
    visitor = app.test_client()
    for page in ("/sign-up", "/forgot"):
        texts = [
            visitor.post(page, data={"email": email}).text.replace(email, "")
            for email in (AMA, "nobody@example.com")
        ]
        assert texts[0] == texts[1]


def test_a_second_sign_up_only_points_to_signing_in(app, ama):
    visitor = app.test_client()
    visitor.post("/sign-up", data={"email": " AMA@example.com "})
    message = emails(visitor)[-1]
    assert "already have" in message["subject"]
    assert "/start/" not in message["textContent"]


def test_two_links_to_one_address_make_one_account(app):
    browser = app.test_client()
    links = [emailed_link(browser, AMA) for _ in range(2)]
    with ThreadPoolExecutor(2) as pool:
        done = pool.map(
            lambda x: finish(app.test_client(), x, "Ama").status_code, links
        )
    assert sorted(done) == [303, 410]
    assert count(app, Member) == count(app, Household) == 1


def test_a_forgotten_password_is_replaced(app, ama):
    visitor = app.test_client()
    link = emailed_link(visitor, AMA, "/forgot")
    assert visitor.post(link, data={"password": "short"}).status_code == 422
    assert visitor.post(link, data={"password": NEW}).status_code == 303
    assert signed_in(visitor)
    assert not signed_in(ama)
    assert "was changed" in emails(visitor)[-1]["subject"]
    again = app.test_client()
    assert again.post(link, data={"password": NEW}).status_code == 410
    assert sign_in(again, PASSWORD).status_code == 422
    assert sign_in(again, NEW).status_code == 303


def test_a_stranger_who_forgot_gets_no_email(app):
    visitor = app.test_client()
    visitor.post("/forgot", data={"email": "nobody@example.com"})
    assert emails(visitor) == []


def test_one_kind_of_link_cannot_do_the_work_of_another(app, ama):
    visitor = app.test_client()
    reset = emailed_link(visitor, AMA, "/forgot")
    start = emailed_link(visitor, "kofi@example.com")
    swapped = [
        reset.replace("/reset/", "/start/"),
        start.replace("/start/", "/reset/"),
    ]
    for link in swapped:
        assert visitor.get(link).status_code == 410


@pytest.mark.parametrize("page", ["/sign-up", "/forgot"])
def test_old_links_stop_and_are_never_stored(app, ama, page):
    address = AMA if page == "/forgot" else "kofi@example.com"
    visitor = app.test_client()
    link = emailed_link(visitor, address, page)
    with app.app_context():
        stored = session().scalar(select(EmailLink.token_hash))
        assert link.rsplit("/", 1)[1] != stored
        past = EmailLink.expires_at - timedelta(hours=24)
        session().execute(update(EmailLink).values(expires_at=past))
        session().commit()
    assert visitor.get(link).status_code == 410


def test_one_address_gets_three_emails_an_hour(app, ama):
    visitor = app.test_client()
    before = len(emails(visitor))
    codes = [
        visitor.post("/forgot", data={"email": AMA}).status_code
        for _ in range(4)
    ]
    assert codes == [200] * 3 + [422]
    assert len(emails(visitor)) == before + 3


def test_one_network_can_ask_ten_times_an_hour(make_app):
    app = make_app(BEHIND_CLOUDFLARE=True)

    def ask(number, network):
        # Visitors can write anything in the second header.
        headers = {
            "CF-Connecting-IP": network,
            "X-Forwarded-For": f"192.0.2.{number}",
        }
        data = {"email": f"person{number}@example.com"}
        done = app.test_client().post("/sign-up", data=data, headers=headers)
        return done.status_code

    codes = [ask(number, "198.51.100.7") for number in range(11)]
    assert codes == [200] * 10 + [422]
    assert ask(99, "198.51.100.8") == 200


def test_the_whole_site_has_a_daily_limit(make_app):
    app = make_app(DAILY_MAIL=2)
    codes = [
        app.test_client()
        .post("/sign-up", data={"email": f"p{n}@example.com"})
        .status_code
        for n in range(3)
    ]
    assert codes == [200, 200, 422]


def test_counts_hold_no_addresses_and_go_after_a_day(app, ama):
    with app.app_context():
        for row in session().scalars(select(Attempt)):
            assert re.fullmatch(r"[0-9a-f]{64}", row.key_hash)
        old = Attempt.at - timedelta(days=2)
        session().execute(update(Attempt).values(at=old))
        session().commit()
    sign_in(app.test_client(), "a wrong password")
    assert count(app, Attempt) == 1


def test_deleting_an_account_needs_the_password(app, ama):
    for guess in ("", "a wrong password"):
        done = ama.post("/delete-account", data={"current": guess})
        assert done.status_code == 422
    assert signed_in(ama)


def test_somebody_alone_leaves_nothing_behind(app, ama):
    plan(ama, add(ama).location)
    invitation(ama)
    emailed_link(app.test_client(), AMA, "/forgot")
    assert "plans and household are deleted" in ama.get("/delete-account").text
    ama.post("/delete-account", data={"current": PASSWORD})
    assert not signed_in(ama)
    for table in (Member, Household, Recipe, PlannedMeal, EmailLink):
        assert count(app, table) == 0, table
    assert sign_in(app.test_client()).status_code == 422


def test_a_shared_household_goes_on_with_a_new_owner(app, ama):
    recipe = add(ama).location
    esi, _ = join(app, invitation(ama), "Esi")
    join(app, invitation(ama), "Yaw")
    spare = invitation(ama)
    assert "Esi becomes the owner" in ama.get("/delete-account").text
    ama.post("/delete-account", data={"current": PASSWORD})
    assert esi.get(recipe).status_code == 200
    page = esi.get("/household").text
    assert "Ama</b>" not in page
    assert "Invite somebody" in page
    assert app.test_client().get(spare).status_code == 410


def test_a_member_can_go_without_changing_the_owner(app, ama):
    esi, _ = join(app, invitation(ama), "Esi")
    esi.post("/delete-account", data={"current": PASSWORD})
    page = ama.get("/household").text
    assert "Esi" not in page
    assert "Invite somebody" in page


def test_a_broken_page_tells_the_owner_once_without_data(make_app):
    app = make_app(
        CONTACT_EMAIL="owner@example.com",
        PROPAGATE_EXCEPTIONS=False,
    )

    @app.get("/broken")
    def broken():
        raise ValueError("private words")

    browser = app.test_client()
    page = browser.get("/broken?q=secret")
    assert page.status_code == 500
    assert "our fault" in page.text
    browser.get("/broken")
    [message] = emails(browser)
    assert message["to"] == [{"email": "owner@example.com"}]
    assert "ValueError" in message["textContent"]
    assert "private" not in str(message)
    assert "secret" not in str(message)


def test_alerts_come_back_after_an_hour_and_stop_at_ten():
    alerts = Alerts()
    assert alerts.is_new("a", 100_000)
    assert not alerts.is_new("a", 103_599)
    assert alerts.is_new("a", 103_600)
    new = [alerts.is_new(f"b{n}", 103_600) for n in range(12)]
    assert new.count(True) == 9
    assert alerts.is_new("b11", 200_000)


def test_the_message_to_the_mail_service(monkeypatch, caplog):
    seen = []

    def answer(request, timeout):
        seen.append(request)
        raise OSError("no connection")

    monkeypatch.setattr(mail.urllib.request, "urlopen", answer)
    mail._deliver("the-key", {"to": [{"email": AMA}], "subject": "Hello"})
    assert seen[0].full_url == mail.SERVICE
    assert seen[0].get_header("Api-key") == "the-key"
    assert json.loads(seen[0].data)["subject"] == "Hello"
    assert "not sent" in caplog.text
    assert AMA not in caplog.text


def test_accounts_cannot_open_with_something_missing(monkeypatch, make_app):
    monkeypatch.setenv("APP_ENV", "production")
    ready = dict.fromkeys(LIVE_SETTINGS, "x@example.com")
    make_app(**ready)
    for name in LIVE_SETTINGS:
        with pytest.raises(RuntimeError, match=name):
            make_app(**{**ready, name: None})
    # A closed site needs none of them.
    make_app(ALLOW_ACCOUNTS=False)


def test_the_privacy_page_is_on_every_page_and_names_a_contact(make_app):
    app = make_app(CONTACT_NAME="Ama Test", CONTACT_EMAIL="help@example.com")
    browser = app.test_client()
    assert 'href="/privacy"' in browser.get("/").text
    page = browser.get("/privacy").text
    assert "Ama Test" in page
    assert "mailto:help@example.com" in page
