import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi import HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from Backend.api.routes.auth import (
    REFRESH_COOKIE_NAME,
    refresh_access_token,
)
from Backend.core.config import settings
from Backend.core.security import (
    create_access_token,
    create_refresh_token,
    get_user_id_from_refresh_token,
    get_user_id_from_token,
)
from Backend.database import get_session
from Backend.main import create_app
from Database.models import user
from Database.schemas import LoginRequest


class TestRefreshTokenValidation(unittest.TestCase):
    def test_remember_me_defaults_to_disabled(self):
        credentials = LoginRequest(
            email="person@example.test",
            password="secure-password",
        )
        self.assertFalse(credentials.remember_me)

    def test_refresh_and_access_tokens_cannot_be_used_interchangeably(self):
        account_id = uuid4()
        refresh_token = create_refresh_token(account_id, token_version=4)
        access_token = create_access_token(account_id, token_version=4)

        self.assertEqual(
            get_user_id_from_refresh_token(refresh_token),
            (account_id, 4, False),
        )
        remembered_token = create_refresh_token(
            account_id,
            token_version=4,
            remember_me=True,
        )
        self.assertEqual(
            get_user_id_from_refresh_token(remembered_token),
            (account_id, 4, True),
        )
        with self.assertRaises(HTTPException) as raised:
            get_user_id_from_refresh_token(access_token)
        self.assertEqual(raised.exception.status_code, 401)

        with self.assertRaises(HTTPException) as raised:
            get_user_id_from_token(
                HTTPAuthorizationCredentials(
                    scheme="Bearer",
                    credentials=refresh_token,
                )
            )
        self.assertEqual(raised.exception.status_code, 401)


class TestRefreshEndpoint(unittest.TestCase):
    def test_refresh_response_sets_cookie_and_allows_credentialed_cors(self):
        account = SimpleNamespace(
            id=uuid4(),
            token_version=3,
            is_suspended=False,
            deletion_requested_at=None,
        )
        session = Mock()
        session.get.return_value = account
        app = create_app()
        app.dependency_overrides[get_session] = lambda: session

        with (
            patch(
                "Backend.api.routes.auth.get_user_id_from_refresh_token",
                return_value=(account.id, account.token_version, True),
            ),
            patch("Backend.api.routes.auth.enforce_local_rate_limit"),
            patch(
                "Backend.api.routes.auth.create_access_token",
                return_value="new-access-token",
            ),
            patch(
                "Backend.api.routes.auth.create_refresh_token",
                return_value="new-refresh-token",
            ),
            TestClient(app) as client,
        ):
            client.cookies.set(REFRESH_COOKIE_NAME, "current-refresh-token", path="/api/auth")
            response = client.post(
                "/api/auth/refresh",
                headers={"Origin": settings.cors_origins[0]},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["access_token"], "new-access-token")
        self.assertTrue(response.json()["remember_me"])
        self.assertIn(f"{REFRESH_COOKIE_NAME}=new-refresh-token", response.headers["set-cookie"])
        self.assertIn("Max-Age=2592000", response.headers["set-cookie"])
        self.assertEqual(
            response.headers["access-control-allow-credentials"],
            "true",
        )

    def test_refresh_issues_new_access_token_and_http_only_cookie(self):
        account = SimpleNamespace(
            id=uuid4(),
            token_version=3,
            is_suspended=False,
            deletion_requested_at=None,
        )
        request = SimpleNamespace(
            cookies={REFRESH_COOKIE_NAME: "current-refresh-token"},
            client=SimpleNamespace(host="192.0.2.10"),
        )
        session = Mock()
        session.get.return_value = account
        response = Response()

        with (
            patch(
                "Backend.api.routes.auth.get_user_id_from_refresh_token",
                return_value=(account.id, account.token_version, False),
            ),
            patch("Backend.api.routes.auth.enforce_local_rate_limit"),
            patch(
                "Backend.api.routes.auth.create_access_token",
                return_value="new-access-token",
            ),
            patch(
                "Backend.api.routes.auth.create_refresh_token",
                return_value="new-refresh-token",
            ),
        ):
            result = refresh_access_token(request, response, session)

        self.assertEqual(result.access_token, "new-access-token")
        self.assertEqual(result.token_type, "bearer")
        cookie = response.headers["set-cookie"]
        self.assertIn(f"{REFRESH_COOKIE_NAME}=new-refresh-token", cookie)
        self.assertIn("HttpOnly", cookie)
        self.assertIn("Path=/api/auth", cookie)
        self.assertNotIn("Max-Age=", cookie)

    def sessions(self):
        """An app with one real account, and a client for each of its devices."""
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(engine.dispose)
        SQLModel.metadata.create_all(engine)
        with Session(engine, expire_on_commit=False) as session:
            account = user(name="Student", email="student@example.test")
            session.add(account)
            session.commit()
        app = create_app()

        def database():
            with Session(engine, expire_on_commit=False) as session:
                yield session

        app.dependency_overrides[get_session] = database
        return account, lambda: TestClient(app)

    def test_logout_cancels_copied_tokens_on_every_device(self):
        account, device = self.sessions()
        copied = {"Authorization": f"Bearer {create_access_token(account.id)}"}
        phone, laptop = device(), device()
        for client in (phone, laptop):
            client.cookies.set(REFRESH_COOKIE_NAME, create_refresh_token(account.id), path="/api/auth")
        self.assertEqual(laptop.get("/api/auth/me", headers=copied).status_code, 200)
        self.assertEqual(phone.post("/api/auth/logout").status_code, 204)
        self.assertEqual(laptop.get("/api/auth/me", headers=copied).status_code, 401)
        self.assertEqual(laptop.post("/api/auth/refresh").status_code, 401)

    def test_logout_works_without_the_cookie_and_ignores_cancelled_tokens(self):
        account, device = self.sessions()
        old = {"Authorization": f"Bearer {create_access_token(account.id)}"}
        client = device()
        self.assertEqual(client.post("/api/auth/logout", headers=old).status_code, 204)
        current = {"Authorization": f"Bearer {create_access_token(account.id, 1)}"}
        self.assertEqual(client.post("/api/auth/logout", headers=old).status_code, 204)
        self.assertEqual(client.post("/api/auth/logout").status_code, 204)
        self.assertEqual(client.get("/api/auth/me", headers=current).status_code, 200)

    def test_other_websites_cannot_use_the_sign_in_cookie(self):
        account, device = self.sessions()
        client = device()
        client.cookies.set(REFRESH_COOKIE_NAME, create_refresh_token(account.id), path="/api/auth")
        with patch.object(settings, "environment", "production"):
            cookie = client.post("/api/auth/refresh").headers["set-cookie"]
        for part in ("HttpOnly", "Secure", "SameSite=strict", "Path=/api/auth"):
            self.assertIn(part, cookie)

    def test_logout_clears_refresh_cookie(self):
        with TestClient(create_app()) as client:
            client.cookies.set(REFRESH_COOKIE_NAME, "refresh-token", path="/api/auth")
            result = client.post("/api/auth/logout")

        self.assertEqual(result.status_code, 204)
        self.assertIn(f"{REFRESH_COOKIE_NAME}=", result.headers["set-cookie"])
        self.assertIn("Max-Age=0", result.headers["set-cookie"])


if __name__ == "__main__":
    unittest.main()
