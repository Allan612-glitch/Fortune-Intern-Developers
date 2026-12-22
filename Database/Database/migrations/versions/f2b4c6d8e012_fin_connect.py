"""FIN Connect on/off switches and registrations awaiting admin approval."""

from alembic import op
import sqlalchemy as sa

revision = "f2b4c6d8e012"
down_revision = "e1a3b5c7d901"
branch_labels = None
depends_on = None

ACTIVE = "status IN ('pending', 'approved')"


def upgrade() -> None:
    op.create_table(
        "fin_connect_item_settings",
        sa.Column("item_id", sa.String(length=64), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("item_id"),
    )
    op.create_table(
        "fin_connect_registrations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("program_id", sa.String(length=64), nullable=False),
        sa.Column("event_id", sa.String(length=64), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=False),
        sa.Column("institution", sa.String(length=200), nullable=False),
        sa.Column("chapter_city", sa.String(length=200), nullable=True),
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
    op.create_index("ix_fin_connect_registrations_user_id", "fin_connect_registrations", ["user_id"])
    op.create_index("ix_fin_connect_registrations_status", "fin_connect_registrations", ["status"])
    op.create_index(
        "uq_fin_connect_registrations_active",
        "fin_connect_registrations",
        ["user_id", "program_id", "event_id"],
        unique=True,
        postgresql_where=sa.text(ACTIVE),
        sqlite_where=sa.text(ACTIVE),
    )


def downgrade() -> None:
    op.drop_index("uq_fin_connect_registrations_active", table_name="fin_connect_registrations")
    op.drop_index("ix_fin_connect_registrations_status", table_name="fin_connect_registrations")
    op.drop_index("ix_fin_connect_registrations_user_id", table_name="fin_connect_registrations")
    op.drop_table("fin_connect_registrations")
    op.drop_table("fin_connect_item_settings")
