from datetime import date
import re
from time import time
from unittest import TestCase
from unittest.mock import patch
from uuid import UUID

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from Backend.api.routes import applications, auth, chapters, finance
from Backend.core.config import settings
from Backend.core.security import create_access_token, hash_password
from Backend.core.two_factor import STEP_SECONDS, totp_code
from Backend.database import get_session
from Database.admin_records import FinanceRecord
from Database.models import user


class ReleaseBoundaryTests(TestCase):
    def setUp(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(engine.dispose)
        self.engine = engine
        password = "fixture-password-123!"
        self.password = password
        SQLModel.metadata.create_all(engine)
        with Session(engine, expire_on_commit=False) as session:
            admin = user(name="Admin fixture", email="admin-check@example.test", is_admin=True,
                         password_hash=hash_password(password))
            student = user(name="Student fixture", email="student-check@example.test")
            session.add_all([admin, student])
            session.commit()
            self.admin = admin
            self.student = student
        app = FastAPI()
        for module in (applications, auth, chapters, finance):
            app.include_router(module.router)

        def database():
            with Session(engine, expire_on_commit=False) as session:
                yield session

        app.dependency_overrides[get_session] = database
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def headers(self, account):
        token = create_access_token(account.id, account.token_version)
        return {"Authorization": f"Bearer {token}"}

    def test_admin_directory_requires_a_verified_staff_session(self):
        headers = self.headers(self.admin)
        self.assertEqual(self.client.get("/api/chapters", headers=headers).status_code, 200)
        self.assertEqual(self.client.get("/api/chapters/admin", headers=headers).status_code, 403)
        with (patch("Backend.api.routes.auth.email_configured", return_value=True),
              patch("Backend.api.routes.auth.send_email") as mail):
            sign_in = self.client.post("/api/auth/staff-session", headers=headers, json={"password": self.password})
        emailed = re.search(r"\b\d{6}\b", mail.call_args.args[0]["text"]).group()
        sign_in = self.client.post("/api/auth/staff-session/two-factor", headers=headers,
                                   json={"challenge": sign_in.json()["challenge"], "code": emailed})
        self.assertEqual(sign_in.status_code, 200, sign_in.text)
        self.assertNotIn("token", sign_in.json())
        code = totp_code(sign_in.json()["secret"], int(time()) // STEP_SECONDS)
        sign_in = self.client.post("/api/auth/staff-session/two-factor", headers=headers,
                                   json={"challenge": sign_in.json()["challenge"], "code": code})
        self.assertEqual(sign_in.status_code, 200, sign_in.text)
        headers["X-Staff-Session"] = sign_in.json()["token"]
        self.assertEqual(self.client.get("/api/chapters/admin", headers=headers).status_code, 200)
        student_headers = self.headers(self.student)
        student_headers["X-Staff-Session"] = sign_in.json()["token"]
        self.assertEqual(self.client.get("/api/chapters/admin", headers=student_headers).status_code, 403)

    def test_required_paystack_receipt_is_consumed_once(self):
        headers = self.headers(self.student)
        fields = {"personal_internship": True, "company_name": "Fixture employer",
                  "applicant_name": self.student.name, "date_of_birth": "2001-03-05"}
        with (
            patch.object(settings, "application_checkout_required", True),
            patch("Backend.api.routes.finance.verify_provider", return_value=(date(2026, 12, 21), True)),
            patch("Backend.api.routes.applications.send_application_received_email"),
        ):
            pending = self.client.post("/api/applications", headers=headers, json=fields)
            self.assertEqual(pending.status_code, 402, pending.text)
            verified = self.client.post("/api/finance/verify", headers=headers, json={"reference": "FIN-test-fixture"})
            self.assertEqual(verified.status_code, 200, verified.text)
            receipt_id = verified.json()["id"]
            created = self.client.post("/api/applications", headers=headers, json={**fields, "payment_id": receipt_id})
            self.assertEqual(created.status_code, 201, created.text)
            duplicate = self.client.post("/api/applications", headers=headers,
                                         json={**fields, "company_name": "Second fixture employer", "payment_id": receipt_id})
            self.assertEqual(duplicate.status_code, 409, duplicate.text)
        with Session(self.engine) as session:
            receipt = session.get(FinanceRecord, UUID(receipt_id))
            self.assertEqual(str(receipt.application_id), created.json()["id"])
