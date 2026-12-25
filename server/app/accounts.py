"""Pages for signing up, signing in and accepting an invitation."""

import re
import secrets

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask import session as cookie
from flask_login import LoginManager, current_user, login_user, logout_user
from flask_wtf import FlaskForm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from wtforms import PasswordField, StringField
from wtforms.validators import (
    DataRequired,
    Length,
    Optional,
    Regexp,
    ValidationError,
)

from . import households
from .access import members_only
from .db import session
from .models import Member
from .passwords import LONGEST, hash_password, is_right, problem_with

bp = Blueprint("accounts", __name__)
login_manager = LoginManager()

# A page on this site. Two slashes would lead to another site.
LOCAL_PAGE = re.compile(r"/(?!/)[\w\-./]*")
TAKEN = "There is already an account with this email address."


@bp.before_request
def _accounts_allowed():
    if not current_app.config["ALLOW_ACCOUNTS"]:
        abort(404)


@login_manager.user_loader
def _load_member(remembered):
    if not current_app.config["ALLOW_ACCOUNTS"]:
        return None
    number, _, key = remembered.partition(":")
    member = session().get(Member, int(number)) if number.isdigit() else None
    if member and secrets.compare_digest(member.session_key, key):
        return member
    return None


def _strip(value):
    return value.strip() if value else value


def _lower(value):
    return value.strip().lower() if value else value


def _strong(form, field):
    problem = problem_with(field.data, form.address())
    if problem:
        raise ValidationError(problem)


class SignInForm(FlaskForm):
    """An email address and a password."""

    email = StringField(
        "Email", [DataRequired("Type your email address.")], [_lower]
    )
    password = PasswordField(
        "Password",
        [DataRequired("Type your password."), Length(max=LONGEST)],
    )


class JoinForm(FlaskForm):
    """What we need to know about a new person."""

    name = StringField(
        "Your name",
        [DataRequired("Type your name."), Length(max=60)],
        [_strip],
    )
    email = StringField(
        "Email",
        [
            DataRequired("Type your email address."),
            Length(max=254),
            Regexp(
                r"[^@\s]+@[^@\s]+\.[^@\s]+$",
                message="Check the email address, such as ama@example.com.",
            ),
        ],
        [_lower],
    )
    password = PasswordField(
        "Password, at least 12 characters",
        [DataRequired("Choose a password."), _strong],
    )

    def address(self):
        """Return the email address, for the password check."""
        return self.email.data or ""


class SignUpForm(JoinForm):
    """A new person who starts a household."""

    household = StringField(
        "Household name (optional)", [Optional(), Length(max=60)], [_strip]
    )


class PasswordForm(FlaskForm):
    """The old password and a new one."""

    current = PasswordField(
        "Current password",
        [DataRequired("Type your current password."), Length(max=LONGEST)],
    )
    password = PasswordField(
        "New password, at least 12 characters",
        [DataRequired("Choose a new password."), _strong],
    )

    def address(self):
        """Return the email address, for the password check."""
        return current_user.email


def _start_session(member):
    # Forget anything the browser held before the person signed in.
    cookie.clear()
    cookie.permanent = True
    login_user(member)


def _next_page():
    page = request.args.get("next", "")
    if LOCAL_PAGE.fullmatch(page):
        return page
    return url_for("recipes.index")


def _new_member(form):
    return Member(
        name=form.name.data,
        email=form.email.data,
        password_hash=hash_password(form.password.data),
    )


def _email_taken(form):
    query = select(Member.id).where(Member.email == form.email.data)
    if session().scalar(query) is None:
        return False
    form.email.errors = [TAKEN]
    return True


def _form_page(template, form, **values):
    status = 422 if form.errors else 200
    return render_template(template, form=form, **values), status


@bp.route("/sign-up", methods=["GET", "POST"])
def sign_up():
    """Make an account and a household."""
    if current_user.is_authenticated:
        return redirect(url_for("recipes.index"), 303)
    form = SignUpForm()
    if form.validate_on_submit() and not _email_taken(form):
        member = _new_member(form)
        households.start_own(member, form.household.data)
        session().add(member)
        try:
            session().commit()
        except IntegrityError:
            # Somebody used the address a moment ago.
            session().rollback()
            form.email.errors = [TAKEN]
        else:
            _start_session(member)
            flash("Your household is ready.")
            return redirect(url_for("recipes.index"), 303)
    return _form_page("sign_up.html", form)


@bp.route("/sign-in", methods=["GET", "POST"])
def sign_in():
    """Check an email address and password."""
    if current_user.is_authenticated:
        return redirect(_next_page(), 303)
    form, problem, status = SignInForm(), "", 200
    if form.validate_on_submit():
        db, email = session(), form.email.data
        if not households.may_try_sign_in(db, email):
            problem = "Too many tries. Wait 15 minutes, then try again."
            status = 429
        else:
            member = db.scalar(select(Member).where(Member.email == email))
            if is_right(member, form.password.data):
                households.forget_attempts(db, email)
                db.commit()
                _start_session(member)
                return redirect(_next_page(), 303)
            # Never say which one, or people could look for accounts.
            problem = "The email address or password is not right."
            status = 422
    elif form.errors:
        status = 422
    return render_template("sign_in.html", form=form, problem=problem), status


@bp.post("/sign-out")
def sign_out():
    """Sign out on this device."""
    logout_user()
    cookie.clear()
    flash("You are signed out.")
    return redirect(url_for("recipes.index"), 303)


@bp.route("/password", methods=["GET", "POST"])
@members_only
def password():
    """Change the password and sign out every other device."""
    form = PasswordForm()
    if form.validate_on_submit():
        db, member = session(), current_user._get_current_object()
        if not households.may_try_sign_in(db, member.email):
            form.current.errors = ["Too many tries. Wait 15 minutes."]
        elif not is_right(member, form.current.data):
            form.current.errors = ["This is not your current password."]
        else:
            member.password_hash = hash_password(form.password.data)
            member.session_key = secrets.token_hex(16)
            households.forget_attempts(db, member.email)
            db.commit()
            _start_session(member)
            flash("Password changed. Other devices are signed out.")
            return redirect(url_for("household.show"), 303)
    return _form_page("password.html", form)


@bp.route("/join/<token>", methods=["GET", "POST"])
def join(token):
    """Accept an invitation, with a new or an existing account."""
    db = session()
    invitation = households.find_invitation(db, token)
    if invitation is None:
        return _link_ended()
    if current_user.is_authenticated:
        return _join_signed_in(token, invitation)
    form = JoinForm()
    if form.validate_on_submit() and not _email_taken(form):
        member = _new_member(form)
        try:
            joined = households.join(db, token, member)
        except IntegrityError:
            db.rollback()
            form.email.errors = [TAKEN]
        else:
            if not joined:
                return _link_ended()
            _start_session(member)
            return _welcome(member)
    return _form_page("join.html", form, household=invitation.household)


def _join_signed_in(token, invitation):
    db, member = session(), current_user._get_current_object()
    here = member.household_id == invitation.household_id
    alone = households.is_alone(db, member)
    if request.method == "POST" and alone and not here:
        if not households.join(db, token, member):
            return _link_ended()
        return _welcome(member)
    return render_template(
        "join_signed_in.html",
        household=invitation.household,
        here=here,
        alone=alone,
    )


def _welcome(member):
    flash(f"Welcome to {member.household.name}.")
    return redirect(url_for("household.show"), 303)


def _link_ended():
    return render_template(
        "message.html",
        title="This invitation has ended",
        message="A link works once, for seven days. Ask for a new one.",
    ), 410
