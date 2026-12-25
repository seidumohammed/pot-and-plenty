"""Add accounts, households and invitations."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def _moment(name, **options):
    return sa.Column(name, sa.DateTime(timezone=True), **options)


def upgrade():
    """Add the tables. Recipes already here stay open to everybody."""
    op.create_table(
        "household",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(60), nullable=False),
        _moment("created_at", server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "member",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "household_id",
            sa.Integer,
            sa.ForeignKey("household.id"),
            nullable=False,
        ),
        sa.Column("role", sa.String(10), nullable=False),
        sa.Column("name", sa.String(60), nullable=False),
        sa.Column("email", sa.String(254), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(200), nullable=False),
        sa.Column("session_key", sa.String(32), nullable=False),
        _moment("created_at", server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("email = lower(email)", name="email_lower"),
        sa.CheckConstraint("role IN ('owner', 'member')", name="role_known"),
    )
    op.create_index("ix_member_household_id", "member", ["household_id"])
    op.create_index(
        "one_owner",
        "member",
        ["household_id"],
        unique=True,
        postgresql_where=sa.text("role = 'owner'"),
    )
    op.create_table(
        "invitation",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "household_id",
            sa.Integer,
            sa.ForeignKey("household.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        _moment("expires_at", nullable=False),
        _moment("used_at"),
    )
    op.create_index(
        "ix_invitation_household_id", "invitation", ["household_id"]
    )
    op.create_table(
        "sign_in_attempt",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("email_hash", sa.String(64), nullable=False),
        _moment("at", nullable=False),
    )
    op.create_index("attempt_search", "sign_in_attempt", ["email_hash", "at"])
    op.add_column(
        "recipe",
        sa.Column(
            "household_id",
            sa.Integer,
            sa.ForeignKey("household.id", ondelete="CASCADE"),
        ),
    )
    op.create_index("ix_recipe_household_id", "recipe", ["household_id"])
    # The default fills in recipes that are already here.
    op.add_column(
        "recipe",
        sa.Column("version", sa.Integer, server_default="1", nullable=False),
    )
    op.alter_column("recipe", "version", server_default=None)


def downgrade():
    """Remove accounts, and private recipes so none become public."""
    op.execute("DELETE FROM recipe WHERE household_id IS NOT NULL")
    op.drop_column("recipe", "version")
    op.drop_column("recipe", "household_id")
    op.drop_table("sign_in_attempt")
    op.drop_table("invitation")
    op.drop_table("member")
    op.drop_table("household")
