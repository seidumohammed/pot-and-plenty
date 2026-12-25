"""Add emailed links, and count tries of every kind."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def _moment(name):
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False)


def _tries(table, column, index):
    op.create_table(
        table,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(column, sa.String(64), nullable=False),
        _moment("at"),
    )
    op.create_index(index, table, [column, "at"])


def upgrade():
    """Old tries are dropped. They matter for 15 minutes at most."""
    op.drop_table("sign_in_attempt")
    _tries("attempt", "key_hash", "attempt_search")
    op.create_table(
        "email_link",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("purpose", sa.String(10), nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column(
            "invitation_id",
            sa.Integer,
            sa.ForeignKey("invitation.id", ondelete="CASCADE"),
        ),
        _moment("expires_at"),
        sa.CheckConstraint(
            "purpose IN ('sign_up', 'reset')", name="purpose_known"
        ),
    )
    op.create_index("ix_email_link_email", "email_link", ["email"])
    op.create_index(
        "ix_email_link_invitation_id", "email_link", ["invitation_id"]
    )


def downgrade():
    """Go back to counting only sign-ins."""
    op.drop_table("email_link")
    op.drop_table("attempt")
    _tries("sign_in_attempt", "email_hash", "attempt_search")
