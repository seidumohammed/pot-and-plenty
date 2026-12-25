"""The database tables."""

from datetime import datetime
from fractions import Fraction

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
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

    @property
    def steps(self):
        """The method, one step in each item."""
        return [s.strip() for s in self.method.splitlines() if s.strip()]


class IngredientLine(Base):
    """One line as it was typed, beside what we understood."""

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

    id: Mapped[int] = mapped_column(primary_key=True)
    recipe_id: Mapped[int] = mapped_column(
        ForeignKey("recipe.id", ondelete="CASCADE")
    )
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
    recipe: Mapped[Recipe] = relationship(back_populates="lines")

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
