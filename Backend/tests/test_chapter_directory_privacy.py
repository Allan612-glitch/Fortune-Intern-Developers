from datetime import datetime, timezone
import unittest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine
from Backend.api.deps import get_current_user
from Backend.api.routes import chapters
from Database.models import chapter_directory, user


class TestDirectoryPrivacy(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        SQLModel.metadata.create_all(self.engine)
        self.app = FastAPI()
        self.app.include_router(chapters.router)
        def session():
            with Session(self.engine) as s:
                yield s
        self.app.dependency_overrides[chapters.get_session] = session
        self.account = user(name="Member", email="member@example.test", is_admin=False)
        self.app.dependency_overrides[get_current_user] = lambda: self.account
        self.payload = {"chapters": [{"id": "campus", "name": "Campus", "inst": "Campus", "type": "Other Institution", "notes": "Pending establishment"}], "executives": [{"id": "one", "chapter": "campus", "name": "Named executive", "role": "Deputy Media Head", "status": "active", "email": "private@example.test", "phone": "0123456789", "resp": ["Exact documented duty"]}]}
        with Session(self.engine) as s:
            s.add(chapter_directory(id="default", chapters=self.payload["chapters"], executives=self.payload["executives"], updated_at=datetime.now(timezone.utc)))
            s.commit()
        self.client = TestClient(self.app)

    def tearDown(self):
        self.client.close()
        self.engine.dispose()

    def test_public_directory_redacts_contacts_and_preserves_roles_duties(self):
        response = self.client.get("/api/chapters")
        self.assertEqual(response.status_code, 200)
        e = response.json()["executives"][0]
        self.assertEqual((e["email"], e["phone"]), ("", ""))
        self.assertEqual(e["name"], "Named executive")
        self.assertEqual(e["role"], "Deputy Media Head")
        self.assertEqual(e["resp"], ["Exact documented duty"])
        self.assertEqual(response.json()["chapters"][0]["notes"], "Pending establishment")

    def test_members_cannot_read_admin_contacts_or_replace_directory(self):
        self.assertEqual(self.client.get("/api/chapters/admin").status_code, 403)
        self.assertEqual(self.client.put("/api/chapters", json=self.payload).status_code, 403)

    def test_admin_can_read_contacts_and_replace_without_generated_seats(self):
        self.account.is_admin = True
        response = self.client.get("/api/chapters/admin")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["executives"][0]["email"], "private@example.test")
        self.assertEqual(response.json()["executives"][0]["phone"], "0123456789")
        response = self.client.put("/api/chapters", json={**self.payload, "executives": [], "expected_version": response.json()["updated_at"]})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["executives"], [])
        self.assertEqual(len(response.json()["chapters"]), 1)
        self.assertEqual(self.client.get("/api/chapters").json()["executives"], [])

    def test_unauthenticated_admin_endpoint_is_denied(self):
        self.app.dependency_overrides.pop(get_current_user)
        self.assertEqual(self.client.get("/api/chapters/admin").status_code, 401)

    def test_rejects_stale_chapter_replacement(self):
        self.account.is_admin = True
        current = self.client.get("/api/chapters/admin").json()
        first = self.client.put("/api/chapters", json={**self.payload, "executives": [], "expected_version": current["updated_at"]})
        self.assertEqual(first.status_code, 200, first.text)
        stale = self.client.put("/api/chapters", json={**self.payload, "expected_version": current["updated_at"]})
        self.assertEqual(stale.status_code, 409, stale.text)
        self.assertEqual(self.client.get("/api/chapters/admin").json()["executives"], [])
