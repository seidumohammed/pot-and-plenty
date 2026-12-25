"""The database tables."""

import secrets
from datetime import date, datetime
from fractions import Fraction

from flask_login import UserMixin
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
    relationship,
)

from kitchen.foods import Food, load_foods
from kitchen.reader import Reading


class ExactNumber(TypeDecorator):
    """Keeps a fraction as text, such as "1/3", so it stays exact."""

    impl = String(60)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        """Turn a Fraction into text."""
        return None if value is None else str(value)

    def process_result_value(self, value, dialect):
        """Turn text back into a Fraction."""
        return None if value is None else Fraction(value)


class Base(DeclarativeBase):
    """The parent of every table."""


def _moment(**options):
    return mapped_column(DateTime(timezone=True), **options)


class Household(Base):
    """People who share recipes. Nobody else can see them."""

    __tablename__ = "household"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = _moment(server_default=func.now())


class Member(UserMixin, Base):
    """A person with an account, in one household at a time."""

    __tablename__ = "member"
    __table_args__ = (
        CheckConstraint("email = lower(email)", "email_lower"),
        CheckConstraint("role IN ('owner', 'member')", "role_known"),
        Index(
            "one_owner",
            "household_id",
            unique=True,
            postgresql_where=text("role = 'owner'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(
        ForeignKey("household.id"), index=True
    )
    role: Mapped[str] = mapped_column(String(10))
    name: Mapped[str] = mapped_column(String(60))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    # Part of the sign-in cookie. A new key ends every old session.
    session_key: Mapped[str] = mapped_column(
        String(32), default=lambda: secrets.token_hex(16)
    )
    created_at: Mapped[datetime] = _moment(server_default=func.now())
    household: Mapped[Household] = relationship()

    @property
    def is_owner(self):
        """Say whether this person may invite and remove people."""
        return self.role == "owner"

    def get_id(self):
        """Return what the sign-in cookie remembers."""
        return f"{self.id}:{self.session_key}"


class Invitation(Base):
    """A link that lets one person join. We keep only its hash."""

    __tablename__ = "invitation"

    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(
        ForeignKey("household.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = _moment()
    used_at: Mapped[datetime | None] = _moment()
    household: Mapped[Household] = relationship()


class EmailLink(Base):
    """A link sent by email. It works once. We keep only its hash."""

    __tablename__ = "email_link"
    __table_args__ = (
        CheckConstraint("purpose IN ('sign_up', 'reset')", "purpose_known"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    purpose: Mapped[str] = mapped_column(String(10))
    email: Mapped[str] = mapped_column(String(254), index=True)
    invitation_id: Mapped[int | None] = mapped_column(
        ForeignKey("invitation.id", ondelete="CASCADE"), index=True
    )
    expires_at: Mapped[datetime] = _moment()
    invitation: Mapped[Invitation | None] = relationship()


class Attempt(Base):
    """One try at something we limit, forgotten after a day."""

    __tablename__ = "attempt"
    __table_args__ = (Index("attempt_search", "key_hash", "at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    key_hash: Mapped[str] = mapped_column(String(64))
    at: Mapped[datetime] = _moment()


class Recipe(Base):
    """A dish, its method and how many people it serves."""

    __tablename__ = "recipe"
    __table_args__ = (
        CheckConstraint("servings BETWEEN 1 AND 50", "servings_sensible"),
        CheckConstraint("minutes BETWEEN 1 AND 1440", "minutes_sensible"),
        CheckConstraint("measures IN ('metric', 'us')", "measures_known"),
        Index("recipe_search", "search", postgresql_using="gin"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # Empty for the sample recipes, which everybody can read.
    household_id: Mapped[int | None] = mapped_column(
        ForeignKey("household.id", ondelete="CASCADE"), index=True
    )
    # Goes up with each save, so two people cannot overwrite each other.
    version: Mapped[int] = mapped_column()
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    title: Mapped[str] = mapped_column(String(80))
    summary: Mapped[str] = mapped_column(String(200))
    cuisine: Mapped[str] = mapped_column(String(40))
    minutes: Mapped[int]
    servings: Mapped[int]
    measures: Mapped[str] = mapped_column(String(10))
    method: Mapped[str] = mapped_column(Text)
    search: Mapped[str] = mapped_column(TSVECTOR, deferred=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now()
    )
    lines: Mapped[list["IngredientLine"]] = relationship(
        order_by="IngredientLine.position",
        cascade="all, delete-orphan",
        back_populates="recipe",
    )
    __mapper_args__ = {"version_id_col": version}

    @property
    def steps(self):
        """The method, one step in each item."""
        return [s.strip() for s in self.method.splitlines() if s.strip()]


class LineColumns:
    """A line as it was typed, beside what we understood."""

    id: Mapped[int] = mapped_column(primary_key=True)
    position: Mapped[int]
    text: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(10))
    amount: Mapped[Fraction | None] = mapped_column(ExactNumber)
    unit: Mapped[str] = mapped_column(String(20))
    food: Mapped[str] = mapped_column(String(200), index=True)
    note: Mapped[str] = mapped_column(String(300))
    pack_amount: Mapped[Fraction | None] = mapped_column(ExactNumber)
    pack_unit: Mapped[str] = mapped_column(String(20))
    question: Mapped[str] = mapped_column(String(200))

    def store(self, reading):
        """Copy a Reading into this row."""
        self.text = reading.text
        self.status = reading.status
        self.amount = reading.amount
        self.unit = reading.unit
        self.food = reading.food.name if reading.food else ""
        self.note = reading.note
        self.pack_amount, self.pack_unit = reading.pack or (None, "")
        self.question = reading.question

    def reading(self):
        """Give the row back as a Reading, ready for sums."""
        food = None
        if self.food:
            food = load_foods().get(self.food) or Food(self.food, "Other")
        pack = None
        if self.pack_amount is not None:
            pack = (self.pack_amount, self.pack_unit)
        return Reading(
            text=self.text,
            status=self.status,
            amount=self.amount,
            unit=self.unit,
            food=food,
            note=self.note,
            pack=pack,
            question=self.question,
        )


class IngredientLine(LineColumns, Base):
    """One line of a recipe."""

    __tablename__ = "ingredient_line"
    __table_args__ = (
        # Checked at the end, so lines can swap places in one save.
        UniqueConstraint(
            "recipe_id",
            "position",
            name="line_position",
            deferrable=True,
            initially="DEFERRED",
        ),
        CheckConstraint(
            "status IN ('read', 'ask', 'heading', 'kept')", "status_known"
        ),
    )

    recipe_id: Mapped[int] = mapped_column(
        ForeignKey("recipe.id", ondelete="CASCADE")
    )
    recipe: Mapped[Recipe] = relationship(back_populates="lines")


class PlannedMeal(Base):
    """A recipe on a day, with its own copy of the ingredients.

    Changing the recipe later does not change a week that is already
    planned, unless the person says so.
    """

    __tablename__ = "planned_meal"
    __table_args__ = (
        CheckConstraint("people BETWEEN 1 AND 50", "people_sensible"),
        Index("planned_week", "household_id", "day"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(
        ForeignKey("household.id", ondelete="CASCADE")
    )
    day: Mapped[date]
    people: Mapped[int]
    # Empty when the recipe has been deleted. The meal stays.
    recipe_id: Mapped[int | None] = mapped_column(
        ForeignKey("recipe.id", ondelete="SET NULL"), index=True
    )
    # The version that was copied. A higher one means it has changed.
    recipe_version: Mapped[int]
    title: Mapped[str] = mapped_column(String(80))
    servings: Mapped[int]
    measures: Mapped[str] = mapped_column(String(10))
    recipe: Mapped[Recipe | None] = relationship()
    lines: Mapped[list["PlannedLine"]] = relationship(
        order_by="PlannedLine.position", cascade="all, delete-orphan"
    )

    @property
    def is_outdated(self):
        """Say whether the recipe changed after it was planned."""
        return bool(self.recipe) and (
            self.recipe.version != self.recipe_version
        )


class PlannedLine(LineColumns, Base):
    """One line of a planned meal."""

    __tablename__ = "planned_line"

    meal_id: Mapped[int] = mapped_column(
        ForeignKey("planned_meal.id", ondelete="CASCADE"), index=True
    )


class BoughtTick(Base):
    """Something ticked on the shopping list of one week.

    The phone makes the reference, so a tick sent twice is stored once.
    An unticked row stays, so a late copy cannot bring it back.
    """

    __tablename__ = "bought_tick"
    __table_args__ = (
        UniqueConstraint("household_id", "ref", name="tick_once"),
        Index("tick_week", "household_id", "week"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(
        ForeignKey("household.id", ondelete="CASCADE")
    )
    ref: Mapped[str] = mapped_column(String(36))
    # The Monday of the week on the list.
    week: Mapped[date]
    # Which line, such as "food:onion".
    line: Mapped[str] = mapped_column(String(210))
    # There is enough for this much, such as {"piece": "4"}.
    amounts: Mapped[dict] = mapped_column(JSONB)
    # Empty when that person has deleted their account.
    member_id: Mapped[int | None] = mapped_column(
        ForeignKey("member.id", ondelete="SET NULL"), index=True
    )
    at: Mapped[datetime] = _moment(server_default=func.now())
    removed_at: Mapped[datetime | None] = _moment()
    member: Mapped[Member | None] = relationship()
