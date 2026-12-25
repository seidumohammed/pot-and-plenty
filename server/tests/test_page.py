"""Tests for the page, through Flask's own test browser."""

import re

import pytest

from app import create_app


def paste(client, lines, system="metric"):
    return client.post("/read", data={"lines": lines, "system": system})


def test_the_page_opens_with_an_example(client):
    page = client.get("/read")
    assert page.status_code == 200
    assert "3 fat garlic cloves" in page.text


def test_a_paste_shows_what_was_read(client):
    page = paste(client, "2 onions\n2 cups oat milk")
    assert "about 220 g" in page.text
    assert "2 × 110 g" in page.text
    assert "1 to check" in page.text


def test_the_cup_size_changes_the_weight(client):
    assert "about 132 g" in paste(client, "1 cup flour").text
    assert "about 125 g" in paste(client, "1 cup flour", "us").text


def test_an_empty_paste_is_explained(client):
    page = paste(client, "  ")
    assert page.status_code == 422
    assert "Paste at least one ingredient." in page.text


def test_too_many_lines_are_refused(client):
    page = paste(client, "1 onion\n" * 61)
    assert page.status_code == 422
    assert "That is 61 lines" in page.text


def test_a_huge_paste_is_refused(client):
    assert paste(client, "x" * 70_000).status_code == 413


def test_pasted_code_is_shown_and_never_run(client):
    page = paste(client, "<script>alert(1)</script>")
    assert "<script>" not in page.text
    assert "&lt;script&gt;" in page.text
    policy = page.headers["Content-Security-Policy"]
    assert "default-src 'none'" in policy


def test_forged_forms_are_refused(make_app):
    client = make_app(WTF_CSRF_ENABLED=True).test_client()
    refused = client.post("/read", data={"lines": "2 onions"})
    assert refused.status_code == 400
    assert "open for too long" in refused.text
    page = client.get("/read")
    token = re.search(r'name="csrf_token".*?value="([^"]+)"', page.text)
    accepted = client.post(
        "/read",
        data={
            "lines": "2 onions",
            "system": "metric",
            "csrf_token": token[1],
        },
    )
    assert accepted.status_code == 200


def test_the_live_site_needs_a_secret_key(monkeypatch, database):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError):
        create_app()
