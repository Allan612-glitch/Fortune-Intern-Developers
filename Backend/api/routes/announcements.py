import hmac
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse
from sqlalchemy import String, func, or_
from sqlmodel import Session, select

from Backend.api.deps import get_optional_current_user
from Backend.core.announcement_mail import unsubscribe_token
from Backend.database import get_session
from Backend.core.universities import canonical_university, university_match_values
from Database.models import announcement, notification, user, user_profile
from Database.schemas import AnnouncementResponse

router = APIRouter(prefix="/api/announcements", tags=["announcements"])


def _check_unsubscribe(account_id: UUID, token: str) -> None:
    if not hmac.compare_digest(token.encode(), unsubscribe_token(str(account_id)).encode()):
        raise HTTPException(status_code=404, detail="This unsubscribe link is not valid")


@router.get("/unsubscribe", response_class=HTMLResponse)
def confirm_unsubscribe(account_id: UUID = Query(alias="user"), token: str = Query(max_length=128)):
    # Mail scanners open links, so opening the page changes nothing until the button is pressed.
    _check_unsubscribe(account_id, token)
    return """<!doctype html><html lang="en"><meta name="viewport" content="width=device-width">
<title>Email updates</title><body style="font-family:Arial,sans-serif;max-width:32rem;margin:3rem auto;padding:0 1rem">
<h1>Stop announcement emails?</h1><p>You will still see announcements when you sign in.</p>
<form method="post"><button style="padding:.75rem 1rem">Stop these emails</button></form></body></html>"""


@router.post("/unsubscribe", response_class=HTMLResponse)
def unsubscribe(
    account_id: UUID = Query(alias="user"),
    token: str = Query(max_length=128),
    session: Session = Depends(get_session),
):
    _check_unsubscribe(account_id, token)
    profile = session.exec(select(user_profile).where(user_profile.user_id == account_id)).first()
    if profile is None:
        if session.get(user, account_id) is None:
            raise HTTPException(status_code=404, detail="This unsubscribe link is not valid")
        profile = user_profile(user_id=account_id)
    profile.email_notifications = False
    session.add(profile)
    session.commit()
    return "<p>You will no longer receive announcement emails. You can turn them back on in your profile.</p>"


@router.get("", response_model=list[AnnouncementResponse])
def list_public_announcements(
    account: user | None = Depends(get_optional_current_user),
    session: Session = Depends(get_session),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    query = select(announcement)
    public = (announcement.audience == "all") & announcement.target_university.is_(None)
    if account is None:
        query = query.where(public)
    else:
        # Only the university: the full profile also carries the photo.
        university = session.exec(select(user_profile.university).where(user_profile.user_id == account.id)).first()
        # UUIDs are hyphenated in PostgreSQL and stored compactly in SQLite.
        addressed = select(notification.id).where(
            notification.user_id == account.id, notification.target_type == "announcement",
            func.replace(notification.target_id, "-", "") == func.replace(func.cast(announcement.id, String), "-", ""),
        ).exists()
        scopes = [public, addressed]
        if university:
            scopes.append((announcement.audience.in_(("university", "all"))) &
                func.lower(func.trim(announcement.target_university)).in_(university_match_values(university)))
        query = query.where(or_(*scopes))

    rows = session.exec(
        query.order_by(announcement.created_at.desc()).offset(offset).limit(limit)
    ).all()
    return [
        AnnouncementResponse(
            id=str(row.id),
            title=row.title,
            content=row.content,
            created_at=row.created_at.isoformat(),
            target_university=canonical_university(row.target_university),
            category=row.category,
        )
        for row in rows
    ]