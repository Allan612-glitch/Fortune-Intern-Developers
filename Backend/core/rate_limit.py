from datetime import datetime, timezone
from hashlib import sha256
import logging
from collections.abc import Callable
from threading import Lock
from time import time

from fastapi import HTTPException, Request, status
from sqlalchemy import case
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlmodel import Session, select

from Backend.core.config import settings
from Database.models import rate_limit_bucket

logger = logging.getLogger(__name__)

_local_counts: dict[tuple[str, str], tuple[int, int]] = {}
_local_lock = Lock()
_LOCAL_MAX_KEYS = 50_000


def enforce_local_rate_limit(action: str, identity: str, *, limit: int, window_seconds: int) -> None:
    """Limit one account's request rate in this server's memory.

    Used on every signed-in request, where a database write each time would make the
    database the bottleneck. Each server counts separately, so the limit is approximate;
    sensitive actions still use enforce_rate_limit, which is shared by all servers.
    """
    now = time()
    window = int(now // window_seconds)
    key = (action, identity)
    with _local_lock:
        if len(_local_counts) >= _LOCAL_MAX_KEYS and key not in _local_counts:
            _local_counts.clear()
        stored_window, count = _local_counts.get(key, (window, 0))
        count = count + 1 if stored_window == window else 1
        _local_counts[key] = (window, count)
    if count > limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please try again later.",
            headers={"Retry-After": str(max(1, int((window + 1) * window_seconds - now)))},
        )


def enforce_rate_limit(
    session: Session,
    request: Request,
    action: str,
    identity: str,
    *,
    ip_limit: int,
    identity_limit: int,
    window_seconds: int,
    identity_window_seconds: int | None = None,
    on_ip_limit: Callable[[], None] | None = None,
    ip_ceiling: int | None = None,
) -> None:
    """Count this call and reject it when the address or the identity made too many.

    With on_ip_limit, a busy address gets that check (a security challenge) instead of being
    rejected, but only up to ip_ceiling calls per window.
    """
    now = datetime.now(timezone.utc)
    client_ip = request.client.host if request.client else "unknown"
    subjects = (
        ("ip", client_ip, ip_limit if on_ip_limit is None else max(ip_limit, ip_ceiling or settings.auth_ip_limit)),
        ("identity", identity.strip().lower(), identity_limit),
    )
    dialect = session.get_bind().dialect.name
    insert = {
        "postgresql": postgresql_insert,
        "sqlite": sqlite_insert,
    }.get(dialect)
    if insert is None:
        raise RuntimeError(f"Rate limiting is not supported for database dialect {dialect!r}")

    bucket_subjects: list[tuple[str, int, datetime, str]] = []
    for subject_type, subject, limit in subjects:
        subject_window_seconds = (
            window_seconds
            if subject_type == "ip" or identity_window_seconds is None
            else identity_window_seconds
        )
        window_start = datetime.fromtimestamp(
            int(now.timestamp()) // subject_window_seconds * subject_window_seconds,
            tz=timezone.utc,
        )
        digest = sha256(f"{action}\0{subject_type}\0{subject}".encode()).hexdigest()
        bucket_key = f"{action}:{digest}"
        bucket_subjects.append((subject_type, limit, window_start, bucket_key))

    existing_buckets = {
        bucket.key: bucket
        for bucket in session.exec(
            select(rate_limit_bucket).where(
                rate_limit_bucket.key.in_([item[3] for item in bucket_subjects])
            )
        ).all()
    }

    def is_limited(item: tuple[str, int, datetime, str]) -> bool:
        bucket = existing_buckets.get(item[3])
        if bucket is None:
            return False
        stored_window = bucket.window_started_at
        if stored_window.tzinfo is None:
            stored_window = stored_window.replace(tzinfo=timezone.utc)
        return stored_window >= item[2] and bucket.count > item[1]

    ip_limited = is_limited(bucket_subjects[0])
    identity_limited = is_limited(bucket_subjects[1])

    def reject(subject_type: str, subject_window_seconds: int) -> None:
        window_end = datetime.fromtimestamp(
            (int(now.timestamp()) // subject_window_seconds + 1) * subject_window_seconds,
            tz=timezone.utc,
        )
        retry_after = max(1, int((window_end - now).total_seconds()))
        logger.warning(
            "request rate limit exceeded",
            extra={
                "rate_limit_action": action,
                "source_ip": client_ip,
                "rate_limit_subject": subject_type,
                "retry_after": retry_after,
            },
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )

    if identity_limited:
        reject("identity", identity_window_seconds or window_seconds)
    if ip_limited:
        reject("ip", window_seconds)

    challenge_ip = False
    for subject_type, limit, window_start, bucket_key in bucket_subjects:
        statement = insert(rate_limit_bucket).values(
            key=bucket_key,
            window_started_at=window_start,
            count=1,
        )
        table = rate_limit_bucket.__table__
        reset_window = table.c.window_started_at < window_start
        statement = statement.on_conflict_do_update(
            index_elements=[table.c.key],
            set_={
                "window_started_at": case(
                    (reset_window, window_start),
                    else_=table.c.window_started_at,
                ),
                "count": case(
                    (reset_window, 1),
                    (table.c.count <= limit, table.c.count + 1),
                    else_=table.c.count,
                ),
            },
        ).returning(table.c.count)
        count = session.exec(statement).scalar_one()
        if subject_type == "ip" and count > ip_limit:
            challenge_ip = True
        if count > limit:
            if subject_type == "ip":
                ip_limited = True
            else:
                identity_limited = True

    session.commit()
    if identity_limited:
        reject("identity", identity_window_seconds or window_seconds)
    if ip_limited:
        reject("ip", window_seconds)
    if challenge_ip and on_ip_limit is not None:
        on_ip_limit()
