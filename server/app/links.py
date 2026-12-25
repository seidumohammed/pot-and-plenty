"""Links sent by email that prove an address belongs to somebody.

As with invitations, the database keeps only a hash of each link.
"""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from flask import current_app, url_for
from sqlalchemy import delete, select

from . import mail
from .models import EmailLink, Member

SIGN_UP, RESET = "sign_up", "reset"
LASTS = {SIGN_UP: timedelta(hours=24), RESET: timedelta(hours=1)}


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _address(endpoint, **values):
    # Never use the address the browser claims. Somebody could ask for
    # a link that leads the real owner to another site.
    return current_app.config["SITE_URL"] + url_for(endpoint, **values)


def _make(db, email, purpose, invitation=None):
    now = datetime.now(UTC)
    db.execute(delete(EmailLink).where(EmailLink.expires_at < now))
    token = secrets.token_urlsafe(32)
    db.add(
        EmailLink(
            token_hash=_hash(token),
            purpose=purpose,
            email=email,
            invitation=invitation,
            expires_at=now + LASTS[purpose],
        )
    )
    db.commit()
    return token


def _has_account(db, email):
    query = select(Member.id).where(Member.email == email)
    return db.scalar(query) is not None


def send_sign_up(db, email, invitation=None):
    """Send the link that finishes an account.

    Someone who has an account gets a different email, but the page
    says the same thing. So nobody can find out who uses the site.
    """
    if _has_account(db, email):
        mail.send(
            email,
            "You already have a Pot & Plenty account",
            "Somebody, probably you, asked for a new account with this "
            "email address. You already have one.\n\n"
            f"Sign in: {_address('accounts.sign_in')}\n"
            f"Forgot your password? {_address('accounts.forgot')}\n\n"
            "Were you invited to a household? Sign in first, then open "
            "the invitation again.\n",
        )
        return
    token = _make(db, email, SIGN_UP, invitation)
    mail.send(
        email,
        "Finish your Pot & Plenty account",
        "Open this link to finish your account. It works once, for 24 "
        f"hours.\n\n{_address('accounts.start', token=token)}\n\n"
        "If you did not ask for this, ignore it. No account is made.\n",
    )


def send_reset(db, email):
    """Send a link for a new password, if there is an account."""
    if not _has_account(db, email):
        return
    token = _make(db, email, RESET)
    mail.send(
        email,
        "Choose a new Pot & Plenty password",
        "Open this link to choose a new password. It works once, for one "
        f"hour.\n\n{_address('accounts.reset', token=token)}\n\n"
        "If you did not ask for this, ignore it. Your password stays the "
        "same.\n",
    )


def tell_password_changed(email):
    """Warn the owner of the account, in case it was not them."""
    mail.send(
        email,
        "Your Pot & Plenty password was changed",
        "Your password was changed and your other devices were signed out."
        "\n\nIf this was not you, choose a new password now: "
        f"{_address('accounts.forgot')}\n",
    )


def find(db, token, purpose, *, lock=False):
    """Return the link if it still works, or None."""
    query = select(EmailLink).where(
        EmailLink.token_hash == _hash(token),
        EmailLink.purpose == purpose,
        EmailLink.expires_at > datetime.now(UTC),
    )
    if lock:
        query = query.with_for_update().execution_options(
            populate_existing=True
        )
    return db.scalar(query)


def forget(db, email):
    """Remove every link sent to this address, used or not."""
    db.execute(delete(EmailLink).where(EmailLink.email == email))
