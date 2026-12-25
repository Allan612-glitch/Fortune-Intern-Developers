import unittest
from unittest.mock import patch

from Backend.core.mailer import (
    build_announcement_email,
    send_application_documents_email,
    send_application_received_email,
    send_email,
    send_email_batch,
    send_certificate_available_email,
    send_fin_connect_approved_email,
)
from resend.exceptions import RateLimitError, ResendError


def configured():
    return patch.multiple("Backend.core.mailer.settings", resend_api_key="test-api-key", resend_from_email="no-reply@example.com")


class TestAnnouncementEmail(unittest.TestCase):
    def test_content_is_plain_text_and_safe_html_with_unsubscribe(self):
        with configured():
            message = build_announcement_email(
                to_email="student@example.com", title="Important <update>", content="First line\nSecond line",
                preferences_url="https://site.test/app/profile", unsubscribe_url="https://api.test/unsubscribe?x=1",
            )
        self.assertEqual(message["to"], ["student@example.com"])
        self.assertIn("Important <update>", message["text"])
        self.assertIn("First line\nSecond line", message["text"])
        self.assertIn("Important &lt;update&gt;", message["html"])
        self.assertIn("First line<br>Second line", message["html"])
        self.assertEqual(message["headers"]["List-Unsubscribe"], "<https://api.test/unsubscribe?x=1>")
        self.assertEqual(message["headers"]["List-Unsubscribe-Post"], "List-Unsubscribe=One-Click")

    def test_batch_is_permissive_and_counts_rejected_addresses(self):
        with configured(), patch("Backend.core.mailer.resend.Batch.send",
                                 return_value={"data": [], "errors": [{"index": 0, "message": "bad"}]}) as send:
            self.assertEqual(send_email_batch([{}, {}], idempotency_key="batch-1"), 1)
        self.assertEqual(send.call_args.args[1], {"idempotency_key": "batch-1", "batch_validation": "permissive"})


class TestSendRetries(unittest.TestCase):
    def failure(self, code, error_type, headers=None):
        return ResendError(code=code, error_type=error_type, message="x", suggested_action="", headers=headers)

    def test_temporary_failures_are_retried_with_the_same_idempotency_key(self):
        limited = RateLimitError(message="slow down", error_type="rate_limit_exceeded", code=429, headers={"retry-after": "2"})
        outage = self.failure(500, "HttpClientError")
        with configured(), patch("Backend.core.mailer.time.sleep") as sleep, \
                patch("Backend.core.mailer.resend.Emails.send", side_effect=[limited, outage, {"id": "sent"}]) as send:
            self.assertEqual(send_email({}), {"id": "sent"})
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [2.0, 1.0])
        self.assertEqual(len({call.args[1]["idempotency_key"] for call in send.call_args_list}), 1)

    def test_quota_and_invalid_requests_are_not_retried(self):
        quota = RateLimitError(message="quota", error_type="daily_quota_exceeded", code=429)
        for error in (quota, self.failure(422, "validation_error")):
            with configured(), patch("Backend.core.mailer.resend.Emails.send", side_effect=error) as send:
                with self.assertRaises(ResendError):
                    send_email({})
            send.assert_called_once()

    def test_documents_already_accepted_by_resend_count_as_sent(self):
        with configured(), patch("Backend.core.mailer.resend.Emails.send",
                                 side_effect=self.failure(409, "invalid_idempotent_request")):
            send_application_documents_email(to_email="a@example.test", student_name="A", program_name="P",
                                             letter_pdf=b"1", assessment_pdf=b"2", delivery_id="d")


class TestApplicationReceivedEmail(unittest.TestCase):
    def test_includes_student_details_in_requested_order(self):
        with (
            patch("Backend.core.mailer.settings.resend_api_key", "test-api-key"),
            patch("Backend.core.mailer.settings.resend_from_email", "no-reply@example.com"),
            patch("Backend.core.mailer.resend.Emails.send") as send,
        ):
            send_application_received_email(
                to_email="student@example.com",
                student_name="Test Student",
                institution="Test University",
                program_of_study="Computer Science",
                year_of_study="Level 300",
                company="Test Company",
                role="Financial Advisor",
                reference="application-reference",
                submitted_at="2026-11-12",
            )

        message = send.call_args.args[0]
        summary_labels = (
            "Institution:",
            "Program:",
            "Year:",
            "Company:",
            "Role:",
            "Reference:",
            "Submission date:",
        )
        positions = [message["text"].index(label) for label in summary_labels]
        self.assertEqual(positions, sorted(positions))
        for value in (
            "Test University",
            "Computer Science",
            "Level 300",
            "Test Company",
            "Financial Advisor",
        ):
            self.assertIn(value, message["text"])
            self.assertIn(value, message["html"])


class TestCertificateAvailableEmail(unittest.TestCase):
    def test_notifies_applicant_with_dashboard_link(self):
        with (
            patch("Backend.core.mailer.settings.resend_api_key", "test-api-key"),
            patch("Backend.core.mailer.settings.resend_from_email", "no-reply@example.com"),
            patch("Backend.core.mailer.resend.Emails.send") as send,
        ):
            send_certificate_available_email(
                to_email="student@example.com",
                student_name="Test Student",
                program_name="Software Engineering",
                application_url="https://frontend.example.test/app/applications",
            )

        message = send.call_args.args[0]
        self.assertIn("certificate is now available", message["text"])
        self.assertIn("https://frontend.example.test/app/applications", message["html"])
        self.assertIn("Track Application", message["text"])


class TestFinConnectApprovedEmail(unittest.TestCase):
    def send(self, **changes):
        values = {
            "to_email": "student@example.test",
            "student_name": "Ama <Student>",
            "title": "Graphic Design Seminar",
            "program_title": "Graphic Design Seminar",
            "event_date": "17 January 2027",
            "location": "KNUST Chapter, Kumasi",
            "link": "https://example.test/#fin-connect",
            "idempotency_key": "fin-connect-approved/1/2026",
            **changes,
        }
        with (
            patch("Backend.core.mailer.settings.resend_api_key", "test-api-key"),
            patch("Backend.core.mailer.settings.resend_from_email", "no-reply@example.com"),
            patch("Backend.core.mailer.resend.Emails.send") as send,
        ):
            send_fin_connect_approved_email(**values)
        return send

    def test_says_what_was_approved_with_its_date_and_place(self):
        send = self.send()

        message, options = send.call_args.args
        self.assertEqual(message["to"], ["student@example.test"])
        self.assertEqual(message["subject"], "You're approved: Graphic Design Seminar - Fortune Intern")
        self.assertIn("your registration for Graphic Design Seminar has been approved", message["text"])
        self.assertIn("Date: 17 January 2027", message["text"])
        self.assertIn("Location: KNUST Chapter, Kumasi", message["text"])
        self.assertIn("https://example.test/#fin-connect", message["text"])
        self.assertIn("Ama &lt;Student&gt;", message["html"])
        self.assertNotIn("Ama <Student>", message["html"])
        self.assertEqual(options, {"idempotency_key": "fin-connect-approved/1/2026"})

    def test_program_registration_leaves_out_event_details(self):
        message = self.send(program_title=None, event_date=None, location=None).call_args.args[0]

        self.assertNotIn("Date:", message["text"])
        self.assertNotIn("<table", message["html"])

    def test_lab_application_says_application(self):
        message = self.send(
            title="FIN Developer Lab", program_title=None, event_date=None, location=None, kind="application",
        ).call_args.args[0]

        self.assertIn("your application for FIN Developer Lab has been approved", message["text"])
        self.assertIn("See your application in FIN CONNECT", message["html"])
        self.assertNotIn("registration", message["text"])

    def test_skips_when_email_is_not_configured(self):
        with (
            patch("Backend.core.mailer.settings.resend_api_key", ""),
            patch("Backend.core.mailer.resend.Emails.send") as send,
        ):
            send_fin_connect_approved_email(
                to_email="a@example.test", student_name="A", title="T", program_title=None,
                event_date=None, location=None, link="https://example.test", idempotency_key="k",
            )
        send.assert_not_called()

    def test_provider_failure_is_logged_not_raised(self):
        with (
            patch("Backend.core.mailer.settings.resend_api_key", "test-api-key"),
            patch("Backend.core.mailer.settings.resend_from_email", "no-reply@example.com"),
            patch("Backend.core.mailer.resend.Emails.send", side_effect=RuntimeError("offline")),
            self.assertLogs("Backend.core.mailer", level="ERROR"),
        ):
            send_fin_connect_approved_email(
                to_email="a@example.test", student_name="A", title="T", program_title=None,
                event_date=None, location=None, link="https://example.test", idempotency_key="k",
            )
