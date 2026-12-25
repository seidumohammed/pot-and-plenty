"""The Pot & Plenty web app."""

import os
import secrets
from datetime import timedelta

from dotenv import load_dotenv
from flask import Flask, abort, render_template, request, session
from flask_wtf import CSRFProtect
from flask_wtf.csrf import CSRFError
from sqlalchemy.orm.exc import StaleDataError
from werkzeug.middleware.proxy_fix import ProxyFix

from kitchen.foods import load_foods

from . import db

csrf = CSRFProtect()

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'self'; font-src 'self'; "
        "script-src 'self'; connect-src 'self'; img-src 'self'; "
        "form-action 'self'; base-uri 'none'; "
        "frame-ancestors 'none'"
    ),
    "Referrer-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
}


def create_app(config=None):
    """Build the app. Tests pass their own settings."""
    load_dotenv()
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY"),
        DATABASE_URL=os.environ.get("DATABASE_URL"),
        # Off unless asked for. PLAN.md says what must come first.
        ALLOW_ACCOUNTS=os.environ.get("ALLOW_ACCOUNTS") == "1",
        # A pasted recipe is small. Anything bigger is refused.
        MAX_CONTENT_LENGTH=64 * 1024,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("APP_ENV") == "production",
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
    )
    app.config.update(config or {})
    if not app.config["SECRET_KEY"]:
        if os.environ.get("APP_ENV") == "production":
            raise RuntimeError("Set SECRET_KEY before going live.")
        app.config["SECRET_KEY"] = secrets.token_hex(32)

    if not app.config["DATABASE_URL"]:
        raise RuntimeError("Set DATABASE_URL. See .env.example.")

    if os.environ.get("APP_ENV") == "production":
        # The host's proxy says whether the visitor used https.
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=0, x_proto=1)

    db.init_app(app)
    csrf.init_app(app)
    # Read the food list now, so a mistake in it stops the app at once.
    load_foods()

    from . import accounts, household, reader, recipes, week

    accounts.login_manager.init_app(app)
    app.before_request(_refuse_empty_bytes)
    app.register_blueprint(accounts.bp)
    app.register_blueprint(household.bp)
    app.register_blueprint(week.bp)
    app.register_blueprint(recipes.bp)
    app.register_blueprint(reader.bp)
    app.add_url_rule("/healthz", view_func=_healthy)
    app.after_request(_add_security_headers)
    app.register_error_handler(403, _owner_needed)
    app.register_error_handler(404, _not_found)
    app.register_error_handler(StaleDataError, _changed_meanwhile)
    app.register_error_handler(413, _too_big)
    app.register_error_handler(CSRFError, _form_expired)
    return app


def _healthy():
    """Say the app is up. The host asks this every few seconds."""
    return {"status": "ok"}


def _refuse_empty_bytes():
    # The database cannot store this character, and nobody types it.
    typed = (*request.values.values(), request.path)
    if any("\0" in text for text in typed):
        abort(400)


def _add_security_headers(response):
    # A shared computer must not show private pages after sign-out.
    if request.endpoint != "static" and "_user_id" in session:
        response.headers["Cache-Control"] = "no-store"
    # A page and a part of it share one address. Keep them apart.
    response.vary.add("HX-Request")
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    return response


def _owner_needed(error):
    return render_template(
        "message.html",
        title="Only the owner can do this",
        message="Ask the owner of your household.",
    ), 403


def _changed_meanwhile(error):
    return render_template(
        "message.html",
        title="Somebody changed this at the same moment",
        message="Nothing was saved. Open the page again and check it.",
    ), 409


def _not_found(error):
    return render_template(
        "message.html",
        title="Page not found",
        message="This page does not exist.",
    ), 404


def _form_expired(error):
    return render_template(
        "message.html",
        title="This page was open for too long",
        message="Go back, copy what you typed, then reload the page.",
    ), 400


def _too_big(error):
    return render_template(
        "message.html",
        title="That is too long",
        message="Paste the ingredients of one recipe at a time.",
    ), 413
