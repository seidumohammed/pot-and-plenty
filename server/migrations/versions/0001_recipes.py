"""Create recipes and their ingredient lines."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import TSVECTOR

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def _moment(name):
    return sa.Column(
        name, sa.DateTime, server_default=sa.func.now(), nullable=False
    )


def upgrade():
    """Make both tables."""
    op.create_table(
        "recipe",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("slug", sa.String(100), nullable=False, unique=True),
        sa.Column("title", sa.String(80), nullable=False),
        sa.Column("summary", sa.String(200), nullable=False),
        sa.Column("cuisine", sa.String(40), nullable=False),
        sa.Column("minutes", sa.Integer, nullable=False),
        sa.Column("servings", sa.Integer, nullable=False),
        sa.Column("measures", sa.String(10), nullable=False),
        sa.Column("method", sa.Text, nullable=False),
        sa.Column("search", TSVECTOR, nullable=False),
        _moment("created_at"),
        _moment("updated_at"),
        sa.CheckConstraint(
            "servings BETWEEN 1 AND 50", name="servings_sensible"
        ),
        sa.CheckConstraint(
            "minutes BETWEEN 1 AND 1440", name="minutes_sensible"
        ),
        sa.CheckConstraint(
            "measures IN ('metric', 'us')", name="measures_known"
        ),
    )
    op.create_index(
        "recipe_search", "recipe", ["search"], postgresql_using="gin"
    )
    op.create_table(
        "ingredient_line",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "recipe_id",
            sa.Integer,
            sa.ForeignKey("recipe.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("text", sa.String(200), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("amount", sa.String(60)),
        sa.Column("unit", sa.String(20), nullable=False),
        sa.Column("food", sa.String(200), nullable=False),
        sa.Column("note", sa.String(300), nullable=False),
        sa.Column("pack_amount", sa.String(60)),
        sa.Column("pack_unit", sa.String(20), nullable=False),
        sa.Column("question", sa.String(200), nullable=False),
        sa.UniqueConstraint(
            "recipe_id",
            "position",
            name="line_position",
            deferrable=True,
            initially="DEFERRED",
        ),
        sa.CheckConstraint(
            "status IN ('read', 'ask', 'heading', 'kept')",
            name="status_known",
        ),
    )
    op.create_index("ix_ingredient_line_food", "ingredient_line", ["food"])


def downgrade():
    """Remove both tables."""
    op.drop_table("ingredient_line")
    op.drop_table("recipe")
