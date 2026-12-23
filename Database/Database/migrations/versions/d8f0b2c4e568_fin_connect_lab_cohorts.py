"""Link Developer Lab applications to a Lab cohort (a "lab" event card).

Applications sent before this change keep event_id "" (a general Lab application).
"""

from alembic import op
import sqlalchemy as sa

revision = "d8f0b2c4e568"
down_revision = "c7e9a1b3d457"
branch_labels = None
depends_on = None

TABLE = "fin_connect_lab_applications"
INDEX = "uq_fin_connect_lab_applications_active"
ACTIVE = "status IN ('pending', 'approved')"


def upgrade() -> None:
    op.add_column(TABLE, sa.Column("event_id", sa.String(length=64), nullable=False, server_default=""))
    op.drop_index(INDEX, table_name=TABLE)
    op.create_index(
        INDEX, TABLE, ["user_id", "event_id"], unique=True,
        postgresql_where=sa.text(ACTIVE), sqlite_where=sa.text(ACTIVE),
    )


def downgrade() -> None:
    # The old index allows one active application per student; refuse rather than change anyone's status.
    duplicates = op.get_bind().execute(sa.text(
        f"SELECT 1 FROM {TABLE} WHERE {ACTIVE} GROUP BY user_id HAVING COUNT(*) > 1 LIMIT 1"
    )).first()
    if duplicates:
        raise RuntimeError(
            "Some students have more than one pending or approved Lab application. "
            "Reject the extra ones before downgrading."
        )
    op.drop_index(INDEX, table_name=TABLE)
    op.create_index(
        INDEX, TABLE, ["user_id"], unique=True,
        postgresql_where=sa.text(ACTIVE), sqlite_where=sa.text(ACTIVE),
    )
    op.drop_column(TABLE, "event_id")
