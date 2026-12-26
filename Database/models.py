from sqlalchemy import BigInteger, Boolean, Column, Date, DateTime, Float, ForeignKey, Index, Integer, JSON, LargeBinary, String, Text, Uuid, text
from sqlmodel import Field, SQLModel
from uuid import UUID, uuid4
from datetime import date, datetime,timezone
from typing import Any

#---------USER AND PROFILE MODELS---------#
class user(SQLModel, table=True):
    __tablename__ = "users"
    id: UUID = Field(default_factory=uuid4, primary_key=True, index=True)
    name: str = Field(sa_column=Column("name", String, nullable=False))
    email: str = Field(sa_column=Column("email", String, unique=True, index=True))
    password_hash: str | None = Field(default=None, sa_column=Column("password_hash", String, nullable=True))
    google_sub: str | None = Field(default=None, sa_column=Column("google_sub", String, nullable=True, unique=True, index=True))
    is_admin: bool = Field(default=False, sa_column=Column("is_admin", Boolean, nullable=False, default=False))
    staff_role: str | None = Field(default=None, sa_column=Column("staff_role", String(32), nullable=True))
    staff_status: str | None = Field(default=None, sa_column=Column("staff_status", String(16), nullable=True, index=True))
    is_suspended: bool = Field(default=False, sa_column=Column("is_suspended", Boolean, nullable=False, default=False))
    token_version: int = Field(default=0, sa_column=Column("token_version", Integer, nullable=False, default=0))
    deletion_requested_at: datetime | None = Field(default=None, sa_column=Column("deletion_requested_at", DateTime(timezone=True), nullable=True, index=True))
    terms_accepted_at: datetime | None = Field(default=None, sa_column=Column("terms_accepted_at", DateTime(timezone=True), nullable=True))
    privacy_accepted_at: datetime | None = Field(default=None, sa_column=Column("privacy_accepted_at", DateTime(timezone=True), nullable=True))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("created_at", DateTime(timezone=True), nullable=False))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("updated_at", DateTime(timezone=True), nullable=False))

class admin_two_factor(SQLModel, table=True):
    __tablename__ = "admin_two_factor"
    user_id: UUID = Field(sa_column=Column("user_id", Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True))
    # Encrypted. Two-factor sign-in is on once "secret" is set; "pending_secret" waits for its first correct code.
    secret: str | None = Field(default=None, sa_column=Column("secret", String(255), nullable=True))
    pending_secret: str | None = Field(default=None, sa_column=Column("pending_secret", String(255), nullable=True))
    recovery_hashes: list[str] = Field(default_factory=list, sa_column=Column("recovery_hashes", JSON, nullable=False))
    last_step: int = Field(default=0, sa_column=Column("last_step", BigInteger, nullable=False))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("updated_at", DateTime(timezone=True), nullable=False))


class staff_invitation(SQLModel, table=True):
    __tablename__ = "staff_invitations"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    email: str = Field(sa_column=Column("email", String(254), nullable=False, unique=True))
    role: str = Field(sa_column=Column("role", String(32), nullable=False))
    token_hash: str | None = Field(default=None, sa_column=Column("token_hash", String(64), nullable=True, unique=True))
    expires_at: datetime = Field(sa_column=Column("expires_at", DateTime(timezone=True), nullable=False))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("created_at", DateTime(timezone=True), nullable=False))


class user_profile(SQLModel, table=True):
    __tablename__ = "user_profiles"
    id: UUID = Field(default_factory=uuid4, primary_key=True, index=True)
    user_id: UUID = Field(sa_column=Column("user_id", Uuid, ForeignKey("users.id"), nullable=False, unique=True, index=True))
    career: dict | None = Field(default=None, sa_column=Column(JSON, nullable=True))
    bio: str | None = Field(default=None, sa_column=Column("bio", String))
    profile_picture: str | None = Field(default=None, sa_column=Column("profile_picture", String))
    student_index_number: str | None = Field(default=None, sa_column=Column("student_index_number", String))
    qualification_type: str | None = Field(default=None, sa_column=Column("qualification_type", String))
    major: str | None = Field(default=None, sa_column=Column("major", String))
    graduation_year: int | None = Field(default=None, sa_column=Column("graduation_year", Integer))
    university: str | None = Field(default=None, sa_column=Column("university", String))
    course: str | None = Field(default=None, sa_column=Column("course", String))
    year_of_study: int | None = Field(default=None, sa_column=Column("year_of_study", Integer))
    skills: str | None = Field(default=None, sa_column=Column("skills", String))
    experience: list[dict[str, str]] | None = Field(default=None, sa_column=Column("experience", JSON))
    cgpa: float | None = Field(default=None, sa_column=Column("cgpa", Float))
    cgpa_scale: float | None = Field(default=None, sa_column=Column("cgpa_scale", Float))
    phone_number: str | None = Field(default=None, sa_column=Column("phone_number", String))
    location: str | None = Field(default=None, sa_column=Column("location", String))
    email_notifications: bool = Field(default=True, sa_column=Column("email_notifications", Boolean, nullable=False, default=True))
    sms_notifications: bool = Field(default=False, sa_column=Column("sms_notifications", Boolean, nullable=False, default=False))
    opportunity_alerts: bool = Field(default=True, sa_column=Column("opportunity_alerts", Boolean, nullable=False, default=True))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("created_at", DateTime(timezone=True), nullable=False))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("updated_at", DateTime(timezone=True), nullable=False))

class profile_document(SQLModel, table=True):
    __tablename__ = "profile_documents"
    id: UUID = Field(default_factory=uuid4, primary_key=True, index=True)
    user_id: UUID = Field(sa_column=Column("user_id", Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True))
    filename: str = Field(sa_column=Column("filename", String, nullable=False))
    storage_path: str = Field(sa_column=Column("storage_path", String, nullable=False))
    content_type: str | None = Field(default=None, sa_column=Column("content_type", String))
    file_size: int = Field(sa_column=Column("file_size", Integer, nullable=False))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("created_at", DateTime(timezone=True), nullable=False))

class program(SQLModel, table=True):
    __tablename__ = "programs"
    id: UUID = Field(default_factory=uuid4, primary_key=True, index=True)
    name: str = Field(sa_column=Column("name", String, nullable=False))
    description: str = Field(sa_column=Column("description", String))
    company: str = Field(default="Fortune Intern Network", sa_column=Column("company", String, nullable=False, default="Fortune Intern Network"))
    category: str = Field(default="Internship", sa_column=Column("category", String, nullable=False, default="Internship"))
    status: str = Field(default="open", sa_column=Column("status", String, nullable=False, default="open"))
    location: str = Field(default="Remote", sa_column=Column("location", String, nullable=False, default="Remote"))
    duration: str = Field(default="3 months", sa_column=Column("duration", String, nullable=False, default="3 months"))
    skills: str | None = Field(default=None, sa_column=Column("skills", String))
    deadline: datetime | None = Field(default=None, sa_column=Column("deadline", DateTime(timezone=True)))
    opportunity: dict | None = Field(default=None, sa_column=Column(JSON, nullable=True))
    cycle_closed_at: datetime | None = Field(default=None, sa_column=Column("cycle_closed_at", DateTime(timezone=True), nullable=True))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("created_at", DateTime(timezone=True), nullable=False))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("updated_at", DateTime(timezone=True), nullable=False))

class application(SQLModel, table=True):
    __tablename__ = "applications"
    id: UUID = Field(default_factory=uuid4, primary_key=True, index=True)
    user_id: UUID = Field(sa_column=Column("user_id", Uuid, ForeignKey("users.id"), nullable=False, index=True))
    program_id: UUID | None = Field(default=None, sa_column=Column("program_id", Uuid, ForeignKey("programs.id"), nullable=True, index=True))
    status: str = Field(sa_column=Column("status", String, nullable=False))
    resume_filename: str | None = Field(default=None, sa_column=Column("resume_filename", String))
    resume_path: str | None = Field(default=None, sa_column=Column("resume_path", String))
    supervisor_assessment_filename: str | None = Field(default=None, sa_column=Column("supervisor_assessment_filename", String))
    supervisor_assessment_path: str | None = Field(default=None, sa_column=Column("supervisor_assessment_path", String))
    certificate_approved: bool = Field(default=False, sa_column=Column("certificate_approved", Boolean, nullable=False, default=False, server_default=text("false")))
    certificate_approved_at: datetime | None = Field(default=None, sa_column=Column("certificate_approved_at", DateTime(timezone=True), nullable=True))
    internship_start_date: date | None = Field(default=None, sa_column=Column("internship_start_date", Date, nullable=True))
    internship_end_date: date | None = Field(default=None, sa_column=Column("internship_end_date", Date, nullable=True))
    applicant_institution: str | None = Field(default=None, sa_column=Column("applicant_institution", String))
    applicant_course: str | None = Field(default=None, sa_column=Column("applicant_course", String))
    applicant_contact: str | None = Field(default=None, sa_column=Column("applicant_contact", String))
    host_company_name: str | None = Field(default=None, sa_column=Column("host_company_name", String))
    host_company_address: str | None = Field(default=None, sa_column=Column("host_company_address", String))
    applicant_name: str | None = Field(default=None, sa_column=Column("applicant_name", String))
    gender: str | None = Field(default=None, sa_column=Column("gender", String))
    student_index_number: str | None = Field(default=None, sa_column=Column("student_index_number", String))
    year_of_study: str | None = Field(default=None, sa_column=Column("year_of_study", String))
    suggested_company: str | None = Field(default=None, sa_column=Column("suggested_company", String))
    date_of_birth: date | None = Field(default=None, sa_column=Column("date_of_birth", Date, nullable=True))
    letter_reference: str | None = Field(default=None, sa_column=Column("letter_reference", String, nullable=True, unique=True, index=True))
    reviewer_id: UUID | None = Field(default=None, sa_column=Column(Uuid, ForeignKey("users.id", ondelete="SET NULL", name="fk_applications_reviewer"), index=True))
    review_due_date: date | None = Field(default=None, index=True)
    student_update: dict | None = Field(default=None, sa_column=Column(JSON, nullable=True))
    document_request: str | None = Field(default=None, max_length=500)
    documents_sent: bool = Field(default=False, sa_column=Column("documents_sent", Boolean, nullable=False, default=False))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("created_at", DateTime(timezone=True), nullable=False))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("updated_at", DateTime(timezone=True), nullable=False))
    __table_args__ = (
        Index(
            "uq_applications_active_user_program_applicant",
            "user_id",
            "program_id",
            "applicant_name",
            unique=True,
            postgresql_where=text(
                "status NOT IN ('accepted', 'rejected', 'withdrawn') AND applicant_name IS NOT NULL"
            ),
            sqlite_where=text(
                "status NOT IN ('accepted', 'rejected', 'withdrawn') AND applicant_name IS NOT NULL"
            ),
        ),
        Index(
            "uq_applications_active_user_program_student_index",
            "user_id",
            "program_id",
            "student_index_number",
            unique=True,
            postgresql_where=text(
                "status NOT IN ('accepted', 'rejected', 'withdrawn') AND student_index_number IS NOT NULL"
            ),
            sqlite_where=text(
                "status NOT IN ('accepted', 'rejected', 'withdrawn') AND student_index_number IS NOT NULL"
            ),
        ),
        Index(
            "uq_applications_active_user_program_without_identity",
            "user_id",
            "program_id",
            unique=True,
            postgresql_where=text(
                "status NOT IN ('accepted', 'rejected', 'withdrawn') "
                "AND applicant_name IS NULL AND student_index_number IS NULL"
            ),
            sqlite_where=text(
                "status NOT IN ('accepted', 'rejected', 'withdrawn') "
                "AND applicant_name IS NULL AND student_index_number IS NULL"
            ),
        ),
        Index(
            "uq_applications_active_personal_applicant",
            "user_id", text("lower(trim(host_company_name))"), "applicant_name",
            unique=True,
            postgresql_where=text("program_id IS NULL AND status NOT IN ('accepted', 'rejected', 'withdrawn') AND applicant_name IS NOT NULL"),
            sqlite_where=text("program_id IS NULL AND status NOT IN ('accepted', 'rejected', 'withdrawn') AND applicant_name IS NOT NULL"),
        ),
        Index(
            "uq_applications_active_personal_index",
            "user_id", text("lower(trim(host_company_name))"), "student_index_number",
            unique=True,
            postgresql_where=text("program_id IS NULL AND status NOT IN ('accepted', 'rejected', 'withdrawn') AND student_index_number IS NOT NULL"),
            sqlite_where=text("program_id IS NULL AND status NOT IN ('accepted', 'rejected', 'withdrawn') AND student_index_number IS NOT NULL"),
        ),
        Index(
            "uq_applications_active_personal_without_identity",
            "user_id", text("lower(trim(host_company_name))"),
            unique=True,
            postgresql_where=text("program_id IS NULL AND status NOT IN ('accepted', 'rejected', 'withdrawn') AND applicant_name IS NULL AND student_index_number IS NULL"),
            sqlite_where=text("program_id IS NULL AND status NOT IN ('accepted', 'rejected', 'withdrawn') AND applicant_name IS NULL AND student_index_number IS NULL"),
        ),
    )

class work_study_registration(SQLModel, table=True):
    __tablename__ = "work_study_registrations"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(sa_column=Column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True))
    applicant_name: str = Field(sa_column=Column(String(200), nullable=False))
    email: str = Field(sa_column=Column(String(254), nullable=False))
    date_of_birth: date = Field(sa_column=Column(Date, nullable=False))
    phone: str = Field(sa_column=Column(String(40), nullable=False))
    institution: str = Field(sa_column=Column(String(200), nullable=False))
    chapter: str = Field(sa_column=Column(String(200), nullable=False))
    preferred_role: str = Field(sa_column=Column(String(32), nullable=False))
    availability: str = Field(sa_column=Column(String(32), nullable=False))
    weekly_hours: str = Field(sa_column=Column(String(16), nullable=False))
    consented_at: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column(DateTime(timezone=True), nullable=False))


class education_record(SQLModel, table=True):
    __tablename__ = "education_records"
    id: UUID = Field(default_factory=uuid4, primary_key=True, index=True)
    user_id: UUID = Field(sa_column=Column("user_id", Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True))
    institution: str = Field(sa_column=Column("institution", String, nullable=False))
    qualification: str = Field(sa_column=Column("qualification", String, nullable=False))
    programme: str = Field(sa_column=Column("programme", String, nullable=False))
    start_year: int | None = Field(default=None, sa_column=Column("start_year", Integer))
    end_year: int | None = Field(default=None, sa_column=Column("end_year", Integer))
    is_current: bool = Field(default=False, sa_column=Column("is_current", Boolean, nullable=False, default=False))
    cgpa: float | None = Field(default=None, sa_column=Column("cgpa", Float))
    cgpa_scale: float | None = Field(default=None, sa_column=Column("cgpa_scale", Float))
    student_index_number: str | None = Field(default=None, sa_column=Column("student_index_number", String))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("created_at", DateTime(timezone=True), nullable=False))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("updated_at", DateTime(timezone=True), nullable=False))

class application_status_history(SQLModel, table=True):
    __tablename__ = "application_status_history"
    id: UUID = Field(default_factory=uuid4, primary_key=True, index=True)
    application_id: UUID = Field(sa_column=Column("application_id", Uuid, ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True))
    actor_id: UUID | None = Field(default=None, sa_column=Column("actor_id", Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    previous_status: str | None = Field(default=None, sa_column=Column("previous_status", String))
    new_status: str = Field(sa_column=Column("new_status", String, nullable=False))
    reason: str | None = Field(default=None, max_length=40)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("created_at", DateTime(timezone=True), nullable=False))

class audit_event(SQLModel, table=True):
    __tablename__ = "audit_events"
    id: UUID = Field(default_factory=uuid4, primary_key=True, index=True)
    actor_id: UUID | None = Field(default=None, sa_column=Column("actor_id", Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True))
    action: str = Field(sa_column=Column("action", String, nullable=False))
    object_type: str = Field(sa_column=Column("object_type", String, nullable=False))
    object_id: str | None = Field(default=None, sa_column=Column("object_id", String))
    source_ip: str | None = Field(default=None, sa_column=Column("source_ip", String))
    result: str = Field(default="success", sa_column=Column("result", String, nullable=False, default="success"))
    module: str | None = Field(default=None)
    actor_name: str | None = Field(default=None)
    actor_type: str | None = Field(default=None)
    actor_role: str | None = Field(default=None)
    correlation_id: UUID | None = Field(default=None, index=True)
    workflow_id: str | None = Field(default=None, index=True)
    parent_id: UUID | None = Field(default=None, index=True)
    retry_of_id: UUID | None = Field(default=None)
    reversal_of_id: UUID | None = Field(default=None)
    details: dict | None = Field(default=None, sa_column=Column(JSON))
    __table_args__ = (
        Index("ix_audit_entity", "object_type", "object_id", "created_at"),
        Index("ix_audit_time_id", "created_at", "id"),
    )
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("created_at", DateTime(timezone=True), nullable=False, index=True))

class consent_log(SQLModel, table=True):
    __tablename__ = "consent_logs"
    id: UUID = Field(default_factory=uuid4, primary_key=True, index=True)
    account_id: UUID = Field(sa_column=Column("account_id", Uuid, nullable=False, index=True))
    consent_type: str = Field(sa_column=Column("consent_type", String, nullable=False))
    accepted_at: datetime = Field(sa_column=Column("accepted_at", DateTime(timezone=True), nullable=False))
    account_closed_at: datetime | None = Field(default=None, sa_column=Column("account_closed_at", DateTime(timezone=True), nullable=True))
    expires_at: datetime | None = Field(default=None, sa_column=Column("expires_at", DateTime(timezone=True), nullable=True, index=True))

class rate_limit_bucket(SQLModel, table=True):
    __tablename__ = "rate_limit_buckets"
    key: str = Field(primary_key=True)
    window_started_at: datetime = Field(sa_column=Column("window_started_at", DateTime(timezone=True), nullable=False))
    count: int = Field(sa_column=Column("count", Integer, nullable=False))
    failure_count: int = Field(default=0, sa_column=Column("failure_count", Integer, nullable=False, default=0, server_default="0"))

class announcement(SQLModel, table=True):
    __tablename__ = "announcements"
    id: UUID = Field(default_factory=uuid4, primary_key=True, index=True)
    title: str = Field(sa_column=Column("title", String, nullable=False))
    content: str = Field(sa_column=Column("content", String, nullable=False))
    target_university: str | None = Field(default=None, sa_column=Column("target_university", String, nullable=True))
    category: str = Field(default="general", sa_column=Column(String(16), nullable=False, server_default="general"))
    audience: str = Field(default="all", sa_column=Column(String(24), nullable=False, server_default="all"))
    audience_label: str | None = Field(default=None)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("created_at", DateTime(timezone=True), nullable=False))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("updated_at", DateTime(timezone=True), nullable=False))

class announcement_email_batch(SQLModel, table=True):
    """Up to 100 announcement emails waiting to be sent in one Resend request."""
    __tablename__ = "announcement_email_batches"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    announcement_id: UUID = Field(sa_column=Column("announcement_id", Uuid, ForeignKey("announcements.id", ondelete="CASCADE"), nullable=False, index=True))
    # [{"id": user id, "email": address}]; emptied once sent or given up on.
    recipients: list[dict[str, str]] = Field(sa_column=Column("recipients", JSON, nullable=False))
    size: int = Field(sa_column=Column("size", Integer, nullable=False))
    rejected: int = Field(default=0, sa_column=Column("rejected", Integer, nullable=False, default=0))
    status: str = Field(default="pending", sa_column=Column("status", String(16), nullable=False, default="pending"))
    attempts: int = Field(default=0, sa_column=Column("attempts", Integer, nullable=False, default=0))
    # When the batch may be sent next. Moved forward while a sender holds it, so a crashed sender's batch is picked up again.
    available_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("available_at", DateTime(timezone=True), nullable=False))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("created_at", DateTime(timezone=True), nullable=False))
    __table_args__ = (Index("ix_announcement_email_batches_due", "status", "available_at"),)

class notification(SQLModel, table=True):
    __tablename__ = "notifications"
    id: UUID = Field(default_factory=uuid4, primary_key=True, index=True)
    user_id: UUID = Field(sa_column=Column("user_id", Uuid, ForeignKey("users.id"), nullable=False, index=True))
    message: str = Field(sa_column=Column("message", String, nullable=False))
    target_type: str | None = Field(default=None, sa_column=Column("target_type", String))
    target_id: str | None = Field(default=None, sa_column=Column("target_id", String))
    read: bool = Field(default=False, sa_column=Column("read", Boolean, nullable=False, default=False))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("created_at", DateTime(timezone=True), nullable=False))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("updated_at", DateTime(timezone=True), nullable=False))

class user_settings(SQLModel, table=True):
    __tablename__ = "user_settings"
    id: UUID = Field(default_factory=uuid4, primary_key=True, index=True)
    user_id: UUID = Field(sa_column=Column("user_id", Uuid, ForeignKey("users.id"), nullable=False))
    setting_name: str = Field(sa_column=Column("setting_name", String, nullable=False))
    setting_value: str = Field(sa_column=Column("setting_value", String, nullable=False))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("created_at", DateTime(timezone=True), nullable=False))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("updated_at", DateTime(timezone=True), nullable=False))

class registration_verification(SQLModel, table=True):
    __tablename__ = "registration_verifications"
    id: UUID = Field(default_factory=uuid4, primary_key=True, index=True)
    name: str = Field(sa_column=Column("name", String, nullable=False))
    email: str = Field(sa_column=Column("email", String, unique=True, index=True, nullable=False))
    password_hash: str = Field(sa_column=Column("password_hash", String, nullable=False))
    code_hash: str = Field(sa_column=Column("code_hash", String, nullable=False))
    terms_accepted_at: datetime | None = Field(default=None, sa_column=Column("terms_accepted_at", DateTime(timezone=True), nullable=True))
    privacy_accepted_at: datetime | None = Field(default=None, sa_column=Column("privacy_accepted_at", DateTime(timezone=True), nullable=True))
    failed_attempts: int = Field(default=0, sa_column=Column("failed_attempts", Integer, nullable=False, default=0, server_default="0"))
    expires_at: datetime = Field(sa_column=Column("expires_at", DateTime(timezone=True), nullable=False))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("created_at", DateTime(timezone=True), nullable=False))

class password_reset(SQLModel, table=True):
    __tablename__ = "password_resets"
    id: UUID = Field(default_factory=uuid4, primary_key=True, index=True)
    user_id: UUID = Field(sa_column=Column("user_id", Uuid, ForeignKey("users.id"), nullable=False, index=True))
    token_hash: str = Field(sa_column=Column("token_hash", String, nullable=False))
    expires_at: datetime = Field(sa_column=Column("expires_at", DateTime(timezone=True), nullable=False))
    used: bool = Field(default=False, sa_column=Column("used", Boolean, nullable=False, default=False))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("created_at", DateTime(timezone=True), nullable=False))

class site_image(SQLModel, table=True):
    __tablename__ = "site_images"
    slot: str = Field(primary_key=True)
    version: UUID = Field(default_factory=uuid4, nullable=False)
    content_type: str = Field(nullable=False)
    content: bytes = Field(sa_column=Column(LargeBinary, nullable=False))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column(DateTime(timezone=True), nullable=False))


class founding_member(SQLModel, table=True):
    __tablename__ = "founding_members"
    id: str = Field(primary_key=True)
    name: str = Field(sa_column=Column("name", String, nullable=False))
    title: str = Field(sa_column=Column("title", String, nullable=False))
    bio: str | None = Field(default=None, sa_column=Column("bio", Text, nullable=True))
    email: str | None = Field(default=None, sa_column=Column("email", String, nullable=True))
    phone: str | None = Field(default=None, sa_column=Column("phone", String, nullable=True))
    photo: str | None = Field(default=None, sa_column=Column("photo", Text, nullable=True))

class chapter_application(SQLModel, table=True):
    __tablename__ = "chapter_applications"
    id: UUID = Field(default_factory=uuid4, primary_key=True, index=True)
    user_id: UUID = Field(sa_column=Column("user_id", Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True))
    chapter_id: str = Field(sa_column=Column("chapter_id", String, nullable=False))
    chapter_name: str = Field(sa_column=Column("chapter_name", String, nullable=False))
    position_title: str = Field(sa_column=Column("position_title", String, nullable=False))
    motivation: str = Field(sa_column=Column("motivation", Text, nullable=False))
    status: str = Field(default="pending", sa_column=Column("status", String, nullable=False, default="pending"))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("created_at", DateTime(timezone=True), nullable=False))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("updated_at", DateTime(timezone=True), nullable=False))
    __table_args__ = (
        Index(
            "uq_chapter_applications_active_user_position",
            "user_id",
            "chapter_id",
            "position_title",
            unique=True,
            postgresql_where=text("status IN ('pending', 'under_review', 'accepted')"),
            sqlite_where=text("status IN ('pending', 'under_review', 'accepted')"),
        ),
    )

class chapter_directory(SQLModel, table=True):
    __tablename__ = "chapter_directory"
    id: str = Field(primary_key=True)
    chapters: list[dict[str, Any]] = Field(sa_column=Column("chapters", JSON, nullable=False))
    executives: list[dict[str, Any]] = Field(sa_column=Column("executives", JSON, nullable=False))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("updated_at", DateTime(timezone=True), nullable=False))
#---------FIN CONNECT MODELS---------#
class fin_connect_program(SQLModel, table=True):
    """A FIN Connect program card, written and switched on or off by admins."""
    __tablename__ = "fin_connect_programs"
    id: str = Field(sa_column=Column("id", String(64), primary_key=True))
    title: str = Field(sa_column=Column("title", String(200), nullable=False))
    tag: str = Field(sa_column=Column("tag", String(120), nullable=False))
    lecture: str = Field(sa_column=Column("lecture", Text, nullable=False))
    jobs: list[str] = Field(default_factory=list, sa_column=Column("jobs", JSON, nullable=False))
    people: list[str] = Field(default_factory=list, sa_column=Column("people", JSON, nullable=False))
    demand: str = Field(default="", sa_column=Column("demand", Text, nullable=False, default=""))
    sort_order: int = Field(default=0, sa_column=Column("sort_order", Integer, nullable=False, default=0))
    is_active: bool = Field(default=True, sa_column=Column("is_active", Boolean, nullable=False, default=True))
    updated_by: UUID | None = Field(default=None, sa_column=Column("updated_by", Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("created_at", DateTime(timezone=True), nullable=False))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("updated_at", DateTime(timezone=True), nullable=False))

class fin_connect_event(SQLModel, table=True):
    """A dated FIN Connect event card. Events in the "programs" area register for their program."""
    __tablename__ = "fin_connect_events"
    id: str = Field(sa_column=Column("id", String(64), primary_key=True))
    # "programs", "lab" or "partners": the FIN Connect window that shows the card.
    area: str = Field(sa_column=Column("area", String(16), nullable=False))
    program_id: str | None = Field(default=None, sa_column=Column("program_id", String(64), ForeignKey("fin_connect_programs.id"), nullable=True, index=True))
    icon: str = Field(sa_column=Column("icon", String(16), nullable=False))
    tone: str = Field(sa_column=Column("tone", String(16), nullable=False))
    event_date: date = Field(sa_column=Column("event_date", Date, nullable=False))
    title: str = Field(sa_column=Column("title", String(200), nullable=False))
    location: str = Field(sa_column=Column("location", String(200), nullable=False))
    body: str = Field(sa_column=Column("body", Text, nullable=False))
    is_active: bool = Field(default=True, sa_column=Column("is_active", Boolean, nullable=False, default=True))
    updated_by: UUID | None = Field(default=None, sa_column=Column("updated_by", Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("created_at", DateTime(timezone=True), nullable=False))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("updated_at", DateTime(timezone=True), nullable=False))

class fin_connect_registration(SQLModel, table=True):
    __tablename__ = "fin_connect_registrations"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(sa_column=Column("user_id", Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True))
    program_id: str = Field(sa_column=Column("program_id", String(64), nullable=False))
    # The event card the student registered from; "" when they registered from the program itself.
    event_id: str = Field(default="", sa_column=Column("event_id", String(64), nullable=False, default=""))
    phone: str = Field(sa_column=Column("phone", String(32), nullable=False))
    institution: str = Field(sa_column=Column("institution", String(200), nullable=False))
    chapter_city: str | None = Field(default=None, sa_column=Column("chapter_city", String(200), nullable=True))
    note: str | None = Field(default=None, sa_column=Column("note", Text, nullable=True))
    status: str = Field(default="pending", sa_column=Column("status", String(16), nullable=False, default="pending", index=True))
    decided_by: UUID | None = Field(default=None, sa_column=Column("decided_by", Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    decided_at: datetime | None = Field(default=None, sa_column=Column("decided_at", DateTime(timezone=True), nullable=True))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("created_at", DateTime(timezone=True), nullable=False))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("updated_at", DateTime(timezone=True), nullable=False))
    __table_args__ = (
        Index(
            "uq_fin_connect_registrations_active",
            "user_id",
            "program_id",
            "event_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'approved')"),
            sqlite_where=text("status IN ('pending', 'approved')"),
        ),
    )

class fin_connect_lab_application(SQLModel, table=True):
    """A student's application to join the FIN Developer Lab, waiting for staff to approve or reject it."""
    __tablename__ = "fin_connect_lab_applications"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(sa_column=Column("user_id", Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True))
    # The Lab cohort (a "lab" event card) the student applied from; "" for a general Lab application.
    event_id: str = Field(default="", sa_column=Column("event_id", String(64), nullable=False, default="", server_default=""))
    # One of LAB_TRACKS in Backend/core/fin_connect.py.
    track: str = Field(sa_column=Column("track", String(64), nullable=False))
    phone: str = Field(sa_column=Column("phone", String(32), nullable=False))
    institution: str = Field(sa_column=Column("institution", String(200), nullable=False))
    portfolio_url: str | None = Field(default=None, sa_column=Column("portfolio_url", String(500), nullable=True))
    note: str | None = Field(default=None, sa_column=Column("note", Text, nullable=True))
    status: str = Field(default="pending", sa_column=Column("status", String(16), nullable=False, default="pending", index=True))
    decided_by: UUID | None = Field(default=None, sa_column=Column("decided_by", Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    decided_at: datetime | None = Field(default=None, sa_column=Column("decided_at", DateTime(timezone=True), nullable=True))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("created_at", DateTime(timezone=True), nullable=False))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), sa_column=Column("updated_at", DateTime(timezone=True), nullable=False))
    __table_args__ = (
        # A student holds at most one pending or approved application per cohort (and one general one).
        Index(
            "uq_fin_connect_lab_applications_active",
            "user_id",
            "event_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'approved')"),
            sqlite_where=text("status IN ('pending', 'approved')"),
        ),
    )
