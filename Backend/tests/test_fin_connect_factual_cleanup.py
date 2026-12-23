"""The factual cleanup changes only the owner's three rejected catalog claims."""
import importlib.util
from pathlib import Path
import unittest

from alembic.migration import MigrationContext
from alembic.operations import Operations
import sqlalchemy as sa


def load_migration():
    path = Path(__file__).resolve().parents[2] / "Database/Database/migrations/versions/b4d6f8a0c235_remove_unverified_fin_connect_claims.py"
    spec = importlib.util.spec_from_file_location("factual_cleanup", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


class TestFactualCleanup(unittest.TestCase):
    def setUp(self):
        self.engine = sa.create_engine("sqlite://")
        metadata = sa.MetaData()
        self.events = sa.Table("fin_connect_events", metadata, sa.Column("id", sa.String, primary_key=True), sa.Column("body", sa.Text), sa.Column("is_active", sa.Boolean))
        self.programs = sa.Table("fin_connect_programs", metadata, sa.Column("id", sa.String, primary_key=True), sa.Column("people", sa.JSON), sa.Column("is_active", sa.Boolean))
        metadata.create_all(self.engine)
        self.migration = load_migration()

    def run_cleanup(self, connection):
        with Operations.context(MigrationContext.configure(connection)):
            self.migration.upgrade()

    def test_removes_only_rejected_claims_and_is_idempotent(self):
        with self.engine.begin() as connection:
            connection.execute(self.events.insert(), [
                {"id": "summit-2026", "body": "Three days of employer panels, live recruitment drives, portfolio clinics and the pitch stage. Two thousand delegates, forty exhibitors, one network.", "is_active": False},
                {"id": "lab-cohort-4", "body": "Five tracks, paid work sample for shortlisted applicants, then squad onboarding with a mentor and a shipped project per cycle.", "is_active": True},
                {"id": "custom", "body": "Owner event", "is_active": True},
            ])
            connection.execute(self.programs.insert(), {"id": "da", "people": ["Owner entry", "Analytics desks at MTN Ghana and Ecobank, where FIN fellows practise today", "Another entry"], "is_active": False})
            self.run_cleanup(connection)
            self.run_cleanup(connection)
            rows = {row.id: row for row in connection.execute(sa.select(self.events))}
            self.assertEqual(rows["summit-2026"].body, "Three days of employer panels, live recruitment drives, portfolio clinics and the pitch stage.")
            self.assertFalse(rows["summit-2026"].is_active)
            self.assertEqual(rows["lab-cohort-4"].body, "Five tracks covering software engineering, data analytics, ML and AI, UI/UX, and QA and DevOps.")
            self.assertEqual(rows["custom"].body, "Owner event")
            program = connection.execute(sa.select(self.programs)).one()
            self.assertEqual(program.people, ["Owner entry", "Another entry"])
            self.assertFalse(program.is_active)

    def test_preserves_admin_edited_content(self):
        with self.engine.begin() as connection:
            connection.execute(self.events.insert(), [{"id": item, "body": "Owner revised text", "is_active": True} for item in ("summit-2026", "lab-cohort-4")])
            connection.execute(self.programs.insert(), {"id": "da", "people": ["Owner revised entry"], "is_active": True})
            self.run_cleanup(connection)
            self.assertEqual([row.body for row in connection.execute(sa.select(self.events))], ["Owner revised text", "Owner revised text"])
            self.assertEqual(connection.execute(sa.select(self.programs.c.people)).scalar_one(), ["Owner revised entry"])
