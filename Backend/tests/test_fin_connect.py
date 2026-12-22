import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from Backend.api.deps import get_current_user
from Backend.database import get_session
from Backend.main import create_app
from Database.models import audit_event, fin_connect_event, fin_connect_program, notification, user

MIGRATION = Path(__file__).resolve().parents[2] / "Database/Database/migrations/versions/a3c5e7f9b124_fin_connect_programs_events.py"


def load_seed():
    """The programs and events the migration puts in the database."""
    spec = importlib.util.spec_from_file_location("fin_connect_migration", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.PROGRAMS, module.EVENTS


SEED_PROGRAMS, SEED_EVENTS = load_seed()

REGISTRATION = {
    "program_id": "gd",
    "event_id": "gd-seminar",
    "phone": "+233 24 000 0000",
    "institution": "KNUST",
    "chapter_city": "Kumasi",
}

NEW_PROGRAM = {
    "title": "AI & Productivity Clinic",
    "tag": "Free · Monthly",
    "lecture": "Hands on sessions with AI tools for study and work.",
    "jobs": ["Operations Analyst", "  ", "Research Assistant"],
    "people": [],
    "demand": "",
}

NEW_EVENT = {
    "area": "programs",
    "program_id": "gd",
    "icon": "pen",
    "tone": "orange",
    "date": "2030-05-01",
    "title": "Graphic Design Seminar · Accra",
    "location": "UPSA, Accra",
    "body": "A second seminar for students in Accra.",
}


class TestFinConnect(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        SQLModel.metadata.create_all(self.engine)
        self.student = user(name="Ama Student", email="student@example.test")
        self.admin = user(name="Kofi Admin", email="admin@example.test", is_admin=True)
        self.staff = user(name="Staff Member", email="staff@example.test", staff_role="applications", staff_status="active")
        with Session(self.engine, expire_on_commit=False) as session:
            session.add_all([self.student, self.admin, self.staff])
            session.add_all(
                fin_connect_program(**program, sort_order=index) for index, program in enumerate(SEED_PROGRAMS, start=1)
            )
            session.commit()
            session.add_all(fin_connect_event(**event) for event in SEED_EVENTS)
            session.commit()
        self.app = create_app()

        def override_session():
            with Session(self.engine, expire_on_commit=False) as session:
                yield session

        self.app.dependency_overrides[get_session] = override_session
        self.act_as(self.student)
        self.client = TestClient(self.app)

    def tearDown(self):
        self.client.close()
        self.app.dependency_overrides.clear()
        self.engine.dispose()

    def act_as(self, account):
        self.app.dependency_overrides[get_current_user] = lambda: account

    def as_admin(self, method, path, **kwargs):
        self.act_as(self.admin)
        response = self.client.request(method, path, **kwargs)
        self.act_as(self.student)
        return response

    def register(self, **changes):
        return self.client.post("/api/fin-connect/registrations", json={**REGISTRATION, **changes})

    def switch(self, kind, item_id, is_active):
        return self.as_admin("PATCH", f"/api/admin/fin-connect/{kind}s/{item_id}", json={"is_active": is_active})

    def catalog(self):
        body = self.client.get("/api/fin-connect/catalog").json()
        return [row["id"] for row in body["programs"]], [row["id"] for row in body["events"]]

    def audit_actions(self):
        with Session(self.engine) as session:
            return [row.action for row in session.exec(select(audit_event)).all()]

    # -- what visitors see ---------------------------------------------------

    def test_seed_holds_the_programs_and_events_the_page_showed_before(self):
        self.assertEqual([row["id"] for row in SEED_PROGRAMS], ["ps", "rc", "gd", "sd", "da", "ns", "cs"])
        program_ids = {row["id"] for row in SEED_PROGRAMS}
        for event in SEED_EVENTS:
            if event["area"] == "programs":
                self.assertIn(event["program_id"], program_ids)
            else:
                self.assertIsNone(event["program_id"])

    def test_catalog_is_public_and_shows_switched_on_items(self):
        self.app.dependency_overrides.pop(get_current_user)

        response = self.client.get("/api/fin-connect/catalog")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual([row["id"] for row in body["programs"]], ["ps", "rc", "gd", "sd", "da", "ns", "cs"])
        self.assertEqual(len(body["events"]), 8)
        summit = next(row for row in body["events"] if row["id"] == "summit-2026")
        self.assertEqual(summit["date"], "2026-11-12")
        self.assertEqual(summit["program_id"], "cs")
        self.assertEqual(body["programs"][0]["jobs"][0], "Corporate Trainer & Facilitator")

    def test_switching_a_program_off_hides_it_and_its_events(self):
        response = self.switch("program", "gd", False)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["is_active"])
        programs, events = self.catalog()
        self.assertNotIn("gd", programs)
        self.assertNotIn("gd-seminar", events)
        self.assertIn("ps", programs)
        admin_events = {row["id"]: row for row in self.as_admin("GET", "/api/admin/fin-connect/events").json()}
        self.assertTrue(admin_events["gd-seminar"]["is_active"])
        self.assertFalse(admin_events["gd-seminar"]["visible"])

        self.switch("program", "gd", True)
        self.assertIn("gd-seminar", self.catalog()[1])

    def test_switching_an_event_off_hides_only_the_event(self):
        self.assertEqual(self.switch("event", "lab-cohort-4", False).status_code, 200)

        programs, events = self.catalog()
        self.assertNotIn("lab-cohort-4", events)
        self.assertEqual(len(programs), 7)

    # -- programs ------------------------------------------------------------

    def test_admin_creates_a_program_that_visitors_see(self):
        response = self.as_admin("POST", "/api/admin/fin-connect/programs", json=NEW_PROGRAM)

        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body["id"], "ai-productivity-clinic")
        self.assertEqual(body["jobs"], ["Operations Analyst", "Research Assistant"])
        self.assertTrue(body["is_active"])
        self.assertEqual(self.catalog()[0][-1], "ai-productivity-clinic")
        self.assertIn("fin_connect.program.create", self.audit_actions())

    def test_programs_with_the_same_title_get_different_ids(self):
        first = self.as_admin("POST", "/api/admin/fin-connect/programs", json=NEW_PROGRAM).json()
        second = self.as_admin("POST", "/api/admin/fin-connect/programs", json=NEW_PROGRAM).json()

        self.assertEqual(second["id"], f"{first['id']}-2")

    def test_program_can_be_created_hidden(self):
        response = self.as_admin("POST", "/api/admin/fin-connect/programs", json={**NEW_PROGRAM, "is_active": False})

        self.assertEqual(response.status_code, 201)
        self.assertNotIn(response.json()["id"], self.catalog()[0])

    def test_admin_edits_a_program(self):
        response = self.as_admin("PATCH", "/api/admin/fin-connect/programs/gd", json={
            "title": "Graphic Design Masterclass",
            "people": ["Paula Scher", ""],
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["title"], "Graphic Design Masterclass")
        self.assertEqual(response.json()["people"], ["Paula Scher"])
        self.assertEqual(response.json()["tag"], "Free · One month project")
        with Session(self.engine) as session:
            event = session.exec(select(audit_event).where(audit_event.action == "fin_connect.program.update")).one()
        self.assertEqual(event.object_id, "gd")
        self.assertEqual(event.details["changes"]["title"], {"before": "[redacted]", "after": "[redacted]"})

    def test_switching_is_recorded_in_the_audit_trail(self):
        self.switch("event", "launchpad-finale", False)

        with Session(self.engine) as session:
            event = session.exec(select(audit_event).where(audit_event.action == "fin_connect.event.update")).one()
        self.assertEqual(event.object_id, "launchpad-finale")
        self.assertEqual(event.details["changes"]["is_active"], {"before": True, "after": False})

    def test_program_fields_are_checked(self):
        create = lambda **changes: self.as_admin("POST", "/api/admin/fin-connect/programs", json={**NEW_PROGRAM, **changes})

        self.assertEqual(create(title=" ").status_code, 422)
        self.assertEqual(create(lecture="").status_code, 422)
        self.assertEqual(create(jobs=["x"] * 21).status_code, 422)
        self.assertEqual(create(id="chosen-id").status_code, 422)
        self.assertEqual(self.as_admin("PATCH", "/api/admin/fin-connect/programs/gd", json={"title": None}).status_code, 422)
        self.assertEqual(self.as_admin("PATCH", "/api/admin/fin-connect/programs/nope", json={"title": "Anything"}).status_code, 404)

    def test_program_with_events_or_registrations_cannot_be_deleted(self):
        self.assertEqual(self.as_admin("DELETE", "/api/admin/fin-connect/programs/gd").status_code, 409)

        self.register(program_id="sd", event_id=None)
        self.assertEqual(self.as_admin("DELETE", "/api/admin/fin-connect/programs/sd").status_code, 409)

    def test_admin_deletes_a_program(self):
        created = self.as_admin("POST", "/api/admin/fin-connect/programs", json=NEW_PROGRAM).json()

        response = self.as_admin("DELETE", f"/api/admin/fin-connect/programs/{created['id']}")

        self.assertEqual(response.status_code, 204)
        self.assertNotIn(created["id"], self.catalog()[0])
        self.assertIn("fin_connect.program.delete", self.audit_actions())

    # -- events --------------------------------------------------------------

    def test_admin_creates_an_event_that_students_can_register_from(self):
        response = self.as_admin("POST", "/api/admin/fin-connect/events", json=NEW_EVENT)

        self.assertEqual(response.status_code, 201)
        event_id = response.json()["id"]
        self.assertEqual(event_id, "graphic-design-seminar-accra")
        self.assertIn(event_id, self.catalog()[1])
        self.assertEqual(self.register(event_id=event_id).status_code, 201)

    def test_program_event_needs_a_real_program(self):
        self.assertEqual(self.as_admin("POST", "/api/admin/fin-connect/events", json={**NEW_EVENT, "program_id": None}).status_code, 422)
        self.assertEqual(self.as_admin("POST", "/api/admin/fin-connect/events", json={**NEW_EVENT, "program_id": "nope"}).status_code, 404)
        self.assertEqual(self.as_admin("POST", "/api/admin/fin-connect/events", json={**NEW_EVENT, "icon": "rocket"}).status_code, 422)

    def test_lab_and_partner_events_have_no_program(self):
        response = self.as_admin("POST", "/api/admin/fin-connect/events", json={**NEW_EVENT, "area": "lab"})

        self.assertEqual(response.status_code, 201)
        self.assertIsNone(response.json()["program_id"])

    def test_admin_edits_an_event(self):
        response = self.as_admin("PATCH", "/api/admin/fin-connect/events/gd-seminar", json={
            "date": "2030-02-01", "location": "UG, Legon", "program_id": "ps",
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["date"], "2030-02-01")
        self.assertEqual(response.json()["program_id"], "ps")
        self.assertEqual(response.json()["location"], "UG, Legon")

    def test_event_with_registrations_keeps_its_program(self):
        self.register()

        moved = self.as_admin("PATCH", "/api/admin/fin-connect/events/gd-seminar", json={"program_id": "ps"})
        self.assertEqual(moved.status_code, 409)
        renamed = self.as_admin("PATCH", "/api/admin/fin-connect/events/gd-seminar", json={"title": "Design Seminar"})
        self.assertEqual(renamed.status_code, 200)
        self.assertEqual(self.as_admin("DELETE", "/api/admin/fin-connect/events/gd-seminar").status_code, 409)

    def test_admin_deletes_an_event(self):
        response = self.as_admin("DELETE", "/api/admin/fin-connect/events/partner-briefing")

        self.assertEqual(response.status_code, 204)
        self.assertNotIn("partner-briefing", self.catalog()[1])
        self.assertEqual(self.as_admin("DELETE", "/api/admin/fin-connect/events/partner-briefing").status_code, 404)

    # -- who may manage --------------------------------------------------------

    def test_staff_without_programs_permission_cannot_manage(self):
        self.act_as(self.staff)

        for method, path, body in [
            ("GET", "/api/admin/fin-connect/programs", None),
            ("POST", "/api/admin/fin-connect/programs", NEW_PROGRAM),
            ("PATCH", "/api/admin/fin-connect/programs/gd", {"is_active": False}),
            ("DELETE", "/api/admin/fin-connect/programs/gd", None),
            ("GET", "/api/admin/fin-connect/events", None),
            ("POST", "/api/admin/fin-connect/events", NEW_EVENT),
            ("PATCH", "/api/admin/fin-connect/events/gd-seminar", {"is_active": False}),
            ("DELETE", "/api/admin/fin-connect/events/gd-seminar", None),
            ("GET", "/api/admin/fin-connect/registrations", None),
        ]:
            with self.subTest(method=method, path=path):
                self.assertEqual(self.client.request(method, path, json=body).status_code, 403)

    def test_program_manager_can_manage(self):
        manager = user(name="Program Manager", email="pm@example.test", staff_role="programs", staff_status="active")
        with Session(self.engine, expire_on_commit=False) as session:
            session.add(manager)
            session.commit()
        self.act_as(manager)

        self.assertEqual(self.client.post("/api/admin/fin-connect/programs", json=NEW_PROGRAM).status_code, 201)
        self.assertEqual(self.client.patch("/api/admin/fin-connect/programs/gd", json={"is_active": False}).status_code, 200)

    # -- registering -----------------------------------------------------------

    def test_registration_requires_sign_in(self):
        self.app.dependency_overrides.pop(get_current_user)

        self.assertEqual(self.register().status_code, 401)

    def test_student_registration_waits_for_approval(self):
        response = self.register()

        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body["status"], "pending")
        self.assertEqual(body["program_title"], "Graphic Design Seminar")
        self.assertEqual(body["event_id"], "gd-seminar")
        mine = self.client.get("/api/fin-connect/registrations/mine").json()
        self.assertEqual([row["id"] for row in mine], [body["id"]])

    def test_registration_can_come_from_the_program_without_an_event(self):
        response = self.register(event_id=None)

        self.assertEqual(response.status_code, 201)
        self.assertIsNone(response.json()["event_id"])

    def test_duplicate_active_registration_is_refused(self):
        self.assertEqual(self.register().status_code, 201)

        self.assertEqual(self.register().status_code, 409)

    def test_switched_off_program_or_event_refuses_registrations(self):
        self.switch("event", "gd-seminar", False)
        self.assertEqual(self.register().status_code, 409)
        self.assertEqual(self.register(event_id=None).status_code, 201)

        self.switch("program", "ps", False)
        self.assertEqual(self.register(program_id="ps", event_id=None).status_code, 409)
        self.assertEqual(self.register(program_id="ps", event_id="launchpad-finale").status_code, 409)

    def test_event_must_belong_to_the_program(self):
        self.assertEqual(self.register(event_id="launchpad-finale").status_code, 404)
        self.assertEqual(self.register(program_id="gd-seminar", event_id=None).status_code, 404)
        self.assertEqual(self.register(event_id="lab-cohort-4").status_code, 404)

    def test_registration_validates_contact_details(self):
        self.assertEqual(self.register(phone="call me").status_code, 422)
        self.assertEqual(self.register(institution="   ").status_code, 422)

    # -- approving and rejecting -------------------------------------------

    def decide(self, registration_id, decision, account=None):
        self.act_as(account or self.admin)
        response = self.client.patch(f"/api/admin/fin-connect/registrations/{registration_id}", json={"status": decision})
        self.act_as(self.student)
        return response

    def test_admin_sees_pending_registrations_with_the_applicant(self):
        self.register()
        self.act_as(self.admin)

        rows = self.client.get("/api/admin/fin-connect/registrations?status=pending").json()

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["applicant_name"], "Ama Student")
        self.assertEqual(rows[0]["applicant_email"], "student@example.test")
        self.assertEqual(rows[0]["event_title"], "Graphic Design Seminar")
        programs = {row["id"]: row for row in self.client.get("/api/admin/fin-connect/programs").json()}
        events = {row["id"]: row for row in self.client.get("/api/admin/fin-connect/events").json()}
        self.assertEqual(programs["gd"]["pending_count"], 1)
        self.assertEqual(programs["gd"]["event_count"], 1)
        self.assertEqual(events["gd-seminar"]["pending_count"], 1)

    def test_approval_notifies_the_student(self):
        registration_id = self.register().json()["id"]

        response = self.decide(registration_id, "approved")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "approved")
        self.assertEqual(response.json()["decided_by_name"], "Kofi Admin")
        with Session(self.engine) as session:
            note = session.exec(select(notification).where(notification.user_id == self.student.id)).one()
        self.assertEqual(note.target_type, "fin_connect")
        self.assertEqual(note.message, "Your registration for Graphic Design Seminar has been approved.")
        self.assertEqual(self.client.get("/api/fin-connect/registrations/mine").json()[0]["status"], "approved")

    def test_approval_emails_the_student_with_the_event_details(self):
        registration_id = self.register().json()["id"]

        with patch("Backend.api.routes.fin_connect.send_fin_connect_approved_email") as send:
            self.decide(registration_id, "approved")

        send.assert_called_once()
        email = send.call_args.kwargs
        self.assertEqual(email["to_email"], "student@example.test")
        self.assertEqual(email["student_name"], "Ama Student")
        self.assertEqual(email["title"], "Graphic Design Seminar")
        self.assertEqual(email["program_title"], "Graphic Design Seminar")
        self.assertEqual(email["event_date"], "17 January 2027")
        self.assertEqual(email["location"], "KNUST Chapter, Kumasi")
        self.assertTrue(email["link"].endswith("/#fin-connect"))
        self.assertTrue(email["idempotency_key"].startswith(f"fin-connect-approved/{registration_id}/"))

    def test_program_approval_email_has_no_event_details(self):
        registration_id = self.register(program_id="sd", event_id=None).json()["id"]

        with patch("Backend.api.routes.fin_connect.send_fin_connect_approved_email") as send:
            self.decide(registration_id, "approved")

        email = send.call_args.kwargs
        self.assertEqual(email["title"], "Software Development Bootcamp")
        self.assertIsNone(email["program_title"])
        self.assertIsNone(email["event_date"])
        self.assertIsNone(email["location"])

    def test_no_email_for_a_rejection_or_a_repeated_approval(self):
        rejected = self.register().json()["id"]
        approved = self.register(program_id="sd", event_id=None).json()["id"]

        with patch("Backend.api.routes.fin_connect.send_fin_connect_approved_email") as send:
            self.decide(rejected, "rejected")
            self.decide(approved, "approved")
            self.decide(approved, "approved")

        self.assertEqual(send.call_count, 1)

    def test_approval_is_saved_even_when_the_email_fails(self):
        registration_id = self.register().json()["id"]

        with patch("Backend.core.mailer.settings.resend_api_key", "test-key"), \
                patch("Backend.core.mailer.settings.resend_from_email", "no-reply@example.test"), \
                patch("Backend.core.mailer.resend.Emails.send", side_effect=RuntimeError("provider offline")):
            response = self.decide(registration_id, "approved")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/api/fin-connect/registrations/mine").json()[0]["status"], "approved")

    def test_rejected_student_can_register_again(self):
        registration_id = self.register().json()["id"]

        self.assertEqual(self.decide(registration_id, "rejected").status_code, 200)

        self.assertEqual(self.register().status_code, 201)
        with Session(self.engine) as session:
            note = session.exec(select(notification)).one()
        self.assertIn("not approved", note.message)

    def test_repeating_the_same_decision_sends_no_second_notification(self):
        registration_id = self.register().json()["id"]
        self.decide(registration_id, "approved")

        self.assertEqual(self.decide(registration_id, "approved").status_code, 200)

        with Session(self.engine) as session:
            self.assertEqual(len(session.exec(select(notification)).all()), 1)

    def test_reapproving_an_old_rejection_cannot_create_a_duplicate(self):
        first = self.register().json()["id"]
        self.decide(first, "rejected")
        self.register()

        self.assertEqual(self.decide(first, "approved").status_code, 409)

    def test_student_cannot_decide_registrations(self):
        registration_id = self.register().json()["id"]

        self.assertEqual(self.decide(registration_id, "approved", account=self.student).status_code, 403)

    def test_registration_is_removed_with_the_account(self):
        from Backend.core.account_deletion import purge_account
        from Database.models import fin_connect_registration

        self.register()
        with Session(self.engine) as session:
            purge_account(session, session.get(user, self.student.id))
            self.assertEqual(session.exec(select(fin_connect_registration)).all(), [])

    def test_deleting_the_admin_account_keeps_their_programs(self):
        from Backend.core.account_deletion import purge_account

        self.switch("program", "gd", False)
        with Session(self.engine) as session:
            purge_account(session, session.get(user, self.admin.id))
            # Postgres then clears updated_by (ON DELETE SET NULL); the test database does not enforce that.
            self.assertIsNotNone(session.get(fin_connect_program, "gd"))


if __name__ == "__main__":
    unittest.main()
