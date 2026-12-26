"""Authenticator app sign-in for administrators."""

from alembic import op
import sqlalchemy as sa

revision = "f1b3d5a7c890"
down_revision = "e9a1c3d5f679"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "admin_two_factor",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("secret", sa.String(255), nullable=True),
        sa.Column("pending_secret", sa.String(255), nullable=True),
        sa.Column("recovery_hashes", sa.JSON(), nullable=False),
        sa.Column("last_step", sa.BigInteger(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("admin_two_factor")
