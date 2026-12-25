"""Tests for storing ticks and showing them on the list."""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from html import unescape
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.db import session
from app.models import BoughtTick, Member
from app.planning import today, week_of

from .conftest import sign_up
from .test_households import invitation
from .test_recipes import add
from .test_week import meal_links, plan, shopping

MONDAY = week_of(today())[0]
ONIONS = {"line": "food:onion", "amounts": {"piece": "4"}}


@pytest.fixture
def app(make_app):
    return make_app()


@pytest.fixture
def ama(app):
    browser = sign_up(app.test_client(), "Ama")
    plan(browser, add(browser, title="Curry", ingredients="4 onions").location)
    return browser


def row(browser, line="food:onion"):
    """Return what the page tells its script about a line."""
    page = browser.get("/list").text
    found = re.search(
        rf'<li class="([^"]*)" data-line="{line}" data-enough="([^"]*)" '
        r'data-ticks="([^"]*)"',
        page,
    )
    css, enough, refs = found.groups()
    return css.split(), json.loads(unescape(enough)), refs.split()


def make(**changes):
    return {"ref": str(uuid4()), "week": str(MONDAY), **ONIONS, **changes}


def send(browser, *actions, **options):
    options.setdefault("headers", {"X-Ticks": "1"})
    return browser.post("/list/ticks", json=list(actions), **options)


def test_a_tick_shows_who_made_it(ama):
    tick = make()
    assert send(ama, tick).json == {"done": [tick["ref"]], "refused": []}
    css, enough, refs = row(ama)
    assert ("done" in css, enough, refs) == (
        True,
        {"piece": "4"},
        [tick["ref"]],
    )
    page = ama.get("/list").text
    assert "Ticked by Ama" in page
    assert '<span id="done">1</span> of 1 bought' in page


def test_the_plan_grows_after_buying(ama):
    send(ama, make())
    plan(ama, add(ama, title="Soup", ingredients="2 onions").location)
    assert shopping(ama) == {"onions": "2 more"}
    css, enough, _ = row(ama)
    assert "done" not in css
    assert enough == {"piece": "6"}
    assert "Bought already: 4" in ama.get("/list").text


def test_the_plan_shrinks_after_buying(ama):
    send(ama, make())
    ama.post(meal_links(ama)[0], data={"day": str(today()), "people": 3})
    assert "done" in row(ama)[0]
    assert "1 more than the plan needs" in ama.get("/list").text


def test_a_meal_taken_off_keeps_what_was_bought(ama):
    send(ama, make())
    ama.post(meal_links(ama)[0] + "/remove")
    page = ama.get("/list").text
    assert "Bought, but no longer on the plan" in page
    _, enough, refs = row(ama)
    assert enough == {"piece": "4"}
    send(ama, make(undo=refs))
    assert "no longer on the plan" not in ama.get("/list").text


def test_sending_twice_changes_nothing(ama):
    tick = make()
    for _ in range(2):
        assert send(ama, tick).json["done"] == [tick["ref"]]
    assert len(row(ama)[2]) == 1


def test_a_late_copy_cannot_undo_an_untick(ama):
    tick = make()
    send(ama, tick, make(undo=[tick["ref"]]))
    send(ama, tick)
    assert "done" not in row(ama)[0]


def test_unticking_leaves_a_tick_you_have_not_seen(ama):
    seen, unseen = make(), make()
    send(ama, seen, unseen)
    send(ama, make(undo=[seen["ref"]]))
    assert row(ama)[2] == [unseen["ref"]]


def test_both_people_are_named_and_a_leaver_is_not(app, ama):
    kofi = sign_up(app.test_client(), "Kofi")
    kofi.post(invitation(ama))
    send(ama, make())
    send(kofi, make())
    assert "Ticked by Ama and Kofi" in ama.get("/list").text
    kofi.post("/delete-account", data={"current": "four plain words here"})
    assert "Ama and Somebody who left" in ama.get("/list").text


def test_ticks_move_with_someone_who_joins(app, ama):
    send(ama, make())
    kofi = sign_up(app.test_client(), "Kofi")
    ama.post(invitation(kofi))
    assert "done" in row(kofi)[0]


def test_households_cannot_touch_each_other(app, ama):
    tick = make()
    send(ama, tick)
    kofi = sign_up(app.test_client(), "Kofi")
    send(kofi, make(undo=[tick["ref"]]))
    assert "done" in row(ama)[0]
    # The same reference in another household is another tick.
    send(kofi, tick)
    assert "onion" in kofi.get("/list").text
    assert row(ama)[2] == [tick["ref"]]


def test_a_tick_belongs_to_one_week(ama):
    send(ama, make(week=str(MONDAY + timedelta(days=7))))
    assert "done" not in row(ama)[0]


@pytest.mark.parametrize(
    "changes",
    [
        {"ref": "1"},
        {"ref": None},
        {"week": str(MONDAY + timedelta(days=1))},
        {"week": "2001-01-01"},
        {"week": 5},
        {"line": "onion"},
        {"line": "food:\0"},
        {"line": "own:" + "x" * 201},
        {"line": ["food:onion"]},
        {"amounts": {}},
        {"amounts": "4"},
        {"amounts": {"piece": 4}},
        {"amounts": {"piece": "-4"}},
        {"amounts": {"piece": "0"}},
        {"amounts": {"piece": "4/0"}},
        {"amounts": {"piece": "9999999"}},
        {"amounts": {"pack:tin": "1"}},
        {"amounts": {'"><b>': "1"}},
        {"undo": "all"},
        {"undo": ["1"]},
    ],
)
def test_odd_ticks_are_refused_but_do_not_block_others(ama, changes):
    odd, good = make(**changes), make()
    answer = send(ama, odd, good)
    assert answer.json == {"done": [good["ref"]], "refused": [odd["ref"]]}


def test_a_line_cannot_carry_html(ama):
    send(ama, make(line="own:<img src=x>"))
    page = ama.get("/list").text
    assert "<img" not in page
    assert "&lt;img" in page


def test_a_week_has_a_limit(app, ama, monkeypatch):
    monkeypatch.setattr("app.ticks.MOST_A_WEEK", 2)
    # Another household's ticks do not use up the room.
    kofi = sign_up(app.test_client(), "Kofi")
    assert not send(kofi, make(), make()).json["refused"]
    assert len(send(ama, make(), make(), make()).json["refused"]) == 1
    assert len(send(ama, make()).json["refused"]) == 1


def test_only_our_own_page_may_send(make_app):
    browser = sign_up(make_app().test_client(), "Ama")
    browser.application.config["WTF_CSRF_ENABLED"] = True
    # The token has ended by the time a phone is back in reach.
    assert send(browser, make()).status_code == 200
    assert send(browser, make(), headers={}).status_code == 400
    elsewhere = {"X-Ticks": "1", "Sec-Fetch-Site": "cross-site"}
    assert send(browser, make(), headers=elsewhere).status_code == 400
    form = browser.post(
        "/list/ticks", data={"a": "b"}, headers={"X-Ticks": "1"}
    )
    assert form.status_code == 400


def test_too_many_at_once_or_signed_out(app, ama):
    assert send(ama, *[make()] * 101).status_code == 400
    assert send(app.test_client(), make()).status_code == 303


def test_the_same_tick_at_the_same_moment(app, ama):
    tick = make()
    kofi = sign_up(app.test_client(), "Kofi")
    kofi.post(invitation(ama))
    with ThreadPoolExecutor(4) as pool:
        answers = list(pool.map(lambda b: send(b, tick), [ama, kofi] * 4))
    assert {answer.status_code for answer in answers} == {200}
    with app.app_context():
        count = select(func.count()).select_from(BoughtTick)
        assert session().scalar(count) == 1


def test_signing_out_clears_the_phone(ama):
    left = ama.post("/sign-out")
    assert left.headers["Clear-Site-Data"] == '"storage"'


def test_the_worker_keeps_files_that_exist(app, ama):
    script = ama.get("/list-worker.js")
    assert script.mimetype == "text/javascript"
    parts = re.findall(r'"(/static/[^"]+\.\w+)"', script.text)
    assert len(parts) == 8
    for part in parts:
        assert (Path(app.root_path) / part[1:]).is_file()


def test_deleting_an_account_alone_deletes_ticks(app, ama):
    send(ama, make())
    ama.post("/delete-account", data={"current": "four plain words here"})
    with app.app_context():
        assert not session().scalars(select(BoughtTick)).all()
        assert not session().scalars(select(Member)).all()
