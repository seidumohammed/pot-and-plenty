"""Counting tries, so nobody can guess passwords or flood people."""

import hashlib
import hmac
from datetime import UTC, datetime, timedelta

from flask import current_app, request
from sqlalchemy import delete, func, select

from .models import Attempt

HOUR = timedelta(hours=1)
DAY = timedelta(days=1)


def _key(kind, who):
    # A plain hash of an address is easy to guess. A secret stops that.
    secret = current_app.config["SECRET_KEY"].encode()
    return hmac.new(secret, f"{kind}:{who}".encode(), hashlib.sha256)


def allow(db, kind, who, most, window):
    """Count this try. Say no after too many in the time window."""
    now, key = datetime.now(UTC), _key(kind, who).hexdigest()
    # One at a time for each key, so tries in parallel all count.
    db.execute(select(func.pg_advisory_xact_lock(func.hashtext(key))))
    db.execute(delete(Attempt).where(Attempt.at < now - DAY))
    tries = db.scalar(
        select(func.count()).where(
            Attempt.key_hash == key, Attempt.at > now - window
        )
    )
    if tries < most:
        db.add(Attempt(key_hash=key, at=now))
    db.commit()
    return tries < most


def forget(db, kind, who):
    """Start counting again, such as after a correct password."""
    key = _key(kind, who).hexdigest()
    db.execute(delete(Attempt).where(Attempt.key_hash == key))


def may_sign_in(db, email):
    """Allow ten tries in 15 minutes for each email address."""
    return allow(db, "sign-in", email, 10, timedelta(minutes=15))


def _network():
    """Return the visitor's internet address, or None if unknown."""
    if not current_app.config["BEHIND_CLOUDFLARE"]:
        return request.remote_addr
    # Render's front door sets this itself. Visitors can write what they
    # like in the better-known X-Forwarded-For header.
    return request.headers.get("CF-Connecting-IP")


def may_send_mail(db, purpose, email):
    """Allow few emails to one address, from one network and in all."""
    network = _network()
    return (
        (network is None or allow(db, "network", network, 10, HOUR))
        and allow(db, purpose, email, 3, HOUR)
        and allow(db, "mail", "all", current_app.config["DAILY_MAIL"], DAY)
    )
