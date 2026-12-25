"""Add planned meals, each with its own copy of the ingredients."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    """Add the tables."""
    op.create_table(
        "planned_meal",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "household_id",
            sa.Integer,
            sa.ForeignKey("household.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("day", sa.Date, nullable=False),
        sa.Column("people", sa.Integer, nullable=False),
        sa.Column(
            "recipe_id",
            sa.Integer,
            sa.ForeignKey("recipe.id", ondelete="SET NULL"),
        ),
        sa.Column("recipe_version", sa.Integer, nullable=False),
        sa.Column("title", sa.String(80), nullable=False),
        sa.Column("servings", sa.Integer, nullable=False),
        sa.Column("measures", sa.String(10), nullable=False),
        sa.CheckConstraint("people BETWEEN 1 AND 50", name="people_sensible"),
    )
    op.create_index("planned_week", "planned_meal", ["household_id", "day"])
    op.create_index("ix_planned_meal_recipe_id", "planned_meal", ["recipe_id"])
    op.create_table(
        "planned_line",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "meal_id",
            sa.Integer,
            sa.ForeignKey("planned_meal.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("text", sa.String(200), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        # Fractions as text, such as "1/3", like the recipe's own lines.
        sa.Column("amount", sa.String(60)),
        sa.Column("unit", sa.String(20), nullable=False),
        sa.Column("food", sa.String(200), nullable=False),
        sa.Column("note", sa.String(300), nullable=False),
        sa.Column("pack_amount", sa.String(60)),
        sa.Column("pack_unit", sa.String(20), nullable=False),
        sa.Column("question", sa.String(200), nullable=False),
    )
    op.create_index("ix_planned_line_meal_id", "planned_line", ["meal_id"])
    op.create_index("ix_planned_line_food", "planned_line", ["food"])


def downgrade():
    """Remove every plan."""
    op.drop_table("planned_line")
    op.drop_table("planned_meal")
