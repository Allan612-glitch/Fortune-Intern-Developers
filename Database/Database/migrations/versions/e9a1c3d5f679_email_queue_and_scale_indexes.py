"""Queue announcement emails and index lookups that scan whole tables."""

from alembic import op
import sqlalchemy as sa

revision = "e9a1c3d5f679"
down_revision = "d8f0b2c4e568"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "announcement_email_batches",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("announcement_id", sa.Uuid(), sa.ForeignKey("announcements.id", ondelete="CASCADE"), nullable=False),
        sa.Column("recipients", sa.JSON(), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("rejected", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_announcement_email_batches_announcement_id", "announcement_email_batches", ["announcement_id"])
    op.create_index("ix_announcement_email_batches_due", "announcement_email_batches", ["status", "available_at"])
    op.create_index("ix_password_resets_user_id", "password_resets", ["user_id"])
    op.create_index("ix_applications_program_id", "applications", ["program_id"])


def downgrade() -> None:
    op.drop_index("ix_applications_program_id", table_name="applications")
    op.drop_index("ix_password_resets_user_id", table_name="password_resets")
    op.drop_table("announcement_email_batches")
