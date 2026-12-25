"""Email delivery through Resend."""
from collections.abc import Callable
from html import escape
import logging
import time
from uuid import uuid4

import resend
from resend.exceptions import ResendError

from Backend.core.config import settings

logger = logging.getLogger(__name__)

ANNOUNCEMENT_EMAIL_BATCH_SIZE = 100
SEND_ATTEMPTS = 3
MAX_RETRY_WAIT_SECONDS = 5.0
QUOTA_ERROR_TYPES = {"daily_quota_exceeded", "monthly_quota_exceeded"}

# The SDK waits 30 seconds by default, longer than a visitor will.
resend.default_http_client = resend.RequestsClient(timeout=10)


def email_configured() -> bool:
    return bool(settings.resend_api_key and settings.resend_from_email)


def _status_code(error: ResendError) -> int:
    try:
        return int(error.code)
    except (TypeError, ValueError):
        return 0


def is_quota_error(error: Exception) -> bool:
    """True when the Resend plan's daily or monthly allowance is used up."""
    return isinstance(error, ResendError) and error.error_type in QUOTA_ERROR_TYPES


def is_temporary_error(error: Exception) -> bool:
    """True for rate limits, Resend outages and connection problems, which are worth retrying."""
    return isinstance(error, ResendError) and not is_quota_error(error) and (
        _status_code(error) == 429 or _status_code(error) >= 500
        or error.error_type == "concurrent_idempotent_requests"
    )


def retry_wait_seconds(error: Exception, attempt: int) -> float:
    headers = getattr(error, "headers", None) or {}
    requested = next((value for name, value in headers.items() if name.lower() == "retry-after"), None)
    try:
        delay = float(requested) if requested is not None else 0.0
    except ValueError:
        delay = 0.0
    return min(MAX_RETRY_WAIT_SECONDS, max(delay, 0.5 * (2**attempt)))


def _with_retries(send: Callable):
    for attempt in range(SEND_ATTEMPTS):
        try:
            return send()
        except ResendError as error:
            if attempt == SEND_ATTEMPTS - 1 or not is_temporary_error(error):
                raise
            time.sleep(retry_wait_seconds(error, attempt))


def send_email(message: resend.Emails.SendParams, *, idempotency_key: str | None = None):
    """Send one email, retrying temporary failures.

    Every attempt carries the same idempotency key, so a retry after a lost reply
    cannot deliver the message twice.
    """
    resend.api_key = settings.resend_api_key
    options = {"idempotency_key": idempotency_key or str(uuid4())}
    return _with_retries(lambda: resend.Emails.send(message, options))


def build_announcement_email(
    *, to_email: str, title: str, content: str, preferences_url: str, unsubscribe_url: str | None = None,
) -> resend.Emails.SendParams:
    message: resend.Emails.SendParams = {
        "from": settings.resend_from_email,
        "to": [to_email],
        "subject": "New announcement from Fortune Intern Network",
        "text": (
            f"{title}\n\n{content}\n\nFortune Intern Network\n\n"
            f"To stop these emails, turn off Email updates in your profile: {preferences_url}"
        ),
        "html": (
            "<h1>New announcement</h1>"
            f"<h2>{escape(title)}</h2>"
            f"<p>{escape(content).replace(chr(10), '<br>')}</p>"
            "<p>Fortune Intern Network</p>"
            f'<p style="font-size:12px">To stop these emails, turn off <a href="{escape(preferences_url, quote=True)}">'
            "Email updates in your profile</a>.</p>"
        ),
    }
    if unsubscribe_url:
        # Gmail and Yahoo require one-click unsubscribe from anyone sending in bulk.
        message["headers"] = {
            "List-Unsubscribe": f"<{unsubscribe_url}>",
            "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
        }
    return message


def send_email_batch(messages: list[resend.Emails.SendParams], *, idempotency_key: str) -> int:
    """Send up to 100 emails in one request and return how many Resend rejected.

    Makes one attempt: the announcement queue decides when to retry. "permissive" stops
    one bad address from blocking the other 99.
    """
    resend.api_key = settings.resend_api_key
    result = resend.Batch.send(messages, {
        "idempotency_key": idempotency_key, "batch_validation": "permissive",
    })
    return len(result.get("errors") or []) if isinstance(result, dict) else 0


def send_application_received_email(
        *,
        to_email: str,
        student_name: str,
        institution: str,
        program_of_study: str,
        year_of_study: str,
        company: str,
        role: str,
        reference: str,
        submitted_at: str,
) -> None:
        if not all((settings.resend_api_key, settings.resend_from_email)):
                logger.warning("Skipping application receipt email: RESEND_API_KEY/RESEND_FROM_EMAIL not configured")
                return

        values = {
                "student_name": escape(student_name),
                "institution": escape(institution),
                "program_of_study": escape(program_of_study),
                "year_of_study": escape(year_of_study),
                "company": escape(company),
                "role": escape(role),
                "reference": escape(reference),
                "submitted_at": escape(submitted_at),
        }
        text = (
                f"Dear {student_name},\n\n"
                "Thank you for applying to the Fortune Intern Programme.\n\n"
                "Application Summary\n"
                f"Institution: {institution}\n"
                f"Program: {program_of_study}\n"
                f"Year: {year_of_study}\n"
                f"Company: {company}\n"
                f"Role: {role}\n"
                f"Reference: {reference}\n"
                f"Submission date: {submitted_at}\n\n"
                "Questions? Contact fortuneintern.gh@gmail.com or 0257038948.\n\n"
                "Best regards,\nThe Fortune Intern Team"
        )
        html = f"""<!doctype html>
<html lang="en">
    <body style="margin:0;padding:24px;background:#f4f5f8;font-family:Arial,sans-serif;color:#1a1f3a">
        <main style="max-width:600px;margin:0 auto;padding:32px;background:#fff;border:1px solid #e1e4eb;border-radius:12px">
            <h1 style="margin:0 0 24px;color:#2d3561;font-size:24px">Fortune Intern</h1>
            <p>Dear {values['student_name']},</p>
            <p>Thank you for applying to the Fortune Intern Programme. We have received your application.</p>
            <h2 style="margin:28px 0 12px;font-size:18px">Application Summary</h2>
            <table style="width:100%;border-collapse:collapse">
                <tr><td style="padding:8px 0;font-weight:bold">Institution</td><td style="padding:8px 0">{values['institution']}</td></tr>
                <tr><td style="padding:8px 0;font-weight:bold">Program</td><td style="padding:8px 0">{values['program_of_study']}</td></tr>
                <tr><td style="padding:8px 0;font-weight:bold">Year</td><td style="padding:8px 0">{values['year_of_study']}</td></tr>
                <tr><td style="padding:8px 0;font-weight:bold">Company</td><td style="padding:8px 0">{values['company']}</td></tr>
                <tr><td style="padding:8px 0;font-weight:bold">Role</td><td style="padding:8px 0">{values['role']}</td></tr>
                <tr><td style="padding:8px 0;font-weight:bold">Reference</td><td style="padding:8px 0">{values['reference']}</td></tr>
                <tr><td style="padding:8px 0;font-weight:bold">Submission date</td><td style="padding:8px 0">{values['submitted_at']}</td></tr>
            </table>
            <p style="margin-top:28px">Questions? Contact fortuneintern.gh@gmail.com or 0257038948.</p>
            <p>Best regards,<br>The Fortune Intern Team</p>
        </main>
    </body>
</html>"""

        try:
                send_email({
                        "from": settings.resend_from_email,
                        "to": [to_email],
                        "subject": "Application Received - Fortune Intern",
                        "text": text,
                        "html": html,
                }, idempotency_key=f"application-received/{reference}")
        except Exception:
                logger.exception("Failed to send application receipt email to %s", to_email)


def send_application_documents_email(
    *,
    to_email: str,
    student_name: str,
    program_name: str,
    letter_pdf: bytes,
    assessment_pdf: bytes,
    delivery_id: str,
) -> None:
    if not all((settings.resend_api_key, settings.resend_from_email)):
        raise RuntimeError(
            "RESEND_API_KEY and RESEND_FROM_EMAIL must be configured to send application documents"
        )

    try:
        send_email({
            "from": settings.resend_from_email,
            "to": [to_email],
            "subject": f"Your Fortune Intern Network application documents — {program_name}",
            "text": (
                f"Hi {student_name},\n\n"
                f"Congratulations! Your application for {program_name} has been accepted by the "
                "Fortune Intern Network team. Attached are your internship recommendation letter "
                "and a blank assessment form for your host supervisor to complete at the end of "
                "your attachment.\n\n"
                "Best of luck!\nFortune Intern Network"
            ),
            "attachments": [
                {
                    "filename": "FIN_Recommendation_Letter.pdf",
                    "content": list(letter_pdf),
                    "content_type": "application/pdf",
                },
                {
                    "filename": "FIN_Assessment_Form.pdf",
                    "content": list(assessment_pdf),
                    "content_type": "application/pdf",
                },
            ],
        }, idempotency_key=f"application-documents/{delivery_id}")
    except Exception as error:
        if isinstance(error, ResendError) and error.error_type == "invalid_idempotent_request":
            # Resend already accepted this delivery. A retry rebuilds the PDFs with a new
            # timestamp, which Resend reports as a changed request instead of sending twice.
            return
        logger.exception("Failed to send application documents email to %s", to_email)
        raise RuntimeError("Unable to send application documents email") from error


def send_certificate_available_email(
    *,
    to_email: str,
    student_name: str,
    program_name: str,
    application_url: str,
) -> None:
    if not all((settings.resend_api_key, settings.resend_from_email)):
        raise RuntimeError(
            "RESEND_API_KEY and RESEND_FROM_EMAIL must be configured to notify applicants"
        )

    safe_name = escape(student_name)
    safe_program = escape(program_name)
    safe_url = escape(application_url, quote=True)
    try:
        send_email({
            "from": settings.resend_from_email,
            "to": [to_email],
            "subject": "Your Fortune Intern Network certificate is ready",
            "text": (
                f"Hi {student_name},\n\n"
                f"Your supervisor assessment for {program_name} has been reviewed and your "
                "completion certificate is now available. Sign in and open My Applications, "
                "then Track Application to download it.\n\n"
                f"Open your dashboard: {application_url}\n\n"
                "Fortune Intern Network"
            ),
            "html": (
                "<p>Hi " + safe_name + ",</p>"
                "<p>Your supervisor assessment for <strong>" + safe_program + "</strong> "
                "has been reviewed and your completion certificate is now available.</p>"
                "<p>Sign in and open <strong>My Applications</strong>, then "
                "<strong>Track Application</strong> to download it.</p>"
                f'<p><a href="{safe_url}">Open your dashboard</a></p>'
                "<p>Fortune Intern Network</p>"
            ),
        })
    except Exception as error:
        logger.exception("Failed to notify applicant about certificate availability")
        raise RuntimeError("Unable to send certificate availability email") from error


def send_contact_message(
    *,
    to_email: str,
    name: str,
    email: str,
    message: str,
) -> None:
    if not all((settings.resend_api_key, settings.resend_from_email)):
        raise RuntimeError(
            "RESEND_API_KEY and RESEND_FROM_EMAIL must be configured to deliver contact messages"
        )

    try:
        send_email({
            "from": settings.resend_from_email,
            "to": [to_email],
            "reply_to": email,
            "subject": "New contact form enquiry",
            "text": f"Name: {name}\nEmail: {email}\n\n{message}",
            "html": (
                "<h2>New contact form enquiry</h2>"
                f"<p><strong>Name:</strong> {escape(name)}</p>"
                f"<p><strong>Email:</strong> {escape(email)}</p>"
                f"<p>{escape(message).replace(chr(10), '<br>')}</p>"
            ),
        })
    except Exception as error:
        logger.exception("Failed to deliver contact form submission")
        raise RuntimeError("Unable to send contact form message") from error


def send_fin_connect_approved_email(
    *,
    to_email: str,
    student_name: str,
    title: str,
    program_title: str | None,
    event_date: str | None,
    location: str | None,
    link: str,
    idempotency_key: str,
    kind: str = "registration",
) -> None:
    """Tells a student their FIN CONNECT registration (or Lab application) was approved. Failures are only logged."""
    if not all((settings.resend_api_key, settings.resend_from_email)):
        logger.warning("Skipping FIN CONNECT approval email: RESEND_API_KEY/RESEND_FROM_EMAIL not configured")
        return

    details = [
        (label, value)
        for label, value in (("Program", program_title), ("Date", event_date), ("Location", location))
        if value
    ]
    text = (
        f"Dear {student_name},\n\n"
        f"Good news: your {kind} for {title} has been approved by the Fortune Intern Network team.\n\n"
        + "".join(f"{label}: {value}\n" for label, value in details)
        + (f"\n" if details else "")
        + f"See your {kind} in FIN CONNECT: {link}\n\n"
        "Questions? Contact fortuneintern.gh@gmail.com or 0257038948.\n\n"
        "Best regards,\nThe Fortune Intern Team"
    )
    rows = "".join(
        f'<tr><td style="padding:8px 0;font-weight:bold">{escape(label)}</td>'
        f'<td style="padding:8px 0">{escape(value)}</td></tr>'
        for label, value in details
    )
    html = f"""<!doctype html>
<html lang="en">
    <body style="margin:0;padding:24px;background:#f4f5f8;font-family:Arial,sans-serif;color:#1a1f3a">
        <main style="max-width:600px;margin:0 auto;padding:32px;background:#fff;border:1px solid #e1e4eb;border-radius:12px">
            <h1 style="margin:0 0 24px;color:#2d3561;font-size:24px">Fortune Intern</h1>
            <p>Dear {escape(student_name)},</p>
            <p>Good news: your {escape(kind)} for <strong>{escape(title)}</strong> has been approved by the Fortune Intern Network team.</p>
            {f'<table style="width:100%;border-collapse:collapse">{rows}</table>' if rows else ""}
            <p style="margin-top:28px"><a href="{escape(link, quote=True)}">See your {escape(kind)} in FIN CONNECT</a></p>
            <p>Questions? Contact fortuneintern.gh@gmail.com or 0257038948.</p>
            <p>Best regards,<br>The Fortune Intern Team</p>
        </main>
    </body>
</html>"""

    try:
        send_email({
            "from": settings.resend_from_email,
            "to": [to_email],
            "subject": f"You're approved: {title} - Fortune Intern",
            "text": text,
            "html": html,
        }, idempotency_key=idempotency_key)
    except Exception:
        logger.exception("Failed to send FIN CONNECT approval email")
