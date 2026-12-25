"""Storing and checking passwords."""

import secrets
from functools import cache
from threading import BoundedSemaphore

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

SHORTEST = 12
LONGEST = 128

# Each check uses 19 MB of memory on purpose, to slow down guessing.
# The free server has 512 MB, so only a few may run at once.
_hasher = PasswordHasher(time_cost=2, memory_cost=19_456, parallelism=1)
_room = BoundedSemaphore(4)


def hash_password(password):
    """Turn a password into a hash that cannot be turned back."""
    with _room:
        return _hasher.hash(password)


@cache
def _decoy():
    return hash_password(secrets.token_hex(16))


def is_right(member, password):
    """Check a password.

    With no such member we still check a decoy. Otherwise a quick
    answer would show which email addresses have accounts.
    """
    stored = member.password_hash if member else _decoy()
    with _room:
        try:
            _hasher.verify(stored, password)
        except VerifyMismatchError:
            return False
    return member is not None


def problem_with(password, email=""):
    """Say why a password is too weak, or return an empty string."""
    if len(password) < SHORTEST:
        return f"Use at least {SHORTEST} characters. A few words work well."
    if len(password) > LONGEST:
        return f"Use at most {LONGEST} characters."
    if len(set(password)) < 5:
        return "Use more than a few different characters."
    name = email.partition("@")[0].lower()
    if len(name) > 3 and name in password.lower():
        return "Leave your email address out of the password."
    return ""
