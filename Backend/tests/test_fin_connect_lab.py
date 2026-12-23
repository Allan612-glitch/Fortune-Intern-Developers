import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from Backend.api.deps import get_current_user
from Backend.database import get_session
from Backend.main import create_app
from Database.models import audit_event, fin_connect_lab_application, notification, user

APPLICATION = {
    "track": "Software Engineering",
    "phone": "+233 24 000 0000",
    "institution": "KNUST",
    "portfolio_url": "github.com/ama",
}
MINE = "/api/fin-connect/lab-applications/mine"
ADMIN = "/api/admin/fin-connect/lab-applications"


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

    def test_application_is_removed_with_the_account(self):
        from Backend.core.account_deletion import purge_account

        self.apply()
        with Session(self.engine) as session:
            purge_account(session, session.get(user, self.student.id))
            self.assertEqual(session.exec(select(fin_connect_lab_application)).all(), [])


if __name__ == "__main__":
    unittest.main()
