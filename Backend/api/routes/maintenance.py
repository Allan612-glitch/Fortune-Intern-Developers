import hmac
import logging

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlmodel import Session

from Backend.core.announcement_mail import deliver_queued_emails
from Backend.core.account_deletion import purge_expired_accounts
from Backend.core.config import settings
from Backend.core.audit import record_audit_event
from Backend.core.mailer import email_configured
from Backend.core.data_retention import (
    close_expired_program_cycles,
    purge_abandoned_registrations,
    purge_expired_rate_limit_buckets,
    purge_expired_retained_data,
)
from Backend.database import get_session

router = APIRouter(prefix="/api/maintenance", tags=["maintenance"])
logger = logging.getLogger(__name__)


# Kept short enough to finish inside one scheduled run; the next run continues.
SCHEDULED_EMAIL_SECONDS = 45


def authorize_maintenance(authorization: str | None) -> None:
    secret = settings.cron_secret
    if not secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Scheduled account cleanup is not configured",
        )
    if not authorization or not hmac.compare_digest(
        authorization.encode(),
        f"Bearer {secret}".encode(),
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid cleanup authorization",
        )


@router.get("/send-queued-emails")
def send_queued_emails(
    request: Request,
    authorization: str | None = Header(default=None),
    session: Session = Depends(get_session),
):
    """Continue sending announcement emails. Can be scheduled hourly on Vercel Pro; overlapping runs are safe."""
    authorize_maintenance(authorization)
    return _deliver_scheduled_emails(session, request)


def _deliver_scheduled_emails(session: Session, request: Request) -> dict:
    def record(announcement_id, totals):
        record_audit_event(session, request, actor_id=None, actor_type="system", action="announcement.email.dispatch",
                           object_type="announcement", object_id=str(announcement_id),
                           result="partial" if totals["failed"] and totals["sent"] else "failure" if totals["failed"] else "success",
                           context={"processed": totals["sent"], "failed": totals["failed"], "skipped": 0,
                                    "targeted": totals["sent"] + totals["failed"]})

    return deliver_queued_emails(session, budget_seconds=SCHEDULED_EMAIL_SECONDS, on_complete=record)


@router.get("/purge-deleted-accounts")
def purge_deleted_accounts(
    authorization: str | None = Header(default=None),
    session: Session = Depends(get_session),
    request: Request = None,
):
    authorize_maintenance(authorization)

    try:
        closed_programs = close_expired_program_cycles(session)
        purged = purge_expired_accounts(session)
        purged_applications, purged_consent_logs = purge_expired_retained_data(session)
        purged_rate_limit_buckets = purge_expired_rate_limit_buckets(session)
        purge_abandoned_registrations(session)
    except (BotoCoreError, ClientError, RuntimeError) as error:
        session.rollback()
        if request is not None:
            record_audit_event(session, request, actor_id=None, actor_type="system", action="system.retention",
                               object_type="system", object_id=None, result="failure",
                               context={"error_category": type(error).__name__})
            session.commit()
        logger.exception("scheduled account deletion purge failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Account cleanup could not complete",
        ) from error
    if request is not None and (closed_programs or purged or purged_applications or purged_consent_logs):
        record_audit_event(session, request, actor_id=None, actor_type="system", action="system.retention",
                           object_type="system", object_id=None,
                           context={"processed": closed_programs + purged + purged_applications + purged_consent_logs})
        session.commit()
    if request is not None and email_configured():
        # Finishes any announcement whose admin closed the page before sending ended.
        _deliver_scheduled_emails(session, request)
    return {
        "purged": purged,
        "programs_closed": closed_programs,
        "applications_purged": purged_applications,
        "consent_logs_purged": purged_consent_logs,
        "rate_limit_buckets_purged": purged_rate_limit_buckets,
    }
