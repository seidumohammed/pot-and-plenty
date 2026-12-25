"""Add ticks on the shopping list."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    """Add one table."""
    op.create_table(
        "bought_tick",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "household_id",
            sa.Integer,
            sa.ForeignKey("household.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ref", sa.String(36), nullable=False),
        sa.Column("week", sa.Date, nullable=False),
        sa.Column("line", sa.String(210), nullable=False),
        sa.Column("amounts", JSONB, nullable=False),
        sa.Column(
            "member_id",
            sa.Integer,
            sa.ForeignKey("member.id", ondelete="SET NULL"),
        ),
        sa.Column(
            "at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("removed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("household_id", "ref", name="tick_once"),
    )
    op.create_index("tick_week", "bought_tick", ["household_id", "week"])
    op.create_index("ix_bought_tick_member_id", "bought_tick", ["member_id"])


def downgrade():
    """Remove it."""
    op.drop_table("bought_tick")
