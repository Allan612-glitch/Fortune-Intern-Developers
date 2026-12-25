from datetime import datetime, timedelta, timezone

from sqlalchemy import delete
from sqlmodel import Session, or_, select

from Backend.core import storage
from Backend.core.audit import permit_retention_delete
from Database.models import (
    application,
    application_status_history,
    audit_event,
    consent_log,
    notification,
    program,
    rate_limit_bucket,
    registration_verification,
)

APPLICATION_RETENTION_YEARS = 3
CONSENT_RETENTION_YEARS = 3
RETENTION_BATCH_SIZE = 100
PROGRAM_CLOSURE_BATCH_SIZE = 500
RATE_LIMIT_BUCKET_RETENTION = timedelta(days=1)
RATE_LIMIT_BUCKET_PURGE_BATCH_SIZE = 5000
RATE_LIMIT_BUCKET_PURGE_MAX_BATCHES = 200
ABANDONED_REGISTRATION_RETENTION = timedelta(days=1)


def add_calendar_years(value: datetime, years: int) -> datetime:
    try:
        return value.replace(year=value.year + years)
    except ValueError:
        return value.replace(year=value.year + years, day=28)


def close_expired_program_cycles(
    session: Session,
    *,
    now: datetime | None = None,
    limit: int = PROGRAM_CLOSURE_BATCH_SIZE,
) -> int:
    current_time = now or datetime.now(timezone.utc)
    expired_programs = session.exec(
        select(program)
        .where(
            program.deadline <= current_time,
            program.cycle_closed_at.is_(None),
            program.status == "open",
        )
        .order_by(program.deadline)
        .limit(limit)
    ).all()
    for row in expired_programs:
        deadline = row.deadline
        if deadline is None:
            continue
        row.cycle_closed_at = (
            deadline.replace(tzinfo=timezone.utc)
            if deadline.tzinfo is None
            else deadline
        )
        row.status = "closed"
        session.add(row)
    if expired_programs:
        session.commit()
    return len(expired_programs)


def purge_expired_rate_limit_buckets(
    session: Session,
    *,
    now: datetime | None = None,
    limit: int = RATE_LIMIT_BUCKET_PURGE_BATCH_SIZE,
) -> int:
    cutoff = (now or datetime.now(timezone.utc)) - RATE_LIMIT_BUCKET_RETENTION
    purged = 0
    # Every student who signs in leaves several rows a day, so one batch is not enough.
    for _ in range(RATE_LIMIT_BUCKET_PURGE_MAX_BATCHES):
        expired_keys = session.exec(
            select(rate_limit_bucket.key)
            .where(rate_limit_bucket.window_started_at <= cutoff)
            .limit(limit)
        ).all()
        if not expired_keys:
            break
        session.execute(
            delete(rate_limit_bucket).where(rate_limit_bucket.key.in_(expired_keys))
        )
        session.commit()
        purged += len(expired_keys)
    return purged


def purge_abandoned_registrations(session: Session, *, now: datetime | None = None) -> int:
    """Remove sign-ups whose email was never verified."""
    cutoff = (now or datetime.now(timezone.utc)) - ABANDONED_REGISTRATION_RETENTION
    result = session.execute(
        delete(registration_verification).where(registration_verification.expires_at <= cutoff)
    )
    session.commit()
    return result.rowcount or 0


def purge_expired_retained_data(
    session: Session,
    *,
    now: datetime | None = None,
    limit: int = RETENTION_BATCH_SIZE,
) -> tuple[int, int]:
    current_time = now or datetime.now(timezone.utc)
    application_cutoff = add_calendar_years(
        current_time,
        -APPLICATION_RETENTION_YEARS,
    )
    expired_applications = session.exec(
        select(application)
        .outerjoin(program, application.program_id == program.id)
        .where(or_(
            program.cycle_closed_at <= application_cutoff,
            (application.program_id.is_(None)) & (application.created_at <= application_cutoff),
        ))
        .order_by(application.created_at, application.id)
        .limit(limit)
    ).all()

    for row in expired_applications:
        if row.resume_path:
            storage.delete_file(row.resume_path)
        application_id = str(row.id)
        session.execute(
            delete(application_status_history).where(
                application_status_history.application_id == row.id
            )
        )
        session.execute(
            delete(notification).where(
                notification.target_type == "application",
                notification.target_id == application_id,
            )
        )
        permit_retention_delete(session, "application", application_id)
        session.execute(
            delete(audit_event).where(
                audit_event.object_type == "application",
                audit_event.object_id == application_id,
            )
        )
        session.delete(row)
        session.commit()

    expired_consents = session.exec(
        select(consent_log.id)
        .where(consent_log.expires_at <= current_time)
        .order_by(consent_log.expires_at)
        .limit(limit)
    ).all()
    if expired_consents:
        session.execute(
            delete(consent_log).where(consent_log.id.in_(expired_consents))
        )
        session.commit()

    return len(expired_applications), len(expired_consents)
