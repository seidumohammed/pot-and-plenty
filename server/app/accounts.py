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

from . import households, limits, links
from .access import members_only
from .db import session
from .models import Member
from .passwords import LONGEST, hash_password, is_right, problem_with

bp = Blueprint("accounts", __name__)
login_manager = LoginManager()

# A page on this site. Two slashes would lead to another site.
LOCAL_PAGE = re.compile(r"/(?!/)[\w\-./]*")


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


class EmailForm(FlaskForm):
    """An address to send a link to."""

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


class NewPasswordForm(FlaskForm):
    """A new password for the address that a link was sent to."""

    password = PasswordField(
        "Password, at least 12 characters",
        [DataRequired("Choose a password."), _strong],
    )

    def __init__(self, email):
        """Remember the address, for the password check."""
        super().__init__()
        self._email = email

    def address(self):
        """Return the email address, for the password check."""
        return self._email


class JoinForm(NewPasswordForm):
    """What we need to know about a new person."""

    name = StringField(
        "Your name",
        [DataRequired("Type your name."), Length(max=60)],
        [_strip],
    )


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


class DeleteForm(FlaskForm):
    """The password, to be sure it is really this person."""

    current = PasswordField(
        "Your password",
        [DataRequired("Type your password."), Length(max=LONGEST)],
    )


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


def _form_page(template, form, **values):
    status = 422 if form.errors else 200
    return render_template(template, form=form, **values), status


def _check_email(form):
    return render_template("check_email.html", email=form.email.data)


def _ask_for_link(form, purpose, send):
    """Send a link and say so, in the same words for everybody."""
    if form.validate_on_submit():
        db, email = session(), form.email.data
        if limits.may_send_mail(db, purpose, email):
            send(db, email)
            return _check_email(form)
        form.email.errors = [
            "Too many emails were asked for. Try again in an hour."
        ]
    return None


@bp.route("/sign-up", methods=["GET", "POST"])
def sign_up():
    """Ask for an email address and send a link to it."""
    if current_user.is_authenticated:
        return redirect(url_for("recipes.index"), 303)
    form = EmailForm()
    sent = _ask_for_link(form, links.SIGN_UP, links.send_sign_up)
    return sent or _form_page("sign_up.html", form)


@bp.route("/start/<token>", methods=["GET", "POST"])
def start(token):
    """Finish an account from the link in the email.

    Nothing is saved before this. Otherwise somebody could prepare an
    account with another person's address and a password they know.
    """
    db = session()
    link = links.find(db, token, links.SIGN_UP)
    if link is None:
        return _email_link_ended("accounts.sign_up")
    invited = link.invitation
    form = (JoinForm if invited else SignUpForm)(link.email)
    if form.validate_on_submit():
        member = Member(
            name=form.name.data,
            email=link.email,
            password_hash=hash_password(form.password.data),
        )
        try:
            done = _save_new(db, token, member, form)
        except IntegrityError:
            # Another link to this address was used a moment ago.
            db.rollback()
            return _email_link_ended("accounts.sign_up")
        if not done and invited:
            return _link_ended()
        if not done:
            return _email_link_ended("accounts.sign_up")
        _start_session(member)
        return _welcome(member)
    household = invited.household if invited else None
    return _form_page(
        "start.html", form, email=link.email, household=household
    )


def _save_new(db, token, member, form):
    link = links.find(db, token, links.SIGN_UP, lock=True)
    if link is None:
        return False
    invitation_id = link.invitation_id
    links.forget(db, member.email)
    if invitation_id:
        return households.join(db, invitation_id, member)
    households.start_own(member, form.household.data)
    db.add(member)
    db.commit()
    return True


@bp.route("/forgot", methods=["GET", "POST"])
def forgot():
    """Send a link for choosing a new password."""
    form = EmailForm()
    sent = _ask_for_link(form, links.RESET, links.send_reset)
    return sent or _form_page("forgot.html", form)


@bp.route("/reset/<token>", methods=["GET", "POST"])
def reset(token):
    """Choose a new password from the link in the email."""
    db = session()
    link = links.find(db, token, links.RESET)
    if link is None:
        return _email_link_ended("accounts.forgot")
    form = NewPasswordForm(link.email)
    if form.validate_on_submit():
        link = links.find(db, token, links.RESET, lock=True)
        query = select(Member).where(Member.email == form.address())
        member = db.scalar(query)
        if link is None or member is None:
            return _email_link_ended("accounts.forgot")
        _set_password(db, member, form.password.data)
        flash("Password changed. Other devices are signed out.")
        return redirect(url_for("recipes.index"), 303)
    return _form_page("reset.html", form, email=link.email)


def _set_password(db, member, password):
    member.password_hash = hash_password(password)
    member.session_key = secrets.token_hex(16)
    limits.forget(db, "sign-in", member.email)
    links.forget(db, member.email)
    db.commit()
    links.tell_password_changed(member.email)
    _start_session(member)


@bp.route("/sign-in", methods=["GET", "POST"])
def sign_in():
    """Check an email address and password."""
    if current_user.is_authenticated:
        return redirect(_next_page(), 303)
    form, problem, status = SignInForm(), "", 200
    if form.validate_on_submit():
        db, email = session(), form.email.data
        if not limits.may_sign_in(db, email):
            problem = "Too many tries. Wait 15 minutes, then try again."
            status = 429
        else:
            member = db.scalar(select(Member).where(Member.email == email))
            if is_right(member, form.password.data):
                limits.forget(db, "sign-in", email)
                db.commit()
                _start_session(member)
                return redirect(_next_page(), 303)
            # Never say which one, or people could look for accounts.
            problem = "The email address or password is not right."
            status = 422
    elif form.errors:
        status = 422
    return render_template("sign_in.html", form=form, problem=problem), status


def _forget_copies(response):
    """Tell the browser to delete the list it kept for the shop."""
    response.headers["Clear-Site-Data"] = '"storage"'
    return response


@bp.post("/sign-out")
def sign_out():
    """Sign out on this device."""
    logout_user()
    cookie.clear()
    flash("You are signed out.")
    return _forget_copies(redirect(url_for("recipes.index"), 303))


@bp.route("/password", methods=["GET", "POST"])
@members_only
def password():
    """Change the password and sign out every other device."""
    form = PasswordForm()
    if form.validate_on_submit():
        db, member = session(), current_user._get_current_object()
        if not limits.may_sign_in(db, member.email):
            form.current.errors = ["Too many tries. Wait 15 minutes."]
        elif not is_right(member, form.current.data):
            form.current.errors = ["This is not your current password."]
        else:
            _set_password(db, member, form.password.data)
            flash("Password changed. Other devices are signed out.")
            return redirect(url_for("household.show"), 303)
    return _form_page("password.html", form)


@bp.route("/delete-account", methods=["GET", "POST"])
@members_only
def delete_account():
    """Ask for the password, then remove the account for good."""
    db, member = session(), current_user._get_current_object()
    form = DeleteForm()
    if form.validate_on_submit():
        if not limits.may_sign_in(db, member.email):
            form.current.errors = ["Too many tries. Wait 15 minutes."]
        elif not is_right(member, form.current.data):
            form.current.errors = ["This is not your password."]
        elif households.delete_account(db, member):
            logout_user()
            cookie.clear()
            flash("Your account is deleted.")
            return _forget_copies(redirect(url_for("recipes.index"), 303))
        else:
            flash("Something changed at the same moment. Please look again.")
            return redirect(url_for("household.show"), 303)
    return _form_page(
        "delete_account.html",
        form,
        alone=households.is_alone(db, member),
        heir=households.next_owner(db, member),
    )


@bp.route("/join/<token>", methods=["GET", "POST"])
def join(token):
    """Accept an invitation, with a new or an existing account."""
    db = session()
    invitation = households.find_invitation(db, token)
    if invitation is None:
        return _link_ended()
    if current_user.is_authenticated:
        return _join_signed_in(invitation)
    form = EmailForm()
    sent = _ask_for_link(
        form,
        links.SIGN_UP,
        lambda db, email: links.send_sign_up(db, email, invitation),
    )
    return sent or _form_page(
        "join.html", form, household=invitation.household
    )


def _join_signed_in(invitation):
    db, member = session(), current_user._get_current_object()
    here = member.household_id == invitation.household_id
    alone = households.is_alone(db, member)
    if request.method == "POST" and alone and not here:
        if not households.join(db, invitation.id, member):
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


def _email_link_ended(endpoint):
    return render_template(
        "message.html",
        title="This link has ended",
        message="It was used already, or it is too old.",
        again=url_for(endpoint),
    ), 410
