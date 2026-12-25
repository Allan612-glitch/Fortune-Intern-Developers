from dataclasses import dataclass, replace
from datetime import date, datetime, timezone
from hashlib import blake2b
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, or_, select

from Backend.api.deps import get_current_user
from Backend.api.routes.finance import APPLICATION_AMOUNT
from Backend.core.config import settings
from Backend.core import age, documents, storage
from Backend.core.audit import record_audit_event
from Backend.core.certificates import (
    build_completion_certificate_html,
    format_certificate_date,
)
from Backend.core.mailer import send_application_received_email
from Backend.core.rate_limit import enforce_rate_limit
from Backend.core.uploads import read_validated_document
from Backend.database import get_session
from Database.admin_records import FinanceRecord
from Database.models import (
    application,
    application_status_history,
    notification,
    program,
    user,
    user_profile,
)
from Database.student_opportunity import StudentOpportunity
from Database.schemas import (
    ApplicationResponse,
    ApplicationStatusHistoryResponse,
    LetterVerificationResponse,
)

router = APIRouter(prefix="/api/applications", tags=["applications"])


@dataclass(frozen=True)
class _ApplicationFields:
    program_id: str
    program_name: str
    institution: str
    course: str
    contact: str
    company_name: str
    company_address: str
    applicant_name: str
    gender: str
    student_index_number: str
    year_of_study: str
    suggested_company: str
    date_of_birth: str
    personal_internship: bool = False


@dataclass(frozen=True)
class _PreparedApplication:
    fields: _ApplicationFields
    program_id: UUID | None
    program_name: str
    program_company: str | None
    date_of_birth: date
    initial_status: str


@dataclass(frozen=True)
class _ApplicationReceipt:
    to_email: str
    student_name: str
    institution: str
    program_of_study: str
    year_of_study: str
    company: str
    role: str
    reference: str
    submitted_at: str


def serialize_application(row: application, program_name: str, opportunity: dict | None = None) -> ApplicationResponse:
    return ApplicationResponse(
        id=str(row.id),
        user_id=str(row.user_id),
        program_id=str(row.program_id) if row.program_id else None,
        program_name=program_name,
        status=row.status,
        student_update=row.student_update if row.status in {"submitted", "applied", "review", "under_review", "shortlisted", "interview"} else None,
        document_request=row.document_request,
        response_by=(opportunity or {}).get("response_by"),
        updated_at=row.updated_at.isoformat(),
        resume_filename=row.resume_filename,
        documents_sent=row.documents_sent,
        placement_files_available=row.status == "accepted" and bool(row.letter_reference),
        supervisor_assessment_filename=getattr(row, "supervisor_assessment_filename", None),
        certificate_approved=getattr(row, "certificate_approved", False),
        internship_start_date=getattr(row, "internship_start_date", None),
        internship_end_date=getattr(row, "internship_end_date", None),
        applicant_name=row.applicant_name,
        gender=row.gender,
        student_index_number=row.student_index_number,
        year_of_study=row.year_of_study,
        suggested_company=row.suggested_company,
        requires_minor_review=age.requires_minor_review(
            row.date_of_birth,
            row.created_at,
        ),
        applicant_institution=row.applicant_institution,
        applicant_course=row.applicant_course,
        applicant_contact=row.applicant_contact,
        host_company_name=row.host_company_name,
        host_company_address=row.host_company_address,
        created_at=row.created_at.isoformat(),
    )


def _validated_date_of_birth(value: object, today: date | None = None) -> date:
    if not isinstance(value, str) or not value.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Date of birth is required",
        )
    try:
        birth_date = date.fromisoformat(value)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Date of birth must be a valid ISO date",
        ) from error

    today = today or datetime.now(timezone.utc).date()
    if birth_date > today:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Date of birth cannot be in the future",
        )
    return birth_date


def _program_cycle_is_closed(row: program) -> bool:
    if row.cycle_closed_at is not None or row.status != "open":
        return True
    if row.deadline is None:
        return False
    deadline = row.deadline
    if deadline.tzinfo is None:
        deadline = deadline.replace(tzinfo=timezone.utc)
    return deadline <= datetime.now(timezone.utc)


def _lock_application_identity(
    session: Session,
    user_id: UUID,
    program_id: UUID | str,
) -> None:
    if session.get_bind().dialect.name != "postgresql":
        return

    lock_material = f"application\0{user_id}\0{program_id}".encode()
    lock_key = int.from_bytes(
        blake2b(lock_material, digest_size=8).digest(),
        byteorder="big",
        signed=True,
    )
    session.execute(
        text("SELECT pg_advisory_xact_lock(:lock_key)"),
        {"lock_key": lock_key},
    )


def _prepare_application(
    session: Session,
    account: user,
    fields: _ApplicationFields,
) -> _PreparedApplication:
    applying_for_self = (
        not fields.applicant_name
        or fields.applicant_name.casefold() == account.name.casefold()
    )
    if applying_for_self:
        profile = session.exec(
            select(user_profile).where(user_profile.user_id == account.id)
        ).first()
        fields = replace(
            fields,
            applicant_name=fields.applicant_name or account.name,
            institution=fields.institution or (profile.university or "" if profile else ""),
            course=fields.course
            or ((profile.course or profile.major or "") if profile else ""),
            contact=fields.contact
            or ((profile.phone_number or "") if profile else ""),
            student_index_number=fields.student_index_number
            or ((profile.student_index_number or "") if profile else ""),
            year_of_study=fields.year_of_study
            or (
                str(profile.year_of_study)
                if profile and profile.year_of_study is not None
                else ""
            ),
        )

    if fields.personal_internship and (fields.program_id or fields.program_name):
        raise HTTPException(status_code=422, detail="A personal internship cannot specify a program")
    if fields.personal_internship and not fields.company_name.strip():
        raise HTTPException(status_code=422, detail="Company name is required for a personal internship")

    program_record = None
    if fields.program_id:
        try:
            program_record = session.get(program, UUID(fields.program_id))
        except ValueError:
            program_record = None
        if not program_record:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Program not found",
            )
    if program_record and _program_cycle_is_closed(program_record):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Applications for this internship cycle are closed",
        )

    program_name = ("Personal internship" if fields.personal_internship else
        program_record.name if program_record else fields.program_name).strip()
    if not program_name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Program name is required",
        )

    if not fields.personal_internship and not program_record:
        program_record = session.exec(select(program).where(program.name == program_name)).first()
    if not fields.personal_internship and not program_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Program not found",
        )
    if program_record and _program_cycle_is_closed(program_record):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Applications for this internship cycle are closed",
        )
    today = datetime.now(timezone.utc).date()
    date_of_birth = _validated_date_of_birth(fields.date_of_birth, today)
    initial_status = (
        "review"
        if age.age_on(date_of_birth, today) < 12
        else "submitted"
    )

    company = fields.company_name.strip()
    identity = program_record.id if program_record else f"personal:{company.lower()}"
    _lock_application_identity(session, account.id, identity)
    duplicate_identity = application.applicant_name == fields.applicant_name
    if fields.student_index_number:
        duplicate_identity = or_(
            duplicate_identity,
            application.student_index_number == fields.student_index_number,
        )
    if applying_for_self:
        duplicate_identity = or_(
            duplicate_identity,
            application.applicant_name.is_(None),
        )
    existing_application = session.exec(
        select(application).where(
            application.user_id == account.id,
            application.program_id == program_record.id if program_record else application.program_id.is_(None),
            True if program_record else func.lower(func.trim(application.host_company_name)) == company.lower(),
            application.status.notin_(("accepted", "rejected", "withdrawn")),
            duplicate_identity,
        )
    ).first()
    if existing_application:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=("You already have an active application for this program" if program_record
                    else "You already have an active application for this company"),
        )

    return _PreparedApplication(
        fields=fields,
        program_id=program_record.id if program_record else None,
        program_name=program_name,
        program_company=program_record.company if program_record else None,
        date_of_birth=date_of_birth,
        initial_status=initial_status,
    )


def _save_application(
    session: Session,
    request: Request,
    account: user,
    prepared: _PreparedApplication,
    resume_document: tuple[bytes, str, str] | None,
    payment_id: UUID | None = None,
) -> tuple[ApplicationResponse, _ApplicationReceipt]:
    payment = None
    if settings.application_checkout_required and payment_id is None:
        raise HTTPException(402, "A verified application payment is required")
    if payment_id is not None:
        payment = session.exec(select(FinanceRecord).where(
            FinanceRecord.id == payment_id,
            FinanceRecord.account_id == account.id,
            FinanceRecord.kind == "payment",
            FinanceRecord.amount_minor == APPLICATION_AMOUNT,
        ).with_for_update()).first()
        if payment is None:
            raise HTTPException(422, "The verified receipt could not be found for this application")
        if payment.test_mode and settings.environment == "production":
            raise HTTPException(422, "A test receipt cannot fund a production application")
        if payment.application_id is not None:
            raise HTTPException(409, "This receipt has already been used for an application")

    fields = prepared.fields
    resume_filename = None
    resume_path = None
    if resume_document is not None:
        content, resume_filename, verified_content_type = resume_document
        extension = Path(resume_filename).suffix.lower()
        resume_path = f"resumes/{account.id}/{uuid4()}{extension}"
        try:
            storage.upload_resume(
                resume_path,
                content,
                content_type=verified_content_type,
            )
        except (BotoCoreError, ClientError, RuntimeError) as error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Resume storage is not configured",
            ) from error

    new_application = application(
        user_id=account.id,
        program_id=prepared.program_id,
        status=prepared.initial_status,
        resume_filename=resume_filename,
        resume_path=resume_path,
        applicant_institution=fields.institution or None,
        applicant_course=fields.course or None,
        applicant_contact=fields.contact or None,
        host_company_name=fields.company_name or None,
        host_company_address=fields.company_address or None,
        applicant_name=fields.applicant_name or None,
        gender=fields.gender or None,
        student_index_number=fields.student_index_number or None,
        year_of_study=fields.year_of_study or None,
        suggested_company=fields.suggested_company or None,
        date_of_birth=prepared.date_of_birth,
    )
    session.exec(select(user.id).where(user.id == account.id).with_for_update()).one()
    saved = session.get(StudentOpportunity, (account.id, new_application.program_id)) if new_application.program_id else None
    if saved is not None:
        if saved.saved:
            saved.draft = None
            saved.remind = False
            session.add(saved)
        else:
            session.delete(saved)
    session.add(new_application)
    if payment is not None:
        payment.application_id = new_application.id
        session.add(payment)
    session.add(
        notification(
            user_id=account.id,
            message=(
                f"Your application for {prepared.program_name} was submitted and is under review."
                if prepared.initial_status == "review"
                else f"Your application for {prepared.program_name} was submitted successfully."
            ),
            target_type="application",
            target_id=str(new_application.id),
            read=False,
        )
    )
    session.add(
        application_status_history(
            application_id=new_application.id,
            actor_id=account.id,
            previous_status=None,
            new_status=new_application.status,
        )
    )
    record_audit_event(
        session,
        request,
        actor_id=account.id,
        action="application.create",
        object_type="application",
        object_id=str(new_application.id),
        workflow_id=str(new_application.id),
        changes={"status": (None, new_application.status)},
        context={"program_id": str(new_application.program_id)} if new_application.program_id else None,
    )
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        if resume_path:
            try:
                storage.delete_file(resume_path)
            except (BotoCoreError, ClientError, RuntimeError):
                raise RuntimeError(
                    "Application creation failed and the uploaded resume could not be cleaned up"
                ) from error
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=("You already have an active application for this program" if prepared.program_id
                    else "You already have an active application for this company"),
        ) from error
    session.refresh(new_application)

    return (
        serialize_application(new_application, prepared.program_name),
        _ApplicationReceipt(
            to_email=account.email,
            student_name=new_application.applicant_name or account.name,
            institution=new_application.applicant_institution or "Not provided",
            program_of_study=new_application.applicant_course or "Not provided",
            year_of_study=new_application.year_of_study or "Not provided",
            company=(
                new_application.host_company_name
                or new_application.suggested_company
                or prepared.program_company
                or ""
            ),
            role=prepared.program_name,
            reference=str(new_application.id),
            submitted_at=new_application.created_at.strftime("%Y-%m-%d"),
        ),
    )


@router.get("", response_model=list[ApplicationResponse])
def list_applications(
    account: user = Depends(get_current_user),
    session: Session = Depends(get_session),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    rows = session.exec(
        select(application, program.name, program.opportunity)
        .outerjoin(program, application.program_id == program.id)
        .where(application.user_id == account.id)
        .order_by(application.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()

    return [
        serialize_application(row, program_name or ("Personal internship" if row.program_id is None else "Program"), opportunity)
        for row, program_name, opportunity in rows
    ]


@router.get("/verify-letter", response_model=LetterVerificationResponse)
def verify_letter(
    request: Request,
    reference: str = Query(min_length=1, max_length=64),
    session: Session = Depends(get_session),
):
    client_ip = request.client.host if request.client else "unknown"
    enforce_rate_limit(
        session,
        request,
        "letter-verification",
        client_ip,
        ip_limit=30,
        identity_limit=30,
        window_seconds=60,
    )
    row = session.exec(
        select(application).where(
            application.letter_reference == reference,
            application.status == "accepted",
        )
    ).first()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Letter reference not found",
        )
    applicant = session.get(user, row.user_id)
    if not applicant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Applicant not found",
        )
    program_record = session.get(program, row.program_id) if row.program_id else None
    return LetterVerificationResponse(
        valid=True,
        reference=reference,
        applicant_name=row.applicant_name or applicant.name,
        company_name=(
            row.host_company_name
            or (program_record.company if program_record else None)
            or "Fortune Intern Network"
        ),
    )


@router.get("/{application_id}", response_model=ApplicationResponse)
def get_application(
    application_id: str,
    account: user = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    try:
        row = session.get(application, UUID(application_id))
    except ValueError:
        row = None
    if not row or row.user_id != account.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")
    program_record = session.get(program, row.program_id) if row.program_id else None
    return serialize_application(row, program_record.name if program_record else "Personal internship", program_record.opportunity if program_record else None)


@router.get(
    "/{application_id}/history",
    response_model=list[ApplicationStatusHistoryResponse],
)
def get_application_status_history(
    application_id: str,
    account: user = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    try:
        row = session.get(application, UUID(application_id))
    except ValueError:
        row = None
    if not row or row.user_id != account.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")
    entries = session.exec(
        select(application_status_history)
        .where(application_status_history.application_id == row.id)
        .order_by(application_status_history.created_at.asc())
    ).all()
    return [
        ApplicationStatusHistoryResponse(
            previous_status=entry.previous_status,
            new_status=entry.new_status,
            created_at=entry.created_at.isoformat(),
        )
        for entry in entries
    ]


def _assessment_application(session: Session, account: user, application_id: str) -> application:
    try:
        row = session.get(application, UUID(application_id))
    except ValueError:
        row = None
    if not row or row.user_id != account.id:
        raise HTTPException(status_code=404, detail="Application not found")
    if row.status != "accepted" or not row.letter_reference:
        raise HTTPException(
            status_code=409,
            detail="A supervisor assessment can be uploaded after acceptance",
        )
    if row.supervisor_assessment_path:
        raise HTTPException(status_code=409, detail="A supervisor assessment has already been submitted")
    return row


def _save_supervisor_assessment(
    session: Session,
    request: Request,
    account: user,
    row: application,
    document: tuple[bytes, str, str],
) -> ApplicationResponse:
    content, filename, content_type = document
    extension = Path(filename).suffix.lower()
    storage_path = f"assessments/{account.id}/{row.id}/{uuid4()}{extension}"
    try:
        storage.upload_file(storage_path, content, content_type=content_type)
    except (BotoCoreError, ClientError, RuntimeError) as error:
        raise HTTPException(
            status_code=503,
            detail="Supervisor assessment storage is unavailable",
        ) from error

    row.supervisor_assessment_filename = filename
    row.supervisor_assessment_path = storage_path
    session.add(row)
    session.add(notification(
        user_id=account.id,
        message="Your supervisor assessment was submitted and is waiting for admin review.",
        target_type="application",
        target_id=str(row.id),
        read=False,
    ))
    record_audit_event(
        session,
        request,
        actor_id=account.id,
        action="application.assessment.upload",
        object_type="application",
        object_id=str(row.id),
    )
    session.commit()
    session.refresh(row)
    program_record = session.get(program, row.program_id) if row.program_id else None
    return serialize_application(row, program_record.name if program_record else "Personal internship", program_record.opportunity if program_record else None)


@router.post("/{application_id}/assessment", response_model=ApplicationResponse)
async def upload_supervisor_assessment(
    application_id: str,
    request: Request,
    file: UploadFile = File(...),
    account: user = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    # Database and storage calls run on worker threads so one upload cannot stall every other request.
    row = await run_in_threadpool(_assessment_application, session, account, application_id)
    document = await read_validated_document(file, "Supervisor assessment")
    return await run_in_threadpool(_save_supervisor_assessment, session, request, account, row, document)


@router.get("/{application_id}/placement-document/{kind}")
def download_placement_document(application_id: UUID, kind: Literal["recommendation", "assessment"],
                                request: Request, account: user = Depends(get_current_user),
                                session: Session = Depends(get_session)):
    row = session.get(application, application_id)
    if row is None or row.user_id != account.id:
        raise HTTPException(404, "Application not found")
    if row.status != "accepted" or not row.letter_reference:
        raise HTTPException(409, "Placement documents have not been issued")
    content = (documents.build_assessment_form_pdf() if kind == "assessment" else
               documents.build_application_recommendation(row, account, session.get(program, row.program_id) if row.program_id else None, row.letter_reference))
    record_audit_event(session, request, actor_id=account.id, action="application.placement_document.download",
                       object_type="application", object_id=str(row.id), context={"format": kind})
    session.commit()
    return Response(content=content, media_type="application/pdf",
                    headers={"Cache-Control": "no-store", "Content-Disposition": f'attachment; filename="{kind}.pdf"'})


@router.get("/{application_id}/certificate")
def download_completion_certificate(
    application_id: str,
    request: Request,
    account: user = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    try:
        row = session.get(application, UUID(application_id))
    except ValueError:
        row = None
    if not row or row.user_id != account.id:
        raise HTTPException(status_code=404, detail="Application not found")
    if (
        row.status != "accepted"
        or not row.supervisor_assessment_path
        or not row.certificate_approved
    ):
        raise HTTPException(status_code=403, detail="The completion certificate is not available")

    program_record = session.get(program, row.program_id) if row.program_id else None
    company = (
        row.host_company_name
        or (program_record.company if program_record else None)
        or "Fortune Intern Network"
    )
    certificate_number = f"FIN/CERT/{row.created_at.year}/{row.id.hex[:8].upper()}"
    issued_date = getattr(row, "certificate_approved_at", None) or datetime.now(timezone.utc)
    if not row.internship_start_date or not row.internship_end_date:
        raise HTTPException(status_code=409, detail="Certificate internship dates are missing")
    html_content = build_completion_certificate_html({
        "name": row.applicant_name or account.name,
        "inst": row.applicant_institution or "Not specified",
        "prog": f"{program_record.name if program_record else 'Internship'} \u2014 {company}",
        "start": format_certificate_date(row.internship_start_date),
        "end": format_certificate_date(row.internship_end_date),
        "duration": program_record.duration if program_record else "Not specified",
        "grade": "with commendable performance and exemplary conduct",
        "certno": certificate_number,
        "issued": format_certificate_date(issued_date),
        "sname": "Emmanuel Amoasi",
        "srole": "Managing Director",
    })
    record_audit_event(
        session,
        request,
        actor_id=account.id,
        action="application.certificate.download",
        object_type="application",
        object_id=str(row.id),
    )
    session.commit()
    return Response(
        content=html_content,
        media_type="text/html",
        headers={"Cache-Control": "no-store"},
    )


@router.get("/{application_id}/resume")
def download_resume(
    application_id: str,
    request: Request,
    account: user = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    try:
        row = session.get(application, UUID(application_id))
    except ValueError:
        row = None
    if not row or row.user_id != account.id or not row.resume_path:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")
    try:
        content, content_type = storage.download_resume(row.resume_path)
    except (BotoCoreError, ClientError, RuntimeError) as error:
        record_audit_event(
            session, request, actor_id=account.id, action="resume.download",
            object_type="application", object_id=application_id, result="failure",
        )
        session.commit()
        raise HTTPException(status_code=503, detail="Resume storage is unavailable") from error
    record_audit_event(
        session, request, actor_id=account.id, action="resume.download",
        object_type="application", object_id=application_id,
    )
    session.commit()
    filename = row.resume_filename or "resume"
    return Response(
        content=content,
        media_type=content_type or "application/octet-stream",
        headers={"Content-Disposition": storage.build_attachment_content_disposition(filename)},
    )


@router.get("/{application_id}/resume-url")
def get_resume_download_url(
    application_id: str,
    request: Request,
    account: user = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    try:
        row = session.get(application, UUID(application_id))
    except ValueError:
        row = None
    if not row or row.user_id != account.id or not row.resume_path:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")
    filename = row.resume_filename or "resume"
    try:
        url = storage.get_resume_download_url(row.resume_path, filename)
    except (BotoCoreError, ClientError, RuntimeError) as error:
        record_audit_event(
            session, request, actor_id=account.id, action="resume.signed_url",
            object_type="application", object_id=application_id, result="failure",
        )
        session.commit()
        raise HTTPException(status_code=503, detail="Resume storage is unavailable") from error
    record_audit_event(
        session, request, actor_id=account.id, action="resume.signed_url",
        object_type="application", object_id=application_id,
    )
    session.commit()
    return {"url": url}


@router.post("", response_model=ApplicationResponse, status_code=status.HTTP_201_CREATED)
async def create_application(
    request: Request,
    background_tasks: BackgroundTasks,
    account: user = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    await run_in_threadpool(
        enforce_rate_limit,
        session, request, "application-create", str(account.id),
        ip_limit=settings.auth_ip_limit,
        identity_limit=10,
        window_seconds=60,
        identity_window_seconds=3600,
    )
    content_type = request.headers.get("content-type", "")
    resume = None
    if content_type.startswith("multipart/form-data"):
        form = await request.form()
        fields = _ApplicationFields(
            program_id=str(form.get("program_id") or ""),
            program_name=str(form.get("program_name") or ""),
            institution=str(form.get("university") or form.get("institution") or "").strip(),
            course=str(form.get("course") or "").strip(),
            contact=str(form.get("phone") or form.get("contact") or "").strip(),
            company_name=str(form.get("companyName") or form.get("company_name") or "").strip(),
            company_address=str(form.get("companyAddress") or form.get("company_address") or "").strip(),
            applicant_name=str(form.get("applicant_name") or "").strip(),
            gender=str(form.get("gender") or "").strip(),
            student_index_number=str(form.get("student_index_number") or "").strip(),
            year_of_study=str(form.get("year_of_study") or "").strip(),
            suggested_company=str(form.get("suggested_company") or "").strip(),
            date_of_birth=str(form.get("date_of_birth") or ""),
            personal_internship=str(form.get("personal_internship") or "").lower() == "true",
        )
        resume = form.get("resume")
        payment_id = form.get("payment_id")
    else:
        payload = await request.json()
        payment_id = payload.get("payment_id")
        fields = _ApplicationFields(
            program_id=str(payload.get("program_id") or ""),
            program_name=str(payload.get("program_name") or ""),
            institution=str(payload.get("university") or payload.get("institution") or "").strip(),
            course=str(payload.get("course") or "").strip(),
            contact=str(payload.get("phone") or payload.get("contact") or "").strip(),
            company_name=str(payload.get("companyName") or payload.get("company_name") or "").strip(),
            company_address=str(payload.get("companyAddress") or payload.get("company_address") or "").strip(),
            applicant_name=str(payload.get("applicant_name") or "").strip(),
            gender=str(payload.get("gender") or "").strip(),
            student_index_number=str(payload.get("student_index_number") or "").strip(),
            year_of_study=str(payload.get("year_of_study") or "").strip(),
            suggested_company=str(payload.get("suggested_company") or "").strip(),
            date_of_birth=str(payload.get("date_of_birth") or ""),
            personal_internship=payload.get("personal_internship") is True,
        )

    try:
        payment_id = UUID(str(payment_id)) if payment_id is not None else None
    except ValueError:
        raise HTTPException(422, "Invalid payment receipt") from None

    prepared = await run_in_threadpool(
        _prepare_application,
        session,
        account,
        fields,
    )

    resume_document = None
    if resume is not None and getattr(resume, "filename", None):
        resume_document = await read_validated_document(
            resume, "Resume", pdf_only=True, max_size=4 * 1024 * 1024
        )

    response, receipt = await run_in_threadpool(
        _save_application,
        session,
        request,
        account,
        prepared,
        resume_document,
        payment_id,
    )
    background_tasks.add_task(
        send_application_received_email,
        to_email=receipt.to_email,
        student_name=receipt.student_name,
        institution=receipt.institution,
        program_of_study=receipt.program_of_study,
        year_of_study=receipt.year_of_study,
        company=receipt.company,
        role=receipt.role,
        reference=receipt.reference,
        submitted_at=receipt.submitted_at,
    )

    return response
