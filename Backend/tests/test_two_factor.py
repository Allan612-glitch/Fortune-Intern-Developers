import base64
import re
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from Backend.core import rate_limit
from Backend.core.account_deletion import purge_account
from Backend.core.config import settings
from Backend.core.security import create_access_token, create_staff_session, create_two_factor_challenge, hash_password
from Backend.core.two_factor import STEP_SECONDS, matching_step, totp_code
from Backend.database import get_session
from Backend.main import create_app
from Database.models import admin_two_factor, audit_event, rate_limit_bucket, user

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
        mail = patch("Backend.api.routes.auth.send_email")
        self.mail = mail.start()
        self.addCleanup(mail.stop)
        configured = patch("Backend.api.routes.auth.email_configured", return_value=True)
        configured.start()
        self.addCleanup(configured.stop)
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

    def last_mail(self):
        return self.mail.call_args.args[0]

    def emailed_code(self):
        return re.search(r"\b\d{6}\b", self.last_mail()["text"]).group()

    def start_setup(self, account=None):
        first = self.start(account)
        self.assertEqual(set(first), {"two_factor", "challenge"})
        self.assertEqual(first["two_factor"], "email")
        answer = self.finish(first["challenge"], self.emailed_code(), account)
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()

    def fail_codes(self, count):
        with Session(self.engine) as session:
            session.add_all(audit_event(actor_id=self.admin.id, action="auth.two_factor", object_type="security",
                                        object_id=str(self.admin.id), result="failure") for _ in range(count))
            session.commit()

    def enroll(self):
        setup = self.start_setup()
        done = self.finish(setup["challenge"], self.code(setup["secret"]))
        self.assertEqual(done.status_code, 200, done.text)
        return setup, done.json()

    def test_password_alone_never_opens_the_admin_workspace(self):
        setup = self.start_setup()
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
        self.assertEqual(set(answer.json()), {"two_factor", "challenge"})

    def test_the_owner_named_in_settings_needs_a_code(self):
        owner = self.account("owner@example.test")
        with patch.object(settings, "admin_email", "owner@example.test"):
            self.assertEqual(self.start(owner)["two_factor"], "email")

    def test_the_password_alone_cannot_connect_a_phone(self):
        first = self.start()
        self.assertEqual(self.last_mail()["to"], ["admin@example.test"])
        right = self.emailed_code()
        wrong = f"{(int(right) + 1) % 1_000_000:06d}"
        refused = self.finish(first["challenge"], wrong)
        self.assertEqual(refused.status_code, 403)
        self.assertNotIn("secret", refused.text)
        with Session(self.engine) as session:
            self.assertIsNone(session.exec(select(admin_two_factor)).first())

    def test_an_emailed_code_cannot_replace_a_working_authenticator(self):
        first = self.start()
        code = self.emailed_code()
        setup = self.finish(first["challenge"], code).json()
        self.assertEqual(self.finish(setup["challenge"], self.code(setup["secret"])).status_code, 200)
        self.assertEqual(self.finish(first["challenge"], code).status_code, 403)

    def test_setup_waits_when_the_email_cannot_be_sent(self):
        self.mail.side_effect = RuntimeError("mail is down")
        answer = self.client.post("/api/auth/staff-session", headers=self.headers(), json={"password": PASSWORD})
        self.assertEqual(answer.status_code, 503)

    def test_wrong_codes_are_limited_per_day_but_recovery_codes_still_work(self):
        setup, done = self.enroll()
        self.now += STEP_SECONDS
        challenge = self.start()["challenge"]
        self.fail_codes(9)
        self.assertEqual(self.finish(challenge, "not-it").status_code, 403)
        self.assertIn("too many wrong", self.last_mail()["text"])
        self.assertEqual(self.finish(challenge, self.code(setup["secret"])).status_code, 429)
        self.assertEqual(self.finish(challenge, done["recovery_codes"][0]).status_code, 200)

    def test_emailed_codes_share_the_daily_limit(self):
        challenge = self.start()["challenge"]
        self.fail_codes(10)
        self.assertEqual(self.finish(challenge, self.emailed_code()).status_code, 429)

    def test_the_admin_is_told_about_new_phones_and_recovery_codes(self):
        _, done = self.enroll()
        self.assertIn("authenticator app was connected", self.last_mail()["text"])
        self.mail.side_effect = RuntimeError("mail is down")
        self.assertEqual(self.finish(self.start()["challenge"], done["recovery_codes"][0]).status_code, 200)
        self.assertIn("recovery code was used", self.last_mail()["text"])

    def test_a_staff_session_stops_working_when_its_owner_becomes_an_admin(self):
        staff = self.account("staff@example.test", staff_role="support", staff_status="active")
        headers = {**self.headers(staff), "X-Staff-Session": self.start(staff)["token"]}
        self.assertEqual(self.client.get("/api/admin/support", headers=headers).status_code, 200)
        with Session(self.engine) as session:
            session.get(user, staff.id).is_admin = True
            session.commit()
        self.assertEqual(self.client.get("/api/admin/support", headers=headers).status_code, 403)
        headers["X-Staff-Session"] = create_staff_session(staff.id, 0, two_factor=True)
        self.assertEqual(self.client.get("/api/admin/support", headers=headers).status_code, 200)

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

        with Session(self.engine) as session:
            session.execute(delete(rate_limit_bucket))  # A later quarter of an hour.
            session.commit()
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
