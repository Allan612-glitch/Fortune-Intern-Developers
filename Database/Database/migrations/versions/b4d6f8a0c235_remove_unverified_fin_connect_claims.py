"""Remove only the owner-rejected claims from existing FIN Connect content."""

from alembic import op
import sqlalchemy as sa

revision = "b4d6f8a0c235"
down_revision = "a3c5e7f9b124"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    events = sa.table("fin_connect_events", sa.column("id", sa.String), sa.column("body", sa.Text))
    replacements = (
        ("summit-2026", "Three days of employer panels, live recruitment drives, portfolio clinics and the pitch stage. Two thousand delegates, forty exhibitors, one network.",
         "Three days of employer panels, live recruitment drives, portfolio clinics and the pitch stage."),
        ("lab-cohort-4", "Five tracks, paid work sample for shortlisted applicants, then squad onboarding with a mentor and a shipped project per cycle.",
         "Five tracks covering software engineering, data analytics, ML and AI, UI/UX, and QA and DevOps."),
    )
    for item_id, old, new in replacements:
        connection.execute(events.update().where(events.c.id == item_id, events.c.body == old).values(body=new))

    programs = sa.table("fin_connect_programs", sa.column("id", sa.String), sa.column("people", sa.JSON))
    old_claim = "Analytics desks at MTN Ghana and Ecobank, where FIN fellows practise today"
    people = connection.execute(sa.select(programs.c.people).where(programs.c.id == "da")).scalar_one_or_none()
    if isinstance(people, list) and old_claim in people:
        connection.execute(programs.update().where(programs.c.id == "da").values(people=[person for person in people if person != old_claim]))


def downgrade() -> None:
    # Do not reintroduce unverified statements or overwrite later admin edits.
    pass
