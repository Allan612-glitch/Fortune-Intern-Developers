"""Queue and deliver announcement emails.

Publishing stores the emails in the database in batches of 100. They are then sent in
short bursts: by the admin page while it is open, and by the scheduled maintenance job.
Nothing is lost or sent twice if a burst is cut off, because each batch keeps its own
state and is sent under a fixed idempotency key.
"""
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import logging
import time
from uuid import UUID, uuid4

from sqlalchemy import func, insert
from sqlmodel import Session, select

from Backend.core.config import settings
from Backend.core.mailer import (
    ANNOUNCEMENT_EMAIL_BATCH_SIZE,
    build_announcement_email,
    email_configured,
    is_quota_error,
    is_temporary_error,
    retry_wait_seconds,
    send_email_batch,
)
from Database.models import announcement, announcement_email_batch as batch, user, user_profile

logger = logging.getLogger(__name__)

LEASE = timedelta(minutes=2)
QUOTA_PAUSE = timedelta(hours=1)
MAX_ATTEMPTS = 6


def unsubscribe_token(user_id: str) -> str:
    return hmac.new(settings.jwt_secret.encode(), f"unsubscribe\0{user_id}".encode(), hashlib.sha256).hexdigest()


def unsubscribe_url(user_id: str) -> str | None:
    base = settings.site_images_base_url.rstrip("/")  # the public address of this backend
    if not base.startswith("https://"):
        return None
    return f"{base}/api/announcements/unsubscribe?user={user_id}&token={unsubscribe_token(user_id)}"


def queue_announcement_emails(session: Session, announcement_id: UUID, recipients: list[tuple[UUID, str]]) -> int:
    """Add the emails to the caller's transaction, so they are queued only if the announcement is saved."""
    now = datetime.now(timezone.utc)
    rows = []
    for start in range(0, len(recipients), ANNOUNCEMENT_EMAIL_BATCH_SIZE):
        chunk = recipients[start:start + ANNOUNCEMENT_EMAIL_BATCH_SIZE]
        rows.append({
            "id": uuid4(), "announcement_id": announcement_id, "size": len(chunk), "rejected": 0,
            "recipients": [{"id": str(user_id), "email": email} for user_id, email in chunk],
            "status": "pending", "attempts": 0, "available_at": now, "created_at": now,
        })
    if rows:
        session.flush()  # the announcement must exist before batches can refer to it
        session.execute(insert(batch), rows)
    return len(recipients)


def _claim(session: Session) -> batch | None:
    now = datetime.now(timezone.utc)
    row = session.exec(
        select(batch).where(batch.status == "pending", batch.available_at <= now)
        .order_by(batch.available_at, batch.id).limit(1).with_for_update(skip_locked=True)
    ).first()
    if row is not None:
        row.available_at = now + LEASE
        row.attempts += 1
        session.add(row)
    # Commit even when idle, so no connection is held while emails are sent.
    session.commit()
    return row


def _drop_unavailable_recipients(session: Session, row: batch) -> None:
    """Leave out students who opted out, were suspended or deleted their account after publishing.

    Only before the first attempt: a retry must repeat exactly the same request.
    """
    wanted = [UUID(recipient["id"]) for recipient in row.recipients]
    current = {str(key): email for key, email in session.exec(
        select(user.id, user.email).outerjoin(user_profile, user_profile.user_id == user.id).where(
            user.id.in_(wanted), user.is_suspended.is_(False), user.deletion_requested_at.is_(None),
            user_profile.email_notifications.is_not(False),
        )
    )}
    row.recipients = [{"id": item["id"], "email": current[item["id"]]} for item in row.recipients if item["id"] in current]
    row.size = len(row.recipients)
    session.add(row)
    session.commit()


def _finish(session: Session, row: batch, error: Exception | None, rejected: int) -> None:
    now = datetime.now(timezone.utc)
    if error is None:
        row.status, row.rejected, row.recipients = "sent", rejected, []
    elif is_quota_error(error):
        row.attempts -= 1
        row.available_at = now + QUOTA_PAUSE
        logger.error("Resend quota reached: announcement emails are paused", exc_info=error)
    elif is_temporary_error(error) and row.attempts < MAX_ATTEMPTS:
        row.available_at = now + timedelta(seconds=retry_wait_seconds(error, row.attempts))
        logger.warning("Announcement email batch %s will be retried", row.id, exc_info=error)
    else:
        row.status, row.rejected, row.recipients = "failed", row.size, []
        logger.error("Announcement email batch %s failed", row.id, exc_info=error)
    session.add(row)
    session.commit()


def announcement_totals(session: Session, announcement_id: UUID) -> dict[str, int]:
    return dict(zip(("pending", "sent", "failed"), session.exec(select(
        func.coalesce(func.sum(batch.size).filter(batch.status == "pending"), 0),
        func.coalesce(func.sum(batch.size - batch.rejected).filter(batch.status != "pending"), 0),
        func.coalesce(func.sum(batch.rejected).filter(batch.status != "pending"), 0),
    ).where(batch.announcement_id == announcement_id)).one()))


def deliver_queued_emails(
    session: Session,
    *,
    budget_seconds: float,
    on_complete: Callable[[UUID, dict[str, int]], None] | None = None,
) -> dict:
    """Send queued batches until the queue is empty, the time is used up or Resend asks us to stop."""
    started = time.monotonic()
    interval = 1 / max(settings.bulk_email_requests_per_second, 0.1)
    sent = failed = 0
    paused = None if email_configured() else "not_configured"
    contents: dict[UUID, announcement | None] = {}
    while paused is None and time.monotonic() - started < budget_seconds:
        sent_at = time.monotonic()
        row = _claim(session)
        if row is None:
            break
        if row.announcement_id not in contents:
            contents[row.announcement_id] = session.get(announcement, row.announcement_id)
            session.commit()
        notice = contents[row.announcement_id]
        if notice is None:
            session.delete(row)
            session.commit()
            continue
        if row.attempts == 1:
            _drop_unavailable_recipients(session, row)
        error, rejected = None, 0
        try:
            rejected = 0 if not row.recipients else send_email_batch([
                build_announcement_email(
                    to_email=recipient["email"], title=notice.title, content=notice.content,
                    preferences_url=f"{settings.frontend_url.rstrip('/')}/app/profile",
                    unsubscribe_url=unsubscribe_url(recipient["id"]),
                )
                for recipient in row.recipients
            ], idempotency_key=f"announcement/{row.id}/{row.size}")
        except Exception as failure:  # recorded on the batch; one bad batch must not stop the rest
            error = failure
        _finish(session, row, error, rejected)
        if row.status == "sent":
            sent += row.size - row.rejected
            failed += row.rejected
        elif row.status == "failed":
            failed += row.size
        elif is_quota_error(error):
            paused = "quota"
        else:
            time.sleep(retry_wait_seconds(error, 0))
        if row.status != "pending":
            totals = announcement_totals(session, row.announcement_id)
            if totals["pending"] == 0 and on_complete is not None:
                on_complete(row.announcement_id, totals)
            session.commit()
        time.sleep(max(0.0, interval - (time.monotonic() - sent_at)))

    pending = session.exec(select(func.coalesce(func.sum(batch.size), 0)).where(batch.status == "pending")).one()
    session.commit()
    return {"pending": pending, "sent": sent, "failed": failed, "paused": paused if pending else None}
