"""Two real browsers share one list, and one loses its signal."""

import os
import re
import threading

import pytest
from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

from .conftest import sign_up
from .test_households import invitation
from .test_recipes import add
from .test_week import plan

# Set to "msedge" or "chrome" to use a browser you already have.
CHANNEL = os.environ.get("BROWSER_CHANNEL")
PHONE = {"width": 375, "height": 812}


@pytest.fixture(scope="module")
def chromium():
    with sync_playwright() as play:
        browser = play.chromium.launch(channel=CHANNEL)
        yield browser
        browser.close()


@pytest.fixture
def site(make_app):
    """Serve the app on a free port, and return it with its address."""
    app = make_app()
    server = make_server("127.0.0.1", 0, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield app, f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture
def people(site):
    """Ama and Kofi share a kitchen with one curry planned."""
    app, _ = site
    ama = sign_up(app.test_client(), "Ama")
    kofi = sign_up(app.test_client(), "Kofi")
    kofi.post(invitation(ama))
    lines = "4 onions\n6 carrots\n200 g rice"
    plan(ama, add(ama, title="Curry", ingredients=lines).location)
    return ama, kofi


@pytest.fixture
def phones(site, people, chromium):
    """Return an open list for each person, ready to use offline."""
    _, address = site
    pages = []
    for person in people:
        context = chromium.new_context(viewport=PHONE)
        cookie = person.get_cookie("session").value
        context.add_cookies(
            [{"name": "session", "value": cookie, "url": address}]
        )
        page = context.new_page()
        page.set_default_timeout(10000)
        page.goto(f"{address}/list")
        page.wait_for_function(
            """async () => navigator.serviceWorker.controller
            && await caches.match('/list', {ignoreVary: true})"""
        )
        pages.append(page)
    yield pages
    for page in pages:
        page.context.close()


def box(page, name):
    return page.get_by_role("checkbox", name=re.compile(name, re.I))


def look_again(page):
    """Do what the page does every 20 seconds."""
    page.evaluate("window.dispatchEvent(new Event('online'))")


def test_ticks_made_without_a_signal_are_not_lost(phones, people):
    ama, kofi = phones
    ama.context.set_offline(True)
    box(ama, "onions").check()
    expect(ama.locator("#signal")).to_contain_text("1 change is saved")

    # Meanwhile Kofi ticks the same line and another one.
    box(kofi, "onions").check()
    box(kofi, "carrots").check()
    expect(kofi.get_by_text("Ticked by Kofi")).to_have_count(2)
    # And somebody at home adds a meal that needs more onions.
    home, _ = people
    plan(home, add(home, title="Soup", ingredients="2 onions").location)

    # The list opens again with no signal, and still has the tick.
    ama.reload()
    expect(box(ama, "onions")).to_be_checked()
    expect(box(ama, "carrots")).not_to_be_checked()
    box(ama, "rice").check()
    box(ama, "rice").uncheck()

    ama.context.set_offline(False)
    look_again(ama)
    expect(ama.locator(".amount", has_text="2 more")).to_be_visible()
    expect(ama.locator("#signal")).to_be_empty()
    expect(box(ama, "carrots")).to_be_checked()
    expect(box(ama, "rice")).not_to_be_checked()
    assert ama.evaluate("localStorage[NAME]") == "[]"

    # Both now see one list, and one person buys the rest.
    box(ama, "onions").check()
    expect(ama.get_by_text("2 of 3 bought")).to_be_visible()
    look_again(kofi)
    expect(box(kofi, "onions")).to_be_checked()


def test_an_untick_works_before_the_site_has_answered(phones):
    ama, _ = phones
    # The site receives the tick, but its answer gets lost.
    ama.route("**/list/ticks", lambda route: (route.fetch(), route.abort()))
    with ama.expect_event("requestfailed"):
        box(ama, "onions").check()
    ama.unroute("**/list/ticks")
    box(ama, "onions").uncheck()
    expect(ama.locator("#signal")).to_be_empty()
    ama.reload()
    expect(box(ama, "onions")).not_to_be_checked()


def test_a_site_that_hangs_does_not_hold_up_the_list(phones, site):
    ama, _ = phones
    app, _ = site
    answer, awake = app.wsgi_app, threading.Event()

    def asleep(environ, start_response):
        awake.wait(20)
        return answer(environ, start_response)

    app.wsgi_app = asleep
    ama.reload()
    expect(ama.locator("#signal")).to_contain_text("No answer")
    box(ama, "onions").check()
    awake.set()
    look_again(ama)
    expect(ama.get_by_text("Ticked by Ama")).to_be_visible(timeout=20000)


def test_a_sent_tick_stays_until_a_fresh_list_shows_it(phones, site):
    ama, _ = phones
    app, _ = site
    answer = app.wsgi_app

    def no_lists(environ, start_response):
        if environ["PATH_INFO"] == "/list":
            start_response("503 Restarting", [])
            return [b""]
        return answer(environ, start_response)

    app.wsgi_app = no_lists
    with ama.expect_response("**/list/ticks"):
        box(ama, "onions").check()
    expect(ama.locator("#signal")).to_contain_text("You can still tick")
    # The saved copy is older than the tick.
    ama.reload()
    expect(box(ama, "onions")).to_be_checked()


def test_an_open_line_and_the_focus_survive_an_update(phones):
    ama, kofi = phones
    ama.get_by_text("carrots").click()
    box(ama, "rice").focus()
    box(kofi, "onions").check()
    expect(kofi.get_by_text("Ticked by Kofi")).to_be_visible()
    look_again(ama)
    expect(ama.get_by_text("Ticked by Kofi")).to_be_visible()
    expect(ama.locator("details[open]")).to_have_count(1)
    expect(box(ama, "rice")).to_be_focused()


def test_signing_out_leaves_no_copy_behind(phones, site):
    ama, _ = phones
    _, address = site
    ama.goto(f"{address}/household")
    ama.get_by_role("button", name="Sign out").click()
    expect(ama.get_by_text("You are signed out.")).to_be_visible()
    assert ama.evaluate("caches.match('/list', {ignoreVary: true})") is None
    assert ama.evaluate("localStorage.length") == 0


def test_signing_out_warns_about_unsent_ticks(phones, site):
    ama, _ = phones
    _, address = site
    ama.route("**/list/ticks", lambda route: route.abort())
    box(ama, "onions").check()
    expect(ama.locator("#signal")).to_contain_text("1 change is saved")
    ama.goto(f"{address}/household")
    asked = []
    ama.on("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    ama.get_by_role("button", name="Sign out").click()
    expect(ama.get_by_role("button", name="Sign out")).to_be_visible()
    assert "not been sent" in asked[0]
