"""Sending plain-text email through Brevo.

Mail leaves in the background. A page that waited for it would answer
more slowly for people who have an account, and so give them away.
"""

import json
import logging
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from flask import current_app

SERVICE = "https://api.brevo.com/v3/smtp/email"
SECONDS = 15

log = logging.getLogger(__name__)
_background = ThreadPoolExecutor(2, "mail")


def send(to, subject, text):
    """Send one email. Trouble is logged and never stops a page."""
    config = current_app.config
    message = {
        "sender": {"name": "Pot & Plenty", "email": config["MAIL_FROM"]},
        "to": [{"email": to}],
        "subject": subject,
        "textContent": text,
    }
    if config["TESTING"]:
        current_app.extensions.setdefault("outbox", []).append(message)
    elif config["MAIL_KEY"]:
        _background.submit(_deliver, config["MAIL_KEY"], message)
    else:
        # On a developer's computer the email is only printed.
        print(f"\nEmail to {to}: {subject}\n{text}", flush=True)


def _deliver(key, message):
    request = urllib.request.Request(  # noqa: S310
        SERVICE,
        json.dumps(message).encode(),
        {"api-key": key, "content-type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=SECONDS):  # noqa: S310
            pass
    except OSError as error:
        # Leave the person's address out of the log.
        log.error("An email was not sent: %s", error)
