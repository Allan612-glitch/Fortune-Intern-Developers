import base64
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from Backend.core import rate_limit
from Backend.core.account_deletion import purge_account
from Backend.core.config import settings
from Backend.core.security import create_access_token, create_two_factor_challenge, hash_password
from Backend.core.two_factor import STEP_SECONDS, matching_step, totp_code
from Backend.database import get_session
from Backend.main import create_app
from Database.models import admin_two_factor, user

PASSWORD = "fixture-password-123!"
START = 1_800_000_000


class TotpTests(unittest.TestCase):
    def test_codes_match_the_published_rfc_6238_examples(self):
        secret = base64.b32encode(b"12345678901234567890").decode()
        for seconds, expected in ((59, "287082"), (1111111109, "081804"), (1234567890, "005924"), (20000000000, "353130")):
            self.assertEqual(totp_code(secret, seconds // STEP_SECONDS), expected)

    def test_only_nearby_unused_steps_are_accepted(self):
        secret, now = base64.b32encode(b"12345678901234567890").decode(), START // STEP_SECONDS
        with patch("Backend.core.two_factor.time", return_value=START):
            for offset, accepted in ((-2, False), (-1, True), (0, True), (1, True), (2, False)):
                self.assertEqual(matching_step(secret, totp_code(secret, now + offset), 0) is not None, accepted, offset)
            self.assertIsNone(matching_step(secret, totp_code(secret, now), now))


class AdminTwoFactorTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        SQLModel.metadata.create_all(self.engine)
        rate_limit._local_counts.clear()
        self.now = START
        clock = patch("Backend.core.two_factor.time", side_effect=lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        app = create_app()

        def sessions():
            with Session(self.engine) as session:
                yield session

        app.dependency_overrides[get_session] = sessions
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.admin = self.account("admin@example.test", is_admin=True)

    def account(self, email, **fields):
        with Session(self.engine, expire_on_commit=False) as session:
            row = user(name="Fixture", email=email, password_hash=hash_password(PASSWORD), **fields)
            session.add(row)
            session.commit()
            return row

    def headers(self, account=None):
        account = account or self.admin
        return {"Authorization": f"Bearer {create_access_token(account.id, account.token_version)}"}

    def start(self, account=None):
        answer = self.client.post("/api/auth/staff-session", headers=self.headers(account), json={"password": PASSWORD})
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()

    def finish(self, challenge, code, account=None):
        return self.client.post("/api/auth/staff-session/two-factor", headers=self.headers(account),
                                json={"challenge": challenge, "code": code})

    def code(self, secret):
        return totp_code(secret, self.now // STEP_SECONDS)

    def enroll(self):
        setup = self.start()
        done = self.finish(setup["challenge"], self.code(setup["secret"]))
        self.assertEqual(done.status_code, 200, done.text)
        return setup, done.json()

    def test_password_alone_never_opens_the_admin_workspace(self):
        setup = self.start()
        self.assertEqual(setup["two_factor"], "setup")
        self.assertNotIn("token", setup)
        headers = {**self.headers(), "X-Staff-Session": setup["challenge"]}
        self.assertEqual(self.client.get("/api/admin/staff", headers=headers).status_code, 403)
        as_login = {"Authorization": f"Bearer {setup['challenge']}"}
        self.assertEqual(self.client.get("/api/auth/me", headers=as_login).status_code, 401)

        done = self.finish(setup["challenge"], self.code(setup["secret"])).json()
        self.assertEqual(len(done["recovery_codes"]), 8)
        headers["X-Staff-Session"] = done["token"]
        self.assertEqual(self.client.get("/api/admin/staff", headers=headers).status_code, 200)

        again = self.start()
        self.assertEqual(set(again), {"two_factor", "challenge"})
        self.assertEqual(again["two_factor"], "verify")

    def test_google_sign_in_also_needs_a_code(self):
        with Session(self.engine) as session:
            session.get(user, self.admin.id).google_sub = "google-id"
            session.commit()
        with (patch.object(settings, "google_client_id", "client"),
              patch("Backend.api.routes.auth._google_access_token_claims",
                    return_value={"sub": "google-id", "email_verified": True})):
            answer = self.client.post("/api/auth/staff-session", headers=self.headers(),
                                      json={"google_access_token": "google-token"})
        self.assertEqual(answer.json()["two_factor"], "setup")
        self.assertNotIn("token", answer.json())

    def test_the_owner_named_in_settings_needs_a_code(self):
        owner = self.account("owner@example.test")
        with patch.object(settings, "admin_email", "owner@example.test"):
            self.assertEqual(self.start(owner)["two_factor"], "setup")

    def test_a_code_works_once(self):
        setup, _ = self.enroll()
        challenge = self.start()["challenge"]
        self.assertEqual(self.finish(challenge, self.code(setup["secret"])).status_code, 403)
        self.now += STEP_SECONDS
        self.assertEqual(self.finish(challenge, self.code(setup["secret"])).status_code, 200)

    def test_an_old_setup_cannot_replace_a_working_authenticator(self):
        setup, _ = self.enroll()
        self.now += STEP_SECONDS
        self.assertEqual(self.finish(setup["challenge"], self.code(setup["secret"])).status_code, 403)

    def test_guessing_is_limited(self):
        self.enroll()
        challenge = self.start()["challenge"]
        answers = [self.finish(challenge, "not-it").status_code for _ in range(9)]
        self.assertEqual(answers[0], 403)
        self.assertEqual(answers[-1], 429)

    def test_a_recovery_code_works_once_and_connects_a_new_phone(self):
        setup, done = self.enroll()
        recovery = done["recovery_codes"][0]
        challenge = self.start()["challenge"]
        new = self.finish(challenge, recovery.upper()).json()
        self.assertEqual(new["two_factor"], "setup")
        self.assertNotIn("token", new)
        self.assertEqual(self.finish(challenge, recovery).status_code, 403)

        # Leaving halfway does not switch protection off, and the old phone still works.
        self.assertEqual(self.start()["two_factor"], "verify")
        self.now += STEP_SECONDS
        self.assertEqual(self.finish(challenge, self.code(setup["secret"])).status_code, 200)

        self.assertEqual(self.finish(new["challenge"], self.code(new["secret"])).status_code, 200)
        self.now += STEP_SECONDS
        self.assertEqual(self.finish(challenge, self.code(setup["secret"])).status_code, 403)
        self.assertEqual(self.finish(challenge, self.code(new["secret"])).status_code, 200)
        self.assertEqual(self.finish(challenge, done["recovery_codes"][1]).status_code, 403)

    def test_a_challenge_belongs_to_one_account(self):
        self.enroll()
        other = self.account("other@example.test", is_admin=True)
        challenge = create_two_factor_challenge(other.id, other.token_version, "verify")
        self.assertEqual(self.finish(challenge, "123456").status_code, 403)

    def test_a_changed_server_secret_does_not_let_anyone_in(self):
        setup, _ = self.enroll()
        self.now += STEP_SECONDS
        with patch.object(settings, "jwt_secret", "another-secret-of-at-least-32-characters"):
            started = self.start()
            self.assertEqual(started["two_factor"], "verify")
            self.assertEqual(self.finish(started["challenge"], self.code(setup["secret"])).status_code, 403)

    def test_secrets_are_not_stored_in_plain_text(self):
        setup, done = self.enroll()
        with Session(self.engine) as session:
            row = session.exec(select(admin_two_factor)).one()
            self.assertNotIn(setup["secret"], row.secret)
            self.assertFalse(set(done["recovery_codes"]) & set(row.recovery_hashes))
            self.assertIsNone(row.pending_secret)

    def test_deleting_the_account_removes_its_authenticator(self):
        self.enroll()
        with Session(self.engine) as session:
            purge_account(session, session.get(user, self.admin.id))
            self.assertIsNone(session.exec(select(admin_two_factor)).first())

    def test_staff_who_are_not_administrators_sign_in_as_before(self):
        staff = self.account("staff@example.test", staff_role="support", staff_status="active")
        self.assertIn("token", self.start(staff))
        self.assertEqual(self.finish("anything", "123456", staff).status_code, 403)


if __name__ == "__main__":
    unittest.main()
