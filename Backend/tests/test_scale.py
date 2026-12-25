"""Behaviour that keeps the site usable when very many students use it at once."""
import asyncio
import os
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

import httpx
from fastapi import HTTPException, Response
from fastapi.testclient import TestClient
from resend.exceptions import RateLimitError, ResendError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from Backend.core import rate_limit
from Backend.core.admission import AdmissionMiddleware
from Backend.core.announcement_mail import deliver_queued_emails, queue_announcement_emails, unsubscribe_token
from Backend.core.client_ip import forwarded_client_ip
from Backend.core.data_retention import purge_abandoned_registrations, purge_expired_rate_limit_buckets
from Backend.core.security import create_access_token, hash_one_time_secret, hash_password
from Backend.database import engine_options, get_session
from Backend.main import create_app
from Database.models import (
    announcement, announcement_email_batch, rate_limit_bucket, registration_verification, user, user_profile,
)

MAIL = {"resend_api_key": "test", "resend_from_email": "from@example.test"}


class ScaleCase(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        SQLModel.metadata.create_all(self.engine)
        rate_limit._local_counts.clear()
        self.app = create_app()

        def sessions():
            with Session(self.engine, expire_on_commit=False) as session:
                yield session

        self.app.dependency_overrides[get_session] = sessions
        self.client = TestClient(self.app, raise_server_exceptions=False)

    def tearDown(self):
        self.engine.dispose()

    def add(self, *rows):
        with Session(self.engine, expire_on_commit=False) as session:
            session.add_all(rows)
            session.commit()

    def account(self, email="student@example.test", **fields):
        row = user(name="Test Student", email=email, **fields)
        self.add(row)
        return row, {"Authorization": f"Bearer {create_access_token(row.id)}"}


class SharedNetworkTests(ScaleCase):
    def test_students_on_one_network_do_not_use_up_each_others_requests(self):
        _, first = self.account("first@example.test")
        _, second = self.account("second@example.test")
        with patch("Backend.core.rate_limit.time", return_value=1_000_000.0):
            answers = [self.client.get("/api/auth/me", headers=first).status_code for _ in range(121)]
            self.assertEqual(answers.count(200), 120)
            self.assertEqual(answers[-1], 429)
            self.assertEqual(self.client.get("/api/auth/me", headers=second).status_code, 200)

    def test_busy_network_is_challenged_instead_of_locked_out_of_login(self):
        self.account(password_hash=hash_password("correct-password"))
        body = {"email": "student@example.test", "password": "correct-password"}
        self.assertEqual(self.client.post("/api/auth/login", json=body).status_code, 200)
        # Only the shared address is over its limit, not this student.
        with patch("Backend.api.routes.auth.enforce_rate_limit",
                   side_effect=lambda *args, on_ip_limit=None, **kwargs: on_ip_limit()), \
                patch("Backend.api.routes.auth.verify_turnstile") as challenge:
            answer = self.client.post("/api/auth/login", json={**body, "captcha_token": "one-use"})
        self.assertEqual(answer.status_code, 200)
        challenge.assert_called_once()

    def test_a_security_check_does_not_allow_unlimited_calls_from_one_address(self):
        challenge = Mock()
        with Session(self.engine) as session:
            def call(number):
                rate_limit.enforce_rate_limit(
                    session, SimpleNamespace(client=SimpleNamespace(host="192.0.2.1")), "busy", f"student-{number}",
                    ip_limit=2, identity_limit=10, window_seconds=86400, on_ip_limit=challenge, ip_ceiling=4)
            for number in range(4):
                call(number)
            self.assertEqual(challenge.call_count, 2)
            for number in (4, 5):
                with self.assertRaises(HTTPException) as raised:
                    call(number)
                self.assertEqual(raised.exception.status_code, 429)
        self.assertEqual(challenge.call_count, 2)

    def test_guesses_on_one_account_from_many_addresses_need_a_security_check(self):
        self.account(password_hash=hash_password("correct-password"))
        body = {"email": "student@example.test", "password": "wrong-password"}
        def attempt(number):
            # A very long window, so the test cannot fall across two counting periods.
            with patch.dict(os.environ, {"VERCEL": "1"}), patch("Backend.core.login_risk.RISK_WINDOW_SECONDS", 10**9):
                return self.client.post("/api/auth/login", json=body, headers={
                    "x-vercel-forwarded-for": f"10.0.{number}.1", "User-Agent": f"Browser {number}"})
        self.assertEqual({attempt(number).status_code for number in range(5)}, {401})
        blocked = attempt(6)
        self.assertEqual((blocked.status_code, blocked.json()["detail"]["code"]), (403, "captcha_required"))

    def test_sign_in_and_sign_up_do_not_reveal_who_has_an_account(self):
        self.account(password_hash=hash_password("correct-password"))
        with patch("Backend.api.routes.auth.verify_password", return_value=False) as check:
            answers = [self.client.post("/api/auth/login", json={"email": email, "password": "wrong-password"})
                       for email in ("student@example.test", "nobody@example.test")]
        self.assertEqual(check.call_count, 2)
        self.assertEqual(answers[0].json(), answers[1].json())
        with patch("Backend.api.routes.auth.send_verification_email"):
            messages = {self.client.post("/api/auth/register", json={
                "name": "Someone", "email": email, "password": "long-password",
                "terms_accepted": True, "privacy_accepted": True}).json()["message"]
                for email in ("student@example.test", "nobody@example.test")}
        self.assertEqual(len(messages), 1)

    def test_answers_cannot_be_framed_or_leak_their_address(self):
        headers = self.client.get("/healthz").headers
        self.assertEqual((headers["x-frame-options"], headers["referrer-policy"]), ("DENY", "no-referrer"))

    def test_forwarded_address_is_trusted_only_on_vercel(self):
        headers = {"x-vercel-forwarded-for": "203.0.113.9, 10.0.0.1"}
        with patch.dict(os.environ, {"VERCEL": "", "VERCEL_ENV": ""}):
            self.assertIsNone(forwarded_client_ip(headers))
        with patch.dict(os.environ, {"VERCEL": "1"}):
            self.assertEqual(forwarded_client_ip(headers), "203.0.113.9")
            self.assertIsNone(forwarded_client_ip({"x-real-ip": "not an address"}))

    def test_overload_is_a_clear_temporary_error(self):
        def busy():
            raise PoolTimeoutError("pool is full")
            yield

        self.app.dependency_overrides[get_session] = busy
        with self.assertLogs("Backend.main", level="ERROR"):
            answer = self.client.get("/api/programs")
        self.assertEqual(answer.status_code, 503)
        self.assertEqual(answer.headers["Retry-After"], "3")

    def test_neon_pooler_gets_no_prepared_statements(self):
        self.assertIsNone(engine_options("postgresql+psycopg://host/db")["connect_args"]["prepare_threshold"])

    def test_extra_requests_wait_their_turn_and_then_get_a_busy_answer(self):
        async def run():
            active = peak = 0

            async def app(scope, receive, send):
                nonlocal active, peak
                active += 1
                peak = max(peak, active)
                await asyncio.sleep(0.05)
                active -= 1
                await Response("ok")(scope, receive, send)

            async def rush(wait_seconds):
                transport = httpx.ASGITransport(app=AdmissionMiddleware(app, limit=2, wait_seconds=wait_seconds))
                async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                    return [answer.status_code for answer in await asyncio.gather(*(client.get("/") for _ in range(8)))]

            self.assertEqual(await rush(5), [200] * 8)
            self.assertEqual(peak, 2)
            impatient = await rush(0.01)
            self.assertEqual((impatient.count(200), impatient.count(503)), (2, 6))

        asyncio.run(run())


class VerificationCodeTests(ScaleCase):
    def pending(self, **fields):
        row = registration_verification(**{
            "name": "New Student", "email": "new@example.test", "password_hash": "x",
            "code_hash": hash_one_time_secret("123456", "registration-code"),
            "terms_accepted_at": datetime.now(timezone.utc), "privacy_accepted_at": datetime.now(timezone.utc),
            "expires_at": datetime.now(timezone.utc) + timedelta(minutes=10),
            "created_at": datetime.now(timezone.utc) - timedelta(minutes=5), **fields,
        })
        self.add(row)

    def test_expired_code_can_be_resent(self):
        self.pending(expires_at=datetime.now(timezone.utc) - timedelta(minutes=1))
        self.assertEqual(self.client.post("/api/auth/verify-email", json={"email": "new@example.test", "code": "123456"}).status_code, 400)
        with patch("Backend.api.routes.auth.send_verification_email") as send:
            self.client.post("/api/auth/resend-verification", json={"email": "new@example.test"})
        send.assert_called_once()
        answer = self.client.post("/api/auth/verify-email", json={"email": "new@example.test", "code": send.call_args.args[1]})
        self.assertEqual(answer.status_code, 201, answer.text)

    def test_failed_send_does_not_start_the_cooldown(self):
        self.pending()
        with patch("Backend.api.routes.auth.send_verification_email", side_effect=[HTTPException(503, "down"), None]) as send:
            first = self.client.post("/api/auth/resend-verification", json={"email": "new@example.test"})
            second = self.client.post("/api/auth/resend-verification", json={"email": "new@example.test"})
        self.assertEqual((first.status_code, second.status_code, send.call_count), (503, 202, 2))

    def test_maintenance_clears_abandoned_signups_and_all_old_counters(self):
        now = datetime.now(timezone.utc)
        self.pending(expires_at=now - timedelta(days=2))
        self.add(*(rate_limit_bucket(key=str(n), window_started_at=now - timedelta(days=2), count=1) for n in range(25)))
        with Session(self.engine) as session:
            self.assertEqual(purge_abandoned_registrations(session), 1)
            self.assertEqual(purge_expired_rate_limit_buckets(session, limit=10), 25)


class AnnouncementQueueTests(ScaleCase):
    def queue(self, count):
        notice = announcement(title="Notice", content="Details")
        self.add(notice)
        with Session(self.engine) as session:
            students = [user(name="Student", email=f"s{n}@example.test") for n in range(count)]
            session.add_all(students)
            session.flush()
            queue_announcement_emails(session, notice.id, [(row.id, row.email) for row in students])
            session.commit()

    def deliver(self, outcomes, **options):
        done = []
        with patch.multiple("Backend.core.config.settings", **MAIL), \
                patch("Backend.core.announcement_mail.time.sleep"), \
                patch("Backend.core.mailer.resend.Batch.send", side_effect=outcomes) as send, \
                Session(self.engine) as session:
            result = deliver_queued_emails(session, budget_seconds=options.get("budget", 30),
                                           on_complete=lambda _, totals: done.append(totals))
        return result, send, done

    def make_due(self):
        with Session(self.engine) as session:
            for row in session.exec(select(announcement_email_batch)):
                row.available_at = datetime.now(timezone.utc) - timedelta(seconds=1)
                session.add(row)
            session.commit()

    def test_large_audience_is_sent_once_in_batches_of_100(self):
        self.queue(250)
        result, send, done = self.deliver([None, None, None])
        self.assertEqual(sorted(len(call.args[0]) for call in send.call_args_list), [50, 100, 100])
        self.assertEqual(result, {"pending": 0, "sent": 250, "failed": 0, "paused": None})
        self.assertEqual(done, [{"pending": 0, "sent": 250, "failed": 0}])
        self.assertEqual(self.deliver([])[0]["sent"], 0)
        with Session(self.engine) as session:
            self.assertTrue(all(row.recipients == [] for row in session.exec(select(announcement_email_batch))))

    def test_quota_pauses_and_keeps_every_unsent_email(self):
        self.queue(250)
        quota = RateLimitError(message="quota", error_type="monthly_quota_exceeded", code=429)
        with self.assertLogs("Backend.core.announcement_mail", level="ERROR"):
            result, send, _ = self.deliver([None, quota])
        self.assertEqual((result["paused"], result["sent"] + result["pending"], send.call_count), ("quota", 250, 2))
        self.make_due()
        self.assertEqual(self.deliver([None, None])[0]["pending"], 0)

    def test_outage_retries_the_same_batch_under_the_same_key(self):
        self.queue(1)
        outage = ResendError(code=500, error_type="HttpClientError", message="x", suggested_action="")
        with self.assertLogs("Backend.core.announcement_mail", level="WARNING"):
            result, first, _ = self.deliver([outage])
        self.assertEqual(result["pending"], 1)
        self.make_due()
        result, second, _ = self.deliver([None])
        self.assertEqual((result["sent"], result["pending"]), (1, 0))
        self.assertEqual(first.call_args.args[1], second.call_args.args[1])

    def test_one_rejected_batch_does_not_stop_the_others(self):
        self.queue(200)
        rejected = ResendError(code=422, error_type="validation_error", message="x", suggested_action="")
        with self.assertLogs("Backend.core.announcement_mail", level="ERROR"):
            result, _, done = self.deliver([rejected, None])
        self.assertEqual((result["sent"], result["failed"]), (100, 100))
        self.assertEqual(done[-1]["failed"], 100)
        with Session(self.engine) as session:
            self.assertTrue(all(row.recipients == [] for row in session.exec(select(announcement_email_batch))))

    def test_students_who_left_after_publishing_get_no_email(self):
        self.queue(4)
        with Session(self.engine) as session:
            rows = session.exec(select(user).order_by(user.email)).all()
            rows[0].is_suspended = True
            rows[1].deletion_requested_at = datetime.now(timezone.utc)
            session.add(user_profile(user_id=rows[2].id, email_notifications=False))
            session.commit()
        result, send, _ = self.deliver([None])
        self.assertEqual([message["to"] for message in send.call_args.args[0]], [["s3@example.test"]])
        self.assertEqual((result["sent"], result["pending"]), (1, 0))

    def test_a_batch_nobody_wants_any_more_is_closed_without_sending(self):
        self.queue(1)
        with Session(self.engine) as session:
            session.exec(select(user)).one().is_suspended = True
            session.commit()
        result, send, _ = self.deliver([])
        send.assert_not_called()
        self.assertEqual((result["sent"], result["failed"], result["pending"]), (0, 0, 0))

    def test_unsubscribe_link_needs_its_token_and_a_button_press(self):
        row, _ = self.account()
        path = f"/api/announcements/unsubscribe?user={row.id}&token="
        self.assertEqual(self.client.post(path + "wrong").status_code, 404)
        good = path + unsubscribe_token(str(row.id))
        self.assertEqual(self.client.get(good).status_code, 200)
        with Session(self.engine) as session:
            self.assertIsNone(session.exec(select(user_profile)).first())
        self.assertEqual(self.client.post(good).status_code, 200)
        with Session(self.engine) as session:
            self.assertFalse(session.exec(select(user_profile)).one().email_notifications)

    def test_scheduled_sending_requires_the_secret(self):
        with patch("Backend.core.config.settings.cron_secret", "s3cret"):
            self.assertEqual(self.client.get("/api/maintenance/send-queued-emails").status_code, 401)
            answer = self.client.get("/api/maintenance/send-queued-emails", headers={"Authorization": "Bearer s3cret"})
        self.assertEqual(answer.status_code, 200)
