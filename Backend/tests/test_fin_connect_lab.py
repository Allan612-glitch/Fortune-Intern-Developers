import unittest
from datetime import date
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from Backend.api.deps import get_current_user
from Backend.database import get_session
from Backend.main import create_app
from Database.models import (
    audit_event,
    fin_connect_event,
    fin_connect_lab_application,
    fin_connect_program,
    notification,
    user,
)

APPLICATION = {
    "track": "Software Engineering",
    "phone": "+233 24 000 0000",
    "institution": "KNUST",
    "portfolio_url": "github.com/ama",
}
MINE = "/api/fin-connect/lab-applications/mine"
ADMIN = "/api/admin/fin-connect/lab-applications"
NEW_COHORT = {
    "area": "lab",
    "program_id": None,
    "icon": "code",
    "tone": "blue",
    "date": "2030-02-01",
    "title": "Lab Cohort 5",
    "location": "Remote",
    "body": "Applications for the fifth cohort.",
}


def cohort_row(event_id, **changes):
    values = {
        "id": event_id, "area": "lab", "program_id": None, "icon": "code", "tone": "blue",
        "event_date": date(2030, 1, 30), "title": "Lab Cohort 4", "location": "Remote + FIN Hub, Accra",
        "body": "Five tracks.", **changes,
    }
    return fin_connect_event(**values)


class TestFinConnectLabApplications(unittest.TestCase):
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
            session.add(fin_connect_program(id="gd", title="Graphic Design", tag="Free", lecture="Why it matters."))
            session.commit()
            session.add_all([
                cohort_row("lab-cohort-4"),
                cohort_row("old-cohort", title="Old cohort", is_active=False),
                fin_connect_event(
                    id="gd-seminar", area="programs", program_id="gd", icon="pen", tone="orange",
                    event_date=date(2030, 1, 17), title="Graphic Design Seminar", location="KNUST", body="Seminar.",
                ),
            ])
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

    def apply(self, **changes):
        return self.client.post("/api/fin-connect/lab-applications", json={**APPLICATION, **changes})

    def decide(self, application_id, status, account=None):
        self.act_as(account or self.admin)
        response = self.client.patch(f"{ADMIN}/{application_id}", json={"status": status})
        self.act_as(self.student)
        return response

    # -- applying --------------------------------------------------------------

    def test_applying_requires_sign_in(self):
        self.app.dependency_overrides.pop(get_current_user)

        self.assertEqual(self.apply().status_code, 401)
        self.assertEqual(self.client.get(MINE).status_code, 401)

    def test_application_waits_for_approval(self):
        response = self.apply(note="  I build React apps.  ")

        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body["status"], "pending")
        self.assertEqual(body["track"], "Software Engineering")
        self.assertEqual(body["portfolio_url"], "https://github.com/ama")
        self.assertEqual(body["note"], "I build React apps.")
        self.assertEqual([row["id"] for row in self.client.get(MINE).json()], [body["id"]])

    def test_portfolio_link_is_optional(self):
        response = self.apply(portfolio_url="  ")

        self.assertEqual(response.status_code, 201)
        self.assertIsNone(response.json()["portfolio_url"])

    def test_rejects_bad_input(self):
        for changes in [
            {"track": "Research"},
            {"phone": "call me"},
            {"phone": "123"},
            {"institution": "   "},
            {"portfolio_url": "javascript:alert(1)"},
            {"portfolio_url": "not a link"},
        ]:
            with self.subTest(changes=changes):
                self.assertEqual(self.apply(**changes).status_code, 422)

    def test_one_active_application_per_student(self):
        self.assertEqual(self.apply().status_code, 201)

        response = self.apply(track="Data Analytics")

        self.assertEqual(response.status_code, 409)

    # -- deciding --------------------------------------------------------------

    def test_staff_without_programs_permission_cannot_see_or_decide(self):
        application_id = self.apply().json()["id"]

        self.act_as(self.staff)
        self.assertEqual(self.client.get(ADMIN).status_code, 403)
        self.assertEqual(self.decide(application_id, "approved", account=self.staff).status_code, 403)
        self.assertEqual(self.decide(application_id, "approved", account=self.student).status_code, 403)

    def test_admin_sees_the_applicant(self):
        self.apply()
        self.act_as(self.admin)

        rows = self.client.get(ADMIN, params={"status": "pending"}).json()

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["applicant_name"], "Ama Student")
        self.assertEqual(rows[0]["applicant_email"], "student@example.test")

    def test_approval_notifies_emails_and_audits(self):
        application_id = self.apply().json()["id"]

        with patch("Backend.api.routes.fin_connect.send_fin_connect_approved_email") as send:
            response = self.decide(application_id, "approved")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "approved")
        self.assertEqual(response.json()["decided_by_name"], "Kofi Admin")
        self.assertEqual(self.client.get(MINE).json()[0]["status"], "approved")
        with Session(self.engine) as session:
            note = session.exec(select(notification)).one()
            actions = [row.action for row in session.exec(select(audit_event)).all()]
        self.assertEqual(note.message, "Your application to join the FIN Developer Lab has been approved.")
        self.assertEqual(note.target_type, "fin_connect")
        self.assertIn("fin_connect.lab_application.decide", actions)
        email = send.call_args.kwargs
        self.assertEqual(email["to_email"], "student@example.test")
        self.assertEqual(email["title"], "FIN Developer Lab")
        self.assertEqual(email["kind"], "application")
        self.assertTrue(email["idempotency_key"].startswith(f"fin-connect-lab-approved/{application_id}/"))

    def test_rejection_notifies_without_email_and_student_may_apply_again(self):
        application_id = self.apply().json()["id"]

        with patch("Backend.api.routes.fin_connect.send_fin_connect_approved_email") as send:
            self.assertEqual(self.decide(application_id, "rejected").status_code, 200)
            self.decide(application_id, "rejected")

        send.assert_not_called()
        with Session(self.engine) as session:
            note = session.exec(select(notification)).one()
        self.assertIn("not approved", note.message)
        self.assertEqual(self.apply().status_code, 201)

    def test_reapproving_an_old_rejection_cannot_create_a_duplicate(self):
        first = self.apply().json()["id"]
        self.decide(first, "rejected")
        self.apply()

        self.assertEqual(self.decide(first, "approved").status_code, 409)

    def test_unknown_application(self):
        response = self.decide("00000000-0000-0000-0000-000000000000", "approved")

        self.assertEqual(response.status_code, 404)

    # -- cohorts ---------------------------------------------------------------

    def test_admin_can_create_a_lab_cohort_that_students_see(self):
        self.act_as(self.admin)
        response = self.client.post("/api/admin/fin-connect/events", json=NEW_COHORT)
        self.act_as(self.student)

        self.assertEqual(response.status_code, 201)
        cohort_id = response.json()["id"]
        events = self.client.get("/api/fin-connect/catalog").json()["events"]
        self.assertIn(cohort_id, [row["id"] for row in events if row["area"] == "lab"])
        self.assertEqual(self.apply(event_id=cohort_id).status_code, 201)

    def test_application_records_its_cohort(self):
        body = self.apply(event_id="lab-cohort-4").json()

        self.assertEqual(body["event_id"], "lab-cohort-4")
        self.assertEqual(body["event_title"], "Lab Cohort 4")
        self.assertEqual(self.client.get(MINE).json()[0]["event_title"], "Lab Cohort 4")

    def test_general_application_has_no_cohort(self):
        body = self.apply().json()

        self.assertIsNone(body["event_id"])
        self.assertIsNone(body["event_title"])

    def test_student_may_apply_to_each_cohort_once(self):
        self.assertEqual(self.apply().status_code, 201)
        self.assertEqual(self.apply(event_id="lab-cohort-4").status_code, 201)

        self.assertEqual(self.apply(event_id="lab-cohort-4", track="UI/UX").status_code, 409)

    def test_cannot_apply_to_a_closed_unknown_or_program_event(self):
        self.assertEqual(self.apply(event_id="old-cohort").status_code, 409)
        self.assertEqual(self.apply(event_id="no-such-cohort").status_code, 404)
        self.assertEqual(self.apply(event_id="gd-seminar").status_code, 404)

    def test_admin_filters_by_cohort(self):
        general = self.apply().json()["id"]
        cohort = self.apply(event_id="lab-cohort-4").json()["id"]
        self.act_as(self.admin)

        self.assertEqual([row["id"] for row in self.client.get(ADMIN, params={"cohort": "lab-cohort-4"}).json()], [cohort])
        self.assertEqual([row["id"] for row in self.client.get(ADMIN, params={"cohort": "general"}).json()], [general])

    def test_cohort_approval_names_the_cohort(self):
        application_id = self.apply(event_id="lab-cohort-4").json()["id"]

        with patch("Backend.api.routes.fin_connect.send_fin_connect_approved_email") as send:
            self.decide(application_id, "approved")

        with Session(self.engine) as session:
            note = session.exec(select(notification)).one()
        self.assertEqual(note.message, "Your application to join the FIN Developer Lab (Lab Cohort 4) has been approved.")
        email = send.call_args.kwargs
        self.assertEqual(email["title"], "Lab Cohort 4")
        self.assertEqual(email["program_title"], "FIN Developer Lab")
        self.assertEqual(email["event_date"], "30 January 2030")
        self.assertEqual(email["location"], "Remote + FIN Hub, Accra")

    def test_cohort_with_applications_is_counted_and_protected(self):
        self.apply(event_id="lab-cohort-4")
        self.act_as(self.admin)

        cohort = next(row for row in self.client.get("/api/admin/fin-connect/events").json() if row["id"] == "lab-cohort-4")
        self.assertEqual(cohort["pending_count"], 1)
        self.assertEqual(cohort["registration_count"], 1)
        self.assertEqual(self.client.delete("/api/admin/fin-connect/events/lab-cohort-4").status_code, 409)
        moved = self.client.patch("/api/admin/fin-connect/events/lab-cohort-4", json={"area": "partners"})
        self.assertEqual(moved.status_code, 409)
        self.assertEqual(self.client.patch("/api/admin/fin-connect/events/lab-cohort-4", json={"is_active": False}).status_code, 200)

    def test_application_is_removed_with_the_account(self):
        from Backend.core.account_deletion import purge_account

        self.apply()
        with Session(self.engine) as session:
            purge_account(session, session.get(user, self.student.id))
            self.assertEqual(session.exec(select(fin_connect_lab_application)).all(), [])


if __name__ == "__main__":
    unittest.main()
