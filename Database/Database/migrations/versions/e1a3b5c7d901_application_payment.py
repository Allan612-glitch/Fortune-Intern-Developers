"""Track the application that used a verified receipt."""

from alembic import op
import sqlalchemy as sa

revision = "e1a3b5c7d901"
down_revision = "c2a8e4f6b307"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("finance_records") as batch:
        batch.add_column(sa.Column("application_id", sa.Uuid(), nullable=True))
        batch.create_unique_constraint("uq_finance_records_application", ["application_id"])


def downgrade() -> None:
    with op.batch_alter_table("finance_records") as batch:
        batch.drop_constraint("uq_finance_records_application", type_="unique")
        batch.drop_column("application_id")
