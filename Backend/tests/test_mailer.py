import unittest
from unittest.mock import patch

from Backend.core.mailer import (
    send_application_received_email,
    send_announcement_emails,
    send_certificate_available_email,
    send_fin_connect_approved_email,
)
from resend.exceptions import RateLimitError


class TestAnnouncementEmail(unittest.TestCase):
    def test_batches_announcement_content_as_text_and_safe_html(self):
        with (
            patch("Backend.core.mailer.settings.resend_api_key", "test-api-key"),
            patch("Backend.core.mailer.settings.resend_from_email", "no-reply@example.com"),
            patch("Backend.core.mailer.resend.Batch.send") as send,
        ):
            send_announcement_emails(
                to_emails=["student@example.com"],
                title="Important <update>",
                content="First line\nSecond line",
            )

        message = send.call_args.args[0][0]
        self.assertEqual(message["to"], ["student@example.com"])
        self.assertIn("Important <update>", message["text"])
        self.assertIn("First line\nSecond line", message["text"])
        self.assertIn("Important &lt;update&gt;", message["html"])
        self.assertIn("First line<br>Second line", message["html"])

    def test_splits_large_audiences_into_resend_batch_limit(self):
        recipients = [f"student-{index}@example.test" for index in range(201)]
        with (
            patch("Backend.core.mailer.settings.resend_api_key", "test-api-key"),
            patch("Backend.core.mailer.settings.resend_from_email", "no-reply@example.com"),
            patch("Backend.core.mailer.resend.Batch.send") as send,
            patch("Backend.core.mailer.time.sleep"),
        ):
            send_announcement_emails(
                to_emails=recipients,
                title="Update",
                content="Details",
            )

        self.assertEqual([len(call.args[0]) for call in send.call_args_list], [100, 100, 1])
        self.assertEqual(send.call_args_list[0].args[0][0]["to"], [recipients[0]])
        self.assertEqual(send.call_args_list[-1].args[0][0]["to"], [recipients[-1]])

    def test_retries_resend_rate_limit_errors(self):
        rate_limit_error = RateLimitError(
            message="Too many requests",
            error_type="rate_limit_exceeded",
            code=429,
            headers={"retry-after": "2"},
        )
        with (
            patch("Backend.core.mailer.settings.resend_api_key", "test-api-key"),
            patch("Backend.core.mailer.settings.resend_from_email", "no-reply@example.com"),
            patch(
                "Backend.core.mailer.resend.Batch.send",
                side_effect=[rate_limit_error, None],
            ) as send,
            patch("Backend.core.mailer.time.sleep") as sleep,
        ):
            send_announcement_emails(
                to_emails=["student@example.com"],
                title="Update",
                content="Details",
            )

        self.assertEqual(send.call_count, 2)
        sleep.assert_called_once_with(2.0)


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
