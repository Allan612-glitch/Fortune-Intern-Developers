"""FIN Connect programs, events, registrations and Developer Lab applications.

Admins create, edit, delete and switch programs and events on or off. Signed-in
visitors register for a switched-on program, or apply to join the Developer Lab;
each registration or application waits for an admin to approve or reject it.
"""

from datetime import date as Day, datetime, timezone
from typing import Annotated, ClassVar, Literal
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, func, select

from Backend.api.deps import get_current_user, workspace_programs
from Backend.core.audit import record_audit_event
from Backend.core.config import settings
from Backend.core.fin_connect import EventArea, EventIcon, EventTone, LabTrack, slug_for
from Backend.core.mailer import send_fin_connect_approved_email
from Backend.database import get_session
from Database.models import (
    fin_connect_event,
    fin_connect_lab_application,
    fin_connect_program,
    fin_connect_registration,
    notification,
    user,
)

router = APIRouter(tags=["fin connect"])

RegistrationStatus = Literal["pending", "approved", "rejected"]
ACTIVE_STATUSES = ("pending", "approved")
DUPLICATE_DETAIL = "You already have a registration for this that is pending or approved"
DUPLICATE_FOR_STUDENT = "This student already has another pending or approved registration for this"
MAX_LIST_ITEMS = 20

ListItem = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]


# ---------------------------------------------------------------------------
# Programs and events: what admins send
# ---------------------------------------------------------------------------

class _Fields(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    # Fields an update may set to null.
    nullable_fields: ClassVar[frozenset[str]] = frozenset()

    @field_validator("jobs", "people", check_fields=False)
    @classmethod
    def drop_blank_lines(cls, value: list[str] | None) -> list[str] | None:
        return None if value is None else [item for item in value if item]

    @model_validator(mode="after")
    def no_null_fields(self):
        # On an update every field is optional, but one that is sent cannot be null.
        for name in self.model_fields_set:
            if getattr(self, name) is None and name not in self.nullable_fields:
                raise ValueError(f"{name} cannot be empty")
        return self


class ProgramCreate(_Fields):
    title: str = Field(min_length=2, max_length=200)
    tag: str = Field(min_length=2, max_length=120)
    lecture: str = Field(min_length=1, max_length=5000)
    jobs: list[ListItem] = Field(default_factory=list, max_length=MAX_LIST_ITEMS)
    people: list[ListItem] = Field(default_factory=list, max_length=MAX_LIST_ITEMS)
    demand: str = Field(default="", max_length=2000)
    is_active: bool = True


class ProgramUpdate(_Fields):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    tag: str | None = Field(default=None, min_length=2, max_length=120)
    lecture: str | None = Field(default=None, min_length=1, max_length=5000)
    jobs: list[ListItem] | None = Field(default=None, max_length=MAX_LIST_ITEMS)
    people: list[ListItem] | None = Field(default=None, max_length=MAX_LIST_ITEMS)
    demand: str | None = Field(default=None, max_length=2000)
    is_active: bool | None = None


class EventCreate(_Fields):
    # Lab and partner events have no program; the admin form sends null for them.
    nullable_fields: ClassVar[frozenset[str]] = frozenset({"program_id"})
    area: EventArea
    program_id: str | None = Field(default=None, max_length=64)
    icon: EventIcon
    tone: EventTone
    date: Day
    title: str = Field(min_length=2, max_length=200)
    location: str = Field(min_length=2, max_length=200)
    body: str = Field(min_length=1, max_length=2000)
    is_active: bool = True


class EventUpdate(_Fields):
    nullable_fields: ClassVar[frozenset[str]] = frozenset({"program_id"})
    area: EventArea | None = None
    program_id: str | None = Field(default=None, max_length=64)
    icon: EventIcon | None = None
    tone: EventTone | None = None
    date: Day | None = None
    title: str | None = Field(default=None, min_length=2, max_length=200)
    location: str | None = Field(default=None, min_length=2, max_length=200)
    body: str | None = Field(default=None, min_length=1, max_length=2000)
    is_active: bool | None = None


# ---------------------------------------------------------------------------
# Programs and events: what visitors and admins read
# ---------------------------------------------------------------------------

class PublicProgram(BaseModel):
    id: str
    title: str
    tag: str
    lecture: str
    jobs: list[str]
    people: list[str]
    demand: str


class PublicEvent(BaseModel):
    id: str
    area: str
    program_id: str | None
    icon: str
    tone: str
    date: Day
    title: str
    location: str
    body: str


class Catalog(BaseModel):
    programs: list[PublicProgram]
    events: list[PublicEvent]


class AdminProgram(PublicProgram):
    is_active: bool
    event_count: int
    pending_count: int
    registration_count: int
    updated_at: datetime | None


class AdminEvent(PublicEvent):
    # The event's own switch.
    is_active: bool
    # False when the event is on but its program is off, so visitors still cannot see it.
    visible: bool
    pending_count: int
    registration_count: int
    updated_at: datetime | None


# ---------------------------------------------------------------------------
# Registrations
# ---------------------------------------------------------------------------

class _ContactFields(BaseModel):
    """Phone and institution, asked by both the registration and the Lab application forms."""
    phone: str = Field(min_length=7, max_length=32)
    institution: str = Field(min_length=2, max_length=200)
    note: str | None = Field(default=None, max_length=1000)

    @field_validator("phone", "institution")
    @classmethod
    def required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field is required")
        return value

    @field_validator("phone")
    @classmethod
    def phone_characters(cls, value: str) -> str:
        if not all(char.isdigit() or char in " +-()" for char in value) or sum(char.isdigit() for char in value) < 7:
            raise ValueError("Enter a valid phone number")
        return value

    @field_validator("note")
    @classmethod
    def optional_note(cls, value: str | None) -> str | None:
        value = (value or "").strip()
        return value or None


class RegistrationCreate(_ContactFields):
    program_id: str = Field(min_length=1, max_length=64)
    event_id: str | None = Field(default=None, max_length=64)
    chapter_city: str | None = Field(default=None, max_length=200)

    @field_validator("chapter_city", "event_id")
    @classmethod
    def optional_text(cls, value: str | None) -> str | None:
        value = (value or "").strip()
        return value or None


class RegistrationDecision(BaseModel):
    status: Literal["approved", "rejected"]


class RegistrationResponse(BaseModel):
    id: str
    program_id: str
    program_title: str
    event_id: str | None
    event_title: str | None
    phone: str
    institution: str
    chapter_city: str | None
    note: str | None
    status: RegistrationStatus
    created_at: datetime
    decided_at: datetime | None
    applicant_name: str | None = None
    applicant_email: str | None = None
    decided_by_name: str | None = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _event_visible(event: fin_connect_event, programs: dict[str, fin_connect_program]) -> bool:
    if not event.is_active:
        return False
    if event.program_id is None:
        return True
    program = programs.get(event.program_id)
    return program is not None and program.is_active


def _public_program(row: fin_connect_program) -> PublicProgram:
    return PublicProgram(
        id=row.id, title=row.title, tag=row.tag, lecture=row.lecture,
        jobs=list(row.jobs or []), people=list(row.people or []), demand=row.demand,
    )


def _public_event(row: fin_connect_event) -> PublicEvent:
    return PublicEvent(
        id=row.id, area=row.area, program_id=row.program_id, icon=row.icon, tone=row.tone,
        date=row.event_date, title=row.title, location=row.location, body=row.body,
    )


def _programs(session: Session) -> list[fin_connect_program]:
    return list(session.exec(
        select(fin_connect_program).order_by(fin_connect_program.sort_order, fin_connect_program.created_at)
    ).all())


def _events(session: Session) -> list[fin_connect_event]:
    return list(session.exec(
        select(fin_connect_event).order_by(fin_connect_event.event_date, fin_connect_event.title)
    ).all())


def _titles(session: Session, rows: list[fin_connect_registration]) -> tuple[dict[str, str], dict[str, str]]:
    program_ids = {row.program_id for row in rows}
    event_ids = {row.event_id for row in rows if row.event_id}
    programs = dict(session.exec(
        select(fin_connect_program.id, fin_connect_program.title).where(fin_connect_program.id.in_(program_ids))
    ).all()) if program_ids else {}
    events = dict(session.exec(
        select(fin_connect_event.id, fin_connect_event.title).where(fin_connect_event.id.in_(event_ids))
    ).all()) if event_ids else {}
    return programs, events


def _response(
    row: fin_connect_registration,
    titles: tuple[dict[str, str], dict[str, str]],
    applicant: user | None = None,
    decider: user | None = None,
) -> RegistrationResponse:
    programs, events = titles
    return RegistrationResponse(
        id=str(row.id),
        program_id=row.program_id,
        program_title=programs.get(row.program_id, row.program_id),
        event_id=row.event_id or None,
        event_title=events.get(row.event_id, row.event_id) if row.event_id else None,
        phone=row.phone,
        institution=row.institution,
        chapter_city=row.chapter_city,
        note=row.note,
        status=row.status,
        created_at=_aware(row.created_at),
        decided_at=_aware(row.decided_at),
        applicant_name=applicant.name if applicant else None,
        applicant_email=applicant.email if applicant else None,
        decided_by_name=decider.name if decider else None,
    )


def _registration_counts(session: Session, column, *, pending_only: bool) -> dict[str, int]:
    query = select(column, func.count()).group_by(column)
    if pending_only:
        query = query.where(fin_connect_registration.status == "pending")
    return dict(session.exec(query).all())


def _has_registrations(session: Session, column, value: str) -> bool:
    return session.exec(select(fin_connect_registration.id).where(column == value)).first() is not None


def _event_has_signups(session: Session, event_id: str) -> bool:
    """True when students registered for the event, or applied to it as a Lab cohort."""
    return _has_registrations(session, fin_connect_registration.event_id, event_id) or session.exec(
        select(fin_connect_lab_application.id).where(fin_connect_lab_application.event_id == event_id)
    ).first() is not None


def _lab_counts(session: Session, *, pending_only: bool) -> dict[str, int]:
    query = select(fin_connect_lab_application.event_id, func.count()).group_by(fin_connect_lab_application.event_id)
    if pending_only:
        query = query.where(fin_connect_lab_application.status == "pending")
    return dict(session.exec(query).all())


def _audit(session: Session, request: Request, staff: user, action: str, kind: str, item_id: str, changes: dict):
    record_audit_event(
        session,
        request,
        actor_id=staff.id,
        action=action,
        object_type=f"fin_connect_{kind}",
        object_id=item_id,
        changes=changes,
    )


def _apply(row, sent: dict) -> dict:
    """Copies the sent fields onto the row and returns what changed."""
    changes = {}
    for name, value in sent.items():
        if getattr(row, name) != value:
            changes[name] = (getattr(row, name), value)
            setattr(row, name, value)
    return changes


def _commit_new(session: Session) -> None:
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(status_code=409, detail="Something with this name was just added. Try again.") from error


# ---------------------------------------------------------------------------
# Visitors
# ---------------------------------------------------------------------------

@router.get("/api/fin-connect/catalog", response_model=Catalog)
def public_catalog(session: Session = Depends(get_session)):
    """The switched-on programs and events. Public: it holds no personal data."""
    programs = _programs(session)
    by_id = {row.id: row for row in programs}
    return Catalog(
        programs=[_public_program(row) for row in programs if row.is_active],
        events=[_public_event(row) for row in _events(session) if _event_visible(row, by_id)],
    )


@router.post(
    "/api/fin-connect/registrations",
    response_model=RegistrationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_registration(
    payload: RegistrationCreate,
    session: Session = Depends(get_session),
    account: user = Depends(get_current_user),
):
    program = session.get(fin_connect_program, payload.program_id)
    if program is None:
        raise HTTPException(status_code=404, detail="Program not found")
    if not program.is_active:
        raise HTTPException(status_code=409, detail="Registration for this program is closed")
    if payload.event_id is not None:
        event = session.get(fin_connect_event, payload.event_id)
        if event is None or event.program_id != program.id:
            raise HTTPException(status_code=404, detail="Event not found for this program")
        if not event.is_active:
            raise HTTPException(status_code=409, detail="Registration for this event is closed")

    event_id = payload.event_id or ""
    existing = session.exec(
        select(fin_connect_registration.id).where(
            fin_connect_registration.user_id == account.id,
            fin_connect_registration.program_id == program.id,
            fin_connect_registration.event_id == event_id,
            fin_connect_registration.status.in_(ACTIVE_STATUSES),
        )
    ).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail=DUPLICATE_DETAIL)

    row = fin_connect_registration(
        user_id=account.id,
        program_id=program.id,
        event_id=event_id,
        phone=payload.phone,
        institution=payload.institution,
        chapter_city=payload.chapter_city,
        note=payload.note,
    )
    session.add(row)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(status_code=409, detail=DUPLICATE_DETAIL) from error
    session.refresh(row)
    return _response(row, _titles(session, [row]))


@router.get("/api/fin-connect/registrations/mine", response_model=list[RegistrationResponse])
def list_my_registrations(
    session: Session = Depends(get_session),
    account: user = Depends(get_current_user),
):
    rows = list(session.exec(
        select(fin_connect_registration)
        .where(fin_connect_registration.user_id == account.id)
        .order_by(fin_connect_registration.created_at.desc())
    ).all())
    titles = _titles(session, rows)
    return [_response(row, titles) for row in rows]


# ---------------------------------------------------------------------------
# Staff with the programs permission: programs
# ---------------------------------------------------------------------------

def _admin_programs(session: Session) -> list[AdminProgram]:
    pending = _registration_counts(session, fin_connect_registration.program_id, pending_only=True)
    total = _registration_counts(session, fin_connect_registration.program_id, pending_only=False)
    event_counts = dict(session.exec(
        select(fin_connect_event.program_id, func.count())
        .where(fin_connect_event.program_id.is_not(None))
        .group_by(fin_connect_event.program_id)
    ).all())
    return [
        AdminProgram(
            **_public_program(row).model_dump(),
            is_active=row.is_active,
            event_count=event_counts.get(row.id, 0),
            pending_count=pending.get(row.id, 0),
            registration_count=total.get(row.id, 0),
            updated_at=_aware(row.updated_at),
        )
        for row in _programs(session)
    ]


def _admin_program(session: Session, program_id: str) -> AdminProgram:
    return next(entry for entry in _admin_programs(session) if entry.id == program_id)


@router.get("/api/admin/fin-connect/programs", response_model=list[AdminProgram])
def admin_list_programs(
    session: Session = Depends(get_session),
    _: user = Depends(workspace_programs),
):
    return _admin_programs(session)


@router.post("/api/admin/fin-connect/programs", response_model=AdminProgram, status_code=status.HTTP_201_CREATED)
def admin_create_program(
    payload: ProgramCreate,
    request: Request,
    session: Session = Depends(get_session),
    staff: user = Depends(workspace_programs),
):
    last = session.exec(select(func.max(fin_connect_program.sort_order))).one()
    row = fin_connect_program(
        id=slug_for(payload.title, set(session.exec(select(fin_connect_program.id)).all())),
        **payload.model_dump(),
        sort_order=(last or 0) + 1,
        updated_by=staff.id,
    )
    session.add(row)
    _audit(session, request, staff, "fin_connect.program.create", "program", row.id,
           {"title": (None, row.title), "is_active": (None, row.is_active)})
    _commit_new(session)
    return _admin_program(session, row.id)


@router.patch("/api/admin/fin-connect/programs/{program_id}", response_model=AdminProgram)
def admin_update_program(
    program_id: str,
    payload: ProgramUpdate,
    request: Request,
    session: Session = Depends(get_session),
    staff: user = Depends(workspace_programs),
):
    row = session.get(fin_connect_program, program_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Program not found")
    changes = _apply(row, payload.model_dump(exclude_unset=True))
    if changes:
        row.updated_by = staff.id
        row.updated_at = datetime.now(timezone.utc)
        session.add(row)
        _audit(session, request, staff, "fin_connect.program.update", "program", row.id, changes)
        session.commit()
    return _admin_program(session, row.id)


@router.delete("/api/admin/fin-connect/programs/{program_id}", status_code=status.HTTP_204_NO_CONTENT)
def admin_delete_program(
    program_id: str,
    request: Request,
    session: Session = Depends(get_session),
    staff: user = Depends(workspace_programs),
):
    row = session.get(fin_connect_program, program_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Program not found")
    if session.exec(select(fin_connect_event.id).where(fin_connect_event.program_id == program_id)).first():
        raise HTTPException(status_code=409, detail="This program still has events. Delete its events first, or switch the program off.")
    if _has_registrations(session, fin_connect_registration.program_id, program_id):
        raise HTTPException(status_code=409, detail="Students have registered for this program, so it cannot be deleted. Switch it off instead.")
    _audit(session, request, staff, "fin_connect.program.delete", "program", row.id, {"title": (row.title, None)})
    session.delete(row)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Staff with the programs permission: events
# ---------------------------------------------------------------------------

def _admin_events(session: Session) -> list[AdminEvent]:
    programs = {row.id: row for row in _programs(session)}
    pending = _registration_counts(session, fin_connect_registration.event_id, pending_only=True)
    total = _registration_counts(session, fin_connect_registration.event_id, pending_only=False)
    # Lab cohorts count their applications instead.
    lab_pending = _lab_counts(session, pending_only=True)
    lab_total = _lab_counts(session, pending_only=False)
    return [
        AdminEvent(
            **_public_event(row).model_dump(),
            is_active=row.is_active,
            visible=_event_visible(row, programs),
            pending_count=pending.get(row.id, 0) + lab_pending.get(row.id, 0),
            registration_count=total.get(row.id, 0) + lab_total.get(row.id, 0),
            updated_at=_aware(row.updated_at),
        )
        for row in _events(session)
    ]


def _admin_event(session: Session, event_id: str) -> AdminEvent:
    return next(entry for entry in _admin_events(session) if entry.id == event_id)


def _event_program(session: Session, area: str, program_id: str | None) -> str | None:
    """Program events must name a program; Lab and partner events have none."""
    if area != "programs":
        return None
    if not program_id:
        raise HTTPException(status_code=422, detail="Choose the program this event registers for")
    if session.get(fin_connect_program, program_id) is None:
        raise HTTPException(status_code=404, detail="Program not found")
    return program_id


@router.get("/api/admin/fin-connect/events", response_model=list[AdminEvent])
def admin_list_events(
    session: Session = Depends(get_session),
    _: user = Depends(workspace_programs),
):
    return _admin_events(session)


@router.post("/api/admin/fin-connect/events", response_model=AdminEvent, status_code=status.HTTP_201_CREATED)
def admin_create_event(
    payload: EventCreate,
    request: Request,
    session: Session = Depends(get_session),
    staff: user = Depends(workspace_programs),
):
    fields = payload.model_dump()
    fields["program_id"] = _event_program(session, payload.area, payload.program_id)
    fields["event_date"] = fields.pop("date")
    row = fin_connect_event(
        id=slug_for(payload.title, set(session.exec(select(fin_connect_event.id)).all())),
        **fields,
        updated_by=staff.id,
    )
    session.add(row)
    _audit(session, request, staff, "fin_connect.event.create", "event", row.id,
           {"title": (None, row.title), "is_active": (None, row.is_active)})
    _commit_new(session)
    return _admin_event(session, row.id)


@router.patch("/api/admin/fin-connect/events/{event_id}", response_model=AdminEvent)
def admin_update_event(
    event_id: str,
    payload: EventUpdate,
    request: Request,
    session: Session = Depends(get_session),
    staff: user = Depends(workspace_programs),
):
    row = session.get(fin_connect_event, event_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Event not found")
    sent = payload.model_dump(exclude_unset=True)
    if "date" in sent:
        sent["event_date"] = sent.pop("date")
    if "area" in sent or "program_id" in sent:
        area = sent.get("area", row.area)
        sent["program_id"] = _event_program(session, area, sent.get("program_id", row.program_id))
        moved = (area, sent["program_id"]) != (row.area, row.program_id)
        if moved and _event_has_signups(session, event_id):
            raise HTTPException(
                status_code=409,
                detail="Students have registered or applied for this event, so where it shows cannot change. Create a new event instead.",
            )
    changes = _apply(row, sent)
    if changes:
        row.updated_by = staff.id
        row.updated_at = datetime.now(timezone.utc)
        session.add(row)
        _audit(session, request, staff, "fin_connect.event.update", "event", row.id, changes)
        session.commit()
    return _admin_event(session, row.id)


@router.delete("/api/admin/fin-connect/events/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def admin_delete_event(
    event_id: str,
    request: Request,
    session: Session = Depends(get_session),
    staff: user = Depends(workspace_programs),
):
    row = session.get(fin_connect_event, event_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Event not found")
    if _event_has_signups(session, event_id):
        raise HTTPException(status_code=409, detail="Students have registered or applied for this event, so it cannot be deleted. Switch it off instead.")
    _audit(session, request, staff, "fin_connect.event.delete", "event", row.id, {"title": (row.title, None)})
    session.delete(row)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Staff with the programs permission: registrations
# ---------------------------------------------------------------------------

@router.get("/api/admin/fin-connect/registrations", response_model=list[RegistrationResponse])
def admin_list_registrations(
    status_filter: RegistrationStatus | None = Query(default=None, alias="status"),
    program_id: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=50, ge=1, le=101),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
    _: user = Depends(workspace_programs),
):
    query = select(fin_connect_registration)
    if status_filter:
        query = query.where(fin_connect_registration.status == status_filter)
    if program_id:
        query = query.where(fin_connect_registration.program_id == program_id)
    rows = list(session.exec(
        query.order_by(fin_connect_registration.created_at.desc()).offset(offset).limit(limit)
    ).all())
    people_ids = {row.user_id for row in rows} | {row.decided_by for row in rows if row.decided_by}
    people = {
        person.id: person
        for person in session.exec(select(user).where(user.id.in_(people_ids))).all()
    } if people_ids else {}
    titles = _titles(session, rows)
    return [
        _response(row, titles, people.get(row.user_id), people.get(row.decided_by) if row.decided_by else None)
        for row in rows
    ]


@router.patch("/api/admin/fin-connect/registrations/{registration_id}", response_model=RegistrationResponse)
def admin_decide_registration(
    registration_id: UUID,
    payload: RegistrationDecision,
    request: Request,
    background_tasks: BackgroundTasks,
    session: Session = Depends(get_session),
    staff: user = Depends(workspace_programs),
):
    row = session.get(fin_connect_registration, registration_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Registration not found")
    applicant = session.get(user, row.user_id)
    titles = _titles(session, [row])
    if row.status == payload.status:
        decider = session.get(user, row.decided_by) if row.decided_by else None
        return _response(row, titles, applicant, decider)

    if payload.status in ACTIVE_STATUSES and row.status not in ACTIVE_STATUSES:
        other = session.exec(
            select(fin_connect_registration.id).where(
                fin_connect_registration.id != row.id,
                fin_connect_registration.user_id == row.user_id,
                fin_connect_registration.program_id == row.program_id,
                fin_connect_registration.event_id == row.event_id,
                fin_connect_registration.status.in_(ACTIVE_STATUSES),
            )
        ).first()
        if other is not None:
            raise HTTPException(status_code=409, detail=DUPLICATE_FOR_STUDENT)

    before = row.status
    now = datetime.now(timezone.utc)
    row.status = payload.status
    row.decided_by = staff.id
    row.decided_at = now
    row.updated_at = now
    session.add(row)
    summary = _response(row, titles)
    title = summary.event_title or summary.program_title
    message = (
        f"Your registration for {title} has been approved."
        if payload.status == "approved"
        else f"Your registration for {title} was not approved."
    )
    session.add(notification(
        user_id=row.user_id,
        message=message,
        target_type="fin_connect",
        target_id=str(row.id),
    ))
    record_audit_event(
        session,
        request,
        actor_id=staff.id,
        action="fin_connect.registration.decide",
        object_type="fin_connect_registration",
        object_id=str(row.id),
        changes={"status": (before, payload.status)},
        context={"program_id": row.program_id},
    )
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(status_code=409, detail=DUPLICATE_FOR_STUDENT) from error
    session.refresh(row)
    if payload.status == "approved" and applicant is not None and applicant.email:
        event = session.get(fin_connect_event, row.event_id) if row.event_id else None
        # Sent after the response, so a slow or failed email never blocks or undoes the approval.
        background_tasks.add_task(
            send_fin_connect_approved_email,
            to_email=applicant.email,
            student_name=applicant.name,
            title=title,
            program_title=summary.program_title if event else None,
            event_date=f"{event.event_date.day} {event.event_date:%B %Y}" if event else None,
            location=event.location if event else None,
            link=f"{settings.frontend_url.rstrip('/')}/#fin-connect",
            idempotency_key=f"fin-connect-approved/{row.id}/{_aware(row.decided_at).isoformat()}",
        )
    return _response(row, titles, applicant, staff)


# ---------------------------------------------------------------------------
# Developer Lab applications
# ---------------------------------------------------------------------------

LAB_TITLE = "FIN Developer Lab"
LAB_DUPLICATE_DETAIL = "You already have a Developer Lab application that is pending or approved"
LAB_DUPLICATE_FOR_STUDENT = "This student already has another pending or approved Developer Lab application"


class LabApplicationCreate(_ContactFields):
    # The Lab cohort (a "lab" event card) applied from; empty for a general Lab application.
    event_id: str | None = Field(default=None, max_length=64)
    track: LabTrack
    portfolio_url: str | None = Field(default=None, max_length=500)

    @field_validator("event_id")
    @classmethod
    def optional_event(cls, value: str | None) -> str | None:
        value = (value or "").strip()
        return value or None

    @field_validator("portfolio_url")
    @classmethod
    def web_link(cls, value: str | None) -> str | None:
        value = (value or "").strip()
        if not value:
            return None
        if "://" not in value:
            value = f"https://{value}"
        parts = urlsplit(value)
        if parts.scheme not in ("http", "https") or "." not in parts.netloc or " " in value:
            raise ValueError("Enter a web link, such as github.com/your-name")
        return value


class LabApplicationResponse(BaseModel):
    id: str
    event_id: str | None
    event_title: str | None
    track: str
    phone: str
    institution: str
    portfolio_url: str | None
    note: str | None
    status: RegistrationStatus
    created_at: datetime
    decided_at: datetime | None
    applicant_name: str | None = None
    applicant_email: str | None = None
    decided_by_name: str | None = None


def _cohort_titles(session: Session, rows: list[fin_connect_lab_application]) -> dict[str, str]:
    ids = {row.event_id for row in rows if row.event_id}
    return dict(session.exec(
        select(fin_connect_event.id, fin_connect_event.title).where(fin_connect_event.id.in_(ids))
    ).all()) if ids else {}


def _lab_response(
    row: fin_connect_lab_application,
    cohorts: dict[str, str],
    applicant: user | None = None,
    decider: user | None = None,
) -> LabApplicationResponse:
    return LabApplicationResponse(
        id=str(row.id),
        event_id=row.event_id or None,
        event_title=cohorts.get(row.event_id, row.event_id) if row.event_id else None,
        track=row.track,
        phone=row.phone,
        institution=row.institution,
        portfolio_url=row.portfolio_url,
        note=row.note,
        status=row.status,
        created_at=_aware(row.created_at),
        decided_at=_aware(row.decided_at),
        applicant_name=applicant.name if applicant else None,
        applicant_email=applicant.email if applicant else None,
        decided_by_name=decider.name if decider else None,
    )


@router.post(
    "/api/fin-connect/lab-applications",
    response_model=LabApplicationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_lab_application(
    payload: LabApplicationCreate,
    session: Session = Depends(get_session),
    account: user = Depends(get_current_user),
):
    if payload.event_id is not None:
        cohort = session.get(fin_connect_event, payload.event_id)
        if cohort is None or cohort.area != "lab":
            raise HTTPException(status_code=404, detail="Lab cohort not found")
        if not cohort.is_active:
            raise HTTPException(status_code=409, detail="Applications for this cohort are closed")
    event_id = payload.event_id or ""
    existing = session.exec(
        select(fin_connect_lab_application.id).where(
            fin_connect_lab_application.user_id == account.id,
            fin_connect_lab_application.event_id == event_id,
            fin_connect_lab_application.status.in_(ACTIVE_STATUSES),
        )
    ).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail=LAB_DUPLICATE_DETAIL)
    row = fin_connect_lab_application(user_id=account.id, **{**payload.model_dump(), "event_id": event_id})
    session.add(row)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(status_code=409, detail=LAB_DUPLICATE_DETAIL) from error
    session.refresh(row)
    return _lab_response(row, _cohort_titles(session, [row]))


@router.get("/api/fin-connect/lab-applications/mine", response_model=list[LabApplicationResponse])
def list_my_lab_applications(
    session: Session = Depends(get_session),
    account: user = Depends(get_current_user),
):
    rows = list(session.exec(
        select(fin_connect_lab_application)
        .where(fin_connect_lab_application.user_id == account.id)
        .order_by(fin_connect_lab_application.created_at.desc())
    ).all())
    cohorts = _cohort_titles(session, rows)
    return [_lab_response(row, cohorts) for row in rows]


@router.get("/api/admin/fin-connect/lab-applications", response_model=list[LabApplicationResponse])
def admin_list_lab_applications(
    status_filter: RegistrationStatus | None = Query(default=None, alias="status"),
    # A cohort's event ID, or "general" for applications sent without a cohort.
    cohort: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=50, ge=1, le=101),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
    _: user = Depends(workspace_programs),
):
    query = select(fin_connect_lab_application)
    if status_filter:
        query = query.where(fin_connect_lab_application.status == status_filter)
    if cohort:
        query = query.where(fin_connect_lab_application.event_id == ("" if cohort == "general" else cohort))
    rows = list(session.exec(
        query.order_by(fin_connect_lab_application.created_at.desc()).offset(offset).limit(limit)
    ).all())
    people_ids = {row.user_id for row in rows} | {row.decided_by for row in rows if row.decided_by}
    people = {
        person.id: person
        for person in session.exec(select(user).where(user.id.in_(people_ids))).all()
    } if people_ids else {}
    cohorts = _cohort_titles(session, rows)
    return [
        _lab_response(row, cohorts, people.get(row.user_id), people.get(row.decided_by) if row.decided_by else None)
        for row in rows
    ]


@router.patch("/api/admin/fin-connect/lab-applications/{application_id}", response_model=LabApplicationResponse)
def admin_decide_lab_application(
    application_id: UUID,
    payload: RegistrationDecision,
    request: Request,
    background_tasks: BackgroundTasks,
    session: Session = Depends(get_session),
    staff: user = Depends(workspace_programs),
):
    row = session.get(fin_connect_lab_application, application_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Application not found")
    applicant = session.get(user, row.user_id)
    cohorts = _cohort_titles(session, [row])
    if row.status == payload.status:
        decider = session.get(user, row.decided_by) if row.decided_by else None
        return _lab_response(row, cohorts, applicant, decider)

    if payload.status in ACTIVE_STATUSES and row.status not in ACTIVE_STATUSES:
        other = session.exec(
            select(fin_connect_lab_application.id).where(
                fin_connect_lab_application.id != row.id,
                fin_connect_lab_application.user_id == row.user_id,
                fin_connect_lab_application.event_id == row.event_id,
                fin_connect_lab_application.status.in_(ACTIVE_STATUSES),
            )
        ).first()
        if other is not None:
            raise HTTPException(status_code=409, detail=LAB_DUPLICATE_FOR_STUDENT)

    before = row.status
    now = datetime.now(timezone.utc)
    row.status = payload.status
    row.decided_by = staff.id
    row.decided_at = now
    row.updated_at = now
    session.add(row)
    cohort_title = cohorts.get(row.event_id, row.event_id) if row.event_id else None
    joining = f"the {LAB_TITLE} ({cohort_title})" if cohort_title else f"the {LAB_TITLE}"
    message = (
        f"Your application to join {joining} has been approved."
        if payload.status == "approved"
        else f"Your application to join {joining} was not approved."
    )
    session.add(notification(
        user_id=row.user_id,
        message=message,
        target_type="fin_connect",
        target_id=str(row.id),
    ))
    record_audit_event(
        session,
        request,
        actor_id=staff.id,
        action="fin_connect.lab_application.decide",
        object_type="fin_connect_lab_application",
        object_id=str(row.id),
        changes={"status": (before, payload.status)},
        context={"track": row.track, "event_id": row.event_id or None},
    )
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(status_code=409, detail=LAB_DUPLICATE_FOR_STUDENT) from error
    session.refresh(row)
    if payload.status == "approved" and applicant is not None and applicant.email:
        cohort = session.get(fin_connect_event, row.event_id) if row.event_id else None
        # Sent after the response, so a slow or failed email never blocks or undoes the approval.
        background_tasks.add_task(
            send_fin_connect_approved_email,
            to_email=applicant.email,
            student_name=applicant.name,
            title=cohort.title if cohort else LAB_TITLE,
            program_title=LAB_TITLE if cohort else None,
            event_date=f"{cohort.event_date.day} {cohort.event_date:%B %Y}" if cohort else None,
            location=cohort.location if cohort else None,
            link=f"{settings.frontend_url.rstrip('/')}/#fin-connect",
            idempotency_key=f"fin-connect-lab-approved/{row.id}/{_aware(row.decided_at).isoformat()}",
            kind="application",
        )
    return _lab_response(row, cohorts, applicant, staff)
