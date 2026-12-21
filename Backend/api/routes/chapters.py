from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from Backend.api.deps import get_current_admin
from Backend.database import get_session
from Database.models import chapter_directory, user
from Database.schemas import ChapterDirectoryResponse, ChapterDirectoryUpdate

router = APIRouter(prefix="/api/chapters", tags=["chapters"])


def _response(directory: chapter_directory, *, include_contacts: bool = False) -> ChapterDirectoryResponse:
    return ChapterDirectoryResponse(
        chapters=directory.chapters,
        executives=[
            {**entry, "email": "", "phone": ""} if not include_contacts else entry
            for entry in directory.executives
        ],
        updated_at=directory.updated_at.isoformat(),
    )


@router.get("", response_model=ChapterDirectoryResponse | None)
def get_chapter_directory(session: Session = Depends(get_session)):
    directory = session.get(chapter_directory, "default")
    return _response(directory) if directory is not None else None


@router.get("/admin", response_model=ChapterDirectoryResponse | None)
def get_admin_chapter_directory(
    session: Session = Depends(get_session),
    _: user = Depends(get_current_admin),
):
    directory = session.get(chapter_directory, "default")
    return _response(directory, include_contacts=True) if directory is not None else None


@router.put("", response_model=ChapterDirectoryResponse)
def save_chapter_directory(
    payload: ChapterDirectoryUpdate,
    session: Session = Depends(get_session),
    _: user = Depends(get_current_admin),
):
    directory = session.get(chapter_directory, "default")
    conflict = HTTPException(409, "The chapter directory changed. Reload it before saving.")
    if payload.expected_version != (directory.updated_at.isoformat() if directory else None):
        raise conflict

    chapters = [chapter.model_dump() for chapter in payload.chapters]
    executives = [executive.model_dump() for executive in payload.executives]
    if directory is None:
        directory = chapter_directory(id="default", chapters=chapters, executives=executives)
        session.add(directory)
    else:
        previous = directory.updated_at
        utc_previous = previous if previous.tzinfo else previous.replace(tzinfo=timezone.utc)
        updated_at = max(datetime.now(timezone.utc), utc_previous + timedelta(microseconds=1))
        changed = session.execute(
            update(chapter_directory)
            .where(chapter_directory.id == "default", chapter_directory.updated_at == previous)
            .values(chapters=chapters, executives=executives, updated_at=updated_at)
        )
        if changed.rowcount != 1:
            raise conflict
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise conflict from error
    session.refresh(directory)
    return _response(directory, include_contacts=True)
