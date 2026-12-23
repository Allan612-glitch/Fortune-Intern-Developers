"""FIN Developer Lab applications awaiting admin approval (replaces the WhatsApp Apply link)."""

from alembic import op
import sqlalchemy as sa

revision = "c7e9a1b3d457"
down_revision = "b4d6f8a0c235"
branch_labels = None
depends_on = None

ACTIVE = "status IN ('pending', 'approved')"


def upgrade() -> None:
    op.create_table(
        "fin_connect_lab_applications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("track", sa.String(length=64), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=False),
        sa.Column("institution", sa.String(length=200), nullable=False),
        sa.Column("portfolio_url", sa.String(length=500), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("decided_by", sa.Uuid(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["decided_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_fin_connect_lab_applications_user_id", "fin_connect_lab_applications", ["user_id"])
    op.create_index("ix_fin_connect_lab_applications_status", "fin_connect_lab_applications", ["status"])
    op.create_index(
        "uq_fin_connect_lab_applications_active",
        "fin_connect_lab_applications",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text(ACTIVE),
        sqlite_where=sa.text(ACTIVE),
    )


def downgrade() -> None:
    op.drop_index("uq_fin_connect_lab_applications_active", table_name="fin_connect_lab_applications")
    op.drop_index("ix_fin_connect_lab_applications_status", table_name="fin_connect_lab_applications")
    op.drop_index("ix_fin_connect_lab_applications_user_id", table_name="fin_connect_lab_applications")
    op.drop_table("fin_connect_lab_applications")
