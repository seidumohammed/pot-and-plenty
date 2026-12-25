"""Rules for households: inviting, joining, leaving and removing.

Anything that changes who belongs where locks the household first, so
two changes at the same moment happen one after the other.
"""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select, update

from . import links
from .models import (
    BoughtTick,
    Household,
    Invitation,
    Member,
    PlannedMeal,
    Recipe,
)

INVITATION_DAYS = 7
MOST_INVITATIONS = 10


def _hash(text):
    return hashlib.sha256(text.encode()).hexdigest()


def lock(db, *ids):
    """Make other changes to these households wait."""
    query = select(Household).where(Household.id.in_(ids))
    db.scalars(query.order_by(Household.id).with_for_update()).all()


def people(db, household_id):
    """Return everyone in a household, owner first."""
    query = select(Member).where(Member.household_id == household_id)
    return db.scalars(query.order_by(Member.role.desc(), Member.name)).all()


def open_invitations(db, household_id):
    """Return links that still work."""
    query = select(Invitation).where(
        Invitation.household_id == household_id,
        Invitation.used_at.is_(None),
        Invitation.expires_at > datetime.now(UTC),
    )
    return db.scalars(query.order_by(Invitation.expires_at)).all()


def invite(db, household_id):
    """Make an invitation. Return its secret, or None if too many."""
    lock(db, household_id)
    if len(open_invitations(db, household_id)) >= MOST_INVITATIONS:
        return None
    token = secrets.token_urlsafe(32)
    db.add(
        Invitation(
            household_id=household_id,
            token_hash=_hash(token),
            expires_at=datetime.now(UTC) + timedelta(days=INVITATION_DAYS),
        )
    )
    db.commit()
    return token


def find_invitation(db, token):
    """Return the invitation if it still works, or None."""
    return _open_invitation(db, Invitation.token_hash == _hash(token))


def _open_invitation(db, wanted, *, lock=False):
    query = select(Invitation).where(
        wanted,
        Invitation.used_at.is_(None),
        Invitation.expires_at > datetime.now(UTC),
    )
    if lock:
        query = query.with_for_update().execution_options(
            populate_existing=True
        )
    return db.scalar(query)


def is_alone(db, member):
    """Say whether nobody else is in this person's household."""
    return len(people(db, member.household_id)) == 1


def join(db, invitation_id, member):
    """Use an invitation for a new or existing member.

    Someone who is alone in a household brings recipes and plans along.
    Someone who shares a household has to leave it first. Returns
    whether they joined.
    """
    wanted = Invitation.id == invitation_id
    invitation = _open_invitation(db, wanted)
    if invitation is None:
        return False
    old_id, new_id = member.household_id, invitation.household_id
    if old_id == new_id:
        return False
    lock(db, *(i for i in (old_id, new_id) if i))
    # Look again. Somebody may have used the link while we waited.
    invitation = _open_invitation(db, wanted, lock=True)
    if invitation is None or (old_id and not is_alone(db, member)):
        db.rollback()
        return False
    invitation.used_at = datetime.now(UTC)
    member.household_id, member.role = new_id, "member"
    db.add(member)
    db.flush()
    if old_id:
        for table in (Recipe, PlannedMeal, BoughtTick):
            db.execute(
                update(table)
                .where(table.household_id == old_id)
                .values(household_id=new_id)
            )
        db.execute(delete(Household).where(Household.id == old_id))
    db.commit()
    return True


def start_own(member, name=""):
    """Put a person in a new household that they own."""
    name = name or f"{member.name}'s kitchen"
    member.household = Household(name=name[:60])
    member.role = "owner"


def find_other(db, owner, member_id):
    """Return someone else in the owner's household, or None."""
    return db.scalar(
        select(Member).where(
            Member.id == member_id,
            Member.household_id == owner.household_id,
            Member.id != owner.id,
        )
    )


def _cancel_invitations(db, household_id):
    db.execute(
        delete(Invitation).where(
            Invitation.household_id == household_id,
            Invitation.used_at.is_(None),
        )
    )


def next_owner(db, member):
    """Return the longest-standing other person, if an owner goes."""
    if not member.is_owner:
        return None
    query = select(Member).where(
        Member.household_id == member.household_id, Member.id != member.id
    )
    return db.scalar(query.order_by(Member.created_at, Member.id).limit(1))


def delete_account(db, member):
    """Remove a person for good, and the household if it is empty.

    Recipes and plans in a shared household stay with the others.
    """
    lock(db, member.household_id)
    # Look again. They may have been removed or made owner meanwhile.
    before = member.household_id
    db.refresh(member)
    if member.household_id != before:
        db.rollback()
        return False
    alone, heir = is_alone(db, member), next_owner(db, member)
    links.forget(db, member.email)
    db.delete(member)
    # The database allows one owner, so the old one goes first.
    db.flush()
    if heir:
        heir.role = "owner"
    if alone:
        db.execute(delete(Household).where(Household.id == before))
    else:
        _cancel_invitations(db, before)
    db.commit()
    return True


def send_away(db, member):
    """Move someone out to a household of their own.

    Open links are cancelled, or a person who saw one could return.
    Returns whether it happened. An owner cannot be moved out.
    """
    old_id = member.household_id
    lock(db, old_id)
    # Look again. Things may have changed while we waited.
    db.refresh(member)
    if member.household_id != old_id or member.is_owner:
        db.rollback()
        return False
    _cancel_invitations(db, old_id)
    start_own(member)
    db.commit()
    return True


def hand_over(db, owner, member):
    """Make another member the owner. Return whether it happened."""
    lock(db, owner.household_id)
    db.refresh(owner)
    db.refresh(member)
    if not owner.is_owner or member.household_id != owner.household_id:
        db.rollback()
        return False
    owner.role = "member"
    # The database allows one owner, so the old one steps down first.
    db.flush()
    member.role = "owner"
    db.commit()
    return True
