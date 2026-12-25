from Database.opportunity_schemas import CareerPreferences, OpportunityDetails, StudentUpdate

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=1024)
    captcha_token: str | None = Field(default=None, max_length=8192)
    trusted_device_token: str | None = Field(default=None, max_length=8192)
    remember_me: bool = False


class GoogleLoginRequest(BaseModel):
    # One of: an ID token from Google's own button, or an access token from a custom button.
    credential: str | None = Field(default=None, min_length=1, max_length=8192)
    access_token: str | None = Field(default=None, min_length=1, max_length=8192)
    terms_accepted: bool = False
    privacy_accepted: bool = False
    remember_me: bool = False

    @model_validator(mode="after")
    def require_one_token(self):
        if (self.credential is None) == (self.access_token is None):
            raise ValueError("Provide either credential or access_token")
        return self


class RegisterRequest(BaseModel):
    name: str
    email: str
    password: str
    captcha_token: str | None = Field(default=None, max_length=8192)
    terms_accepted: bool = False
    privacy_accepted: bool = False


class VerificationStartResponse(BaseModel):
    message: str
    email: str


class VerifyEmailRequest(BaseModel):
    email: str
    code: str


class ForgotPasswordRequest(BaseModel):
    email: str


class ResetPasswordRequest(BaseModel):
    email: str
    token: str
    new_password: str


class ResendVerificationRequest(BaseModel):
    email: str


class MessageResponse(BaseModel):
    message: str


class UserResponse(BaseModel):
    id: str
    name: str
    email: str
    is_admin: bool = False
    staff_permissions: list[str] = Field(default_factory=list)


class FoundingMemberResponse(BaseModel):
    id: str
    name: str
    title: str
    bio: str | None = None
    email: str | None = None
    phone: str | None = None
    photo: str | None = None


class FoundingMemberUpdate(BaseModel):
    name: str = Field(max_length=200)
    title: str = Field(min_length=1, max_length=200)
    bio: str = Field(default="", max_length=4000)
    email: str = Field(default="", max_length=254)
    phone: str = Field(default="", max_length=100)
    photo: str | None = Field(default=None, max_length=2_000_000)


class ChapterApplicationCreateRequest(BaseModel):
    chapter_id: str = Field(min_length=1, max_length=80)
    chapter_name: str = Field(min_length=1, max_length=200)
    position_title: str = Field(min_length=1, max_length=200)
    motivation: str = Field(min_length=20, max_length=4000)

    @field_validator("chapter_id", "chapter_name", "position_title", "motivation")
    @classmethod
    def require_non_whitespace(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("This field cannot be blank")
        return normalized


class ChapterApplicationStatusUpdate(BaseModel):
    status: Literal["pending", "under_review", "accepted", "rejected"]


class ChapterApplicationResponse(BaseModel):
    id: str
    chapter_id: str
    chapter_name: str
    position_title: str
    motivation: str
    status: str
    created_at: str
    updated_at: str
    applicant_name: str | None = None
    applicant_email: str | None = None


class WorkStudyCreateRequest(BaseModel):
    applicant_name: str = Field(min_length=1, max_length=200)
    date_of_birth: str = Field(min_length=1, max_length=10)
    phone: str = Field(min_length=1, max_length=40)
    institution: str = Field(min_length=1, max_length=200)
    chapter: str = Field(min_length=1, max_length=200)
    preferred_role: Literal["tutoring", "event_logistics", "departmental_support", "insurance", "retail", "administration"]
    availability: Literal["evenings", "weekends", "evenings_weekends", "weekdays"]
    weekly_hours: Literal["4-6", "7-10", "11-15"]
    consent: Literal[True]

    @field_validator("applicant_name", "phone", "institution", "chapter")
    @classmethod
    def require_non_whitespace(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be blank")
        return value


class WorkStudyResponse(BaseModel):
    id: UUID
    applicant_name: str
    email: str
    phone: str
    institution: str
    chapter: str
    preferred_role: str
    availability: str
    weekly_hours: str
    consented_at: datetime
    created_at: datetime
    requires_minor_review: bool


class ChapterRecord(BaseModel):
    notes: str = Field(default="", max_length=4000)
    id: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=200)
    inst: str = Field(min_length=1, max_length=300)
    city: str = Field(default="", max_length=100)
    region: str = Field(default="", max_length=100)
    type: str = Field(min_length=1, max_length=100)


class ChapterExecutiveRecord(BaseModel):
    id: str = Field(min_length=1, max_length=100)
    name: str = Field(default="", max_length=200)
    role: str = Field(min_length=1, max_length=200)
    chapter: str = Field(min_length=1, max_length=80)
    status: Literal["seat", "active"] = "seat"
    email: str = Field(default="", max_length=254)
    phone: str = Field(default="", max_length=100)
    bio: str = Field(default="", max_length=4000)
    resp: list[str] = Field(default_factory=list, max_length=30)
    photo: str | None = Field(default=None, max_length=2_000_000)

    @field_validator("photo")
    @classmethod
    def allow_jpeg_data_urls_only(cls, value: str | None) -> str | None:
        if value is not None and not value.startswith("data:image/jpeg;base64,"):
            raise ValueError("Chapter photos must be compressed JPEG data URLs")
        return value


class ChapterDirectoryUpdate(BaseModel):
    expected_version: str | None = Field(default=None, max_length=40)
    chapters: list[ChapterRecord] = Field(min_length=1, max_length=100)
    executives: list[ChapterExecutiveRecord] = Field(max_length=1500)


class ChapterDirectoryResponse(BaseModel):
    chapters: list[ChapterRecord]
    executives: list[ChapterExecutiveRecord]
    updated_at: str


class AdminUserResponse(UserResponse):
    is_admin: bool
    is_suspended: bool


class ProfileExperience(BaseModel):
    role: str
    organization: str
    period: str
    description: str


class ProfileResponse(BaseModel):
    career: CareerPreferences = Field(default_factory=CareerPreferences)
    id: str
    user_id: str
    bio: str | None = None
    profile_picture: str | None = None
    student_index_number: str | None = None
    qualification_type: str | None = None
    major: str | None = None
    graduation_year: int | None = None
    university: str | None = None
    course: str | None = None
    year_of_study: int | None = None
    skills: str | None = None
    experience: list["ProfileExperience"] = Field(default_factory=list)
    cgpa: float | None = None
    cgpa_scale: float | None = None
    phone_number: str | None = None
    location: str | None = None
    email_notifications: bool = True
    sms_notifications: bool = False
    opportunity_alerts: bool = True


class ProfileUpdateRequest(BaseModel):
    career: CareerPreferences | None = None
    bio: str | None = None
    profile_picture: str | None = None
    student_index_number: str | None = Field(default=None, max_length=100)
    qualification_type: str | None = Field(default=None, max_length=100)
    major: str | None = None
    graduation_year: int | None = None
    university: str | None = None
    course: str | None = None
    year_of_study: int | None = None
    skills: str | None = None
    experience: list["ProfileExperience"] | None = None
    cgpa: float | None = Field(default=None, ge=0)
    cgpa_scale: float | None = Field(default=None, gt=0)
    phone_number: str | None = None
    location: str | None = None
    email_notifications: bool = True
    sms_notifications: bool = False
    opportunity_alerts: bool = True


class EducationRecordCreateRequest(BaseModel):
    institution: str = Field(min_length=1, max_length=255)
    qualification: str = Field(min_length=1, max_length=100)
    programme: str = Field(min_length=1, max_length=255)
    start_year: int | None = Field(default=None, ge=1900, le=2100)
    end_year: int | None = Field(default=None, ge=1900, le=2100)
    is_current: bool = False
    cgpa: float | None = Field(default=None, ge=0)
    cgpa_scale: float | None = Field(default=None, gt=0)
    student_index_number: str | None = Field(default=None, max_length=100)


class EducationRecordUpdateRequest(BaseModel):
    institution: str | None = Field(default=None, min_length=1, max_length=255)
    qualification: str | None = Field(default=None, min_length=1, max_length=100)
    programme: str | None = Field(default=None, min_length=1, max_length=255)
    start_year: int | None = Field(default=None, ge=1900, le=2100)
    end_year: int | None = Field(default=None, ge=1900, le=2100)
    is_current: bool | None = None
    cgpa: float | None = Field(default=None, ge=0)
    cgpa_scale: float | None = Field(default=None, gt=0)
    student_index_number: str | None = Field(default=None, max_length=100)


class EducationRecordResponse(BaseModel):
    id: str
    institution: str
    qualification: str
    programme: str
    start_year: int | None = None
    end_year: int | None = None
    is_current: bool
    cgpa: float | None = None
    cgpa_scale: float | None = None
    student_index_number: str | None = None
    created_at: str
    updated_at: str


class ProfileDocumentResponse(BaseModel):
    id: str
    filename: str
    content_type: str | None = None
    file_size: int
    created_at: str


class ApplicationCreateRequest(BaseModel):
    program_name: str


class ProgramResponse(BaseModel):
    id: str
    name: str
    description: str
    company: str
    category: str
    status: str
    location: str
    duration: str
    skills: list[str]
    deadline: str | None = None
    cycle_closed_at: str | None = None
    opportunity: OpportunityDetails = Field(default_factory=OpportunityDetails)
    application_fee_minor: int = 500


class AdminProgramCreateRequest(BaseModel):
    name: str
    description: str = ""
    company: str = "Fortune Intern Network"
    category: str = "Internship"
    status: str = "open"
    location: str = "Remote"
    duration: str = "3 months"
    skills: list[str] = []
    deadline: str | None = None


    opportunity: OpportunityDetails | None = None


class AdminProgramUpdateRequest(AdminProgramCreateRequest):
    pass


class ApplicationResponse(BaseModel):
    id: str
    user_id: str
    program_id: str | None
    program_name: str
    status: str
    resume_filename: str | None = None
    documents_sent: bool = False
    placement_files_available: bool = False
    supervisor_assessment_filename: str | None = None
    certificate_approved: bool = False
    internship_start_date: date | None = None
    internship_end_date: date | None = None
    applicant_name: str | None = None
    gender: str | None = None
    student_index_number: str | None = None
    year_of_study: str | None = None
    suggested_company: str | None = None
    requires_minor_review: bool = False
    applicant_institution: str | None = None
    applicant_course: str | None = None
    applicant_contact: str | None = None
    host_company_name: str | None = None
    host_company_address: str | None = None
    created_at: str


    student_update: StudentUpdate | None = None
    document_request: str | None = None
    response_by: date | None = None
    updated_at: str | None = None


class AdminApplicationResponse(ApplicationResponse):
    reviewer_id: UUID | None = None
    reviewer_name: str | None = None
    review_due_date: date | None = None
    document_request: str | None = None


class AdminReviewUpdate(BaseModel):
    reviewer_id: UUID | None = None
    review_due_date: date | None = None
    document_request: str | None = Field(default=None, max_length=500)


    student_update: StudentUpdate | None = None


class ApplicationStatusHistoryResponse(BaseModel):
    previous_status: str | None = None
    new_status: str
    created_at: str


class AdminApplicationStatusHistoryResponse(ApplicationStatusHistoryResponse):
    reason: str | None = None


class LetterVerificationResponse(BaseModel):
    valid: bool
    reference: str
    applicant_name: str
    company_name: str


class AdminApplicationStatusRequest(BaseModel):
    status: str
    reason: Literal["eligibility_confirmed", "placement_confirmed", "incomplete_information", "eligibility_requirements", "capacity", "other"] | None = None


class AdminCertificateApprovalRequest(BaseModel):
    internship_start_date: date
    internship_end_date: date


class AnnouncementCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    content: str = Field(min_length=1, max_length=8000)
    target_university: str | None = Field(default=None, max_length=180)
    category: Literal["payments", "refund", "system", "general"] = "general"
    audience: Literal["all", "university", "students", "program", "application_status"] = "all"
    target: str | None = Field(default=None, max_length=180)
    student_ids: list[UUID] = Field(default_factory=list, max_length=50)


class AnnouncementResponse(BaseModel):
    id: str
    title: str
    content: str
    created_at: str
    target_university: str | None = None
    category: str = "general"
    audience_label: str | None = None
    emails_pending: int = 0


class DashboardApplication(BaseModel):
    id: str
    program_name: str
    status: str
    created_at: str


class DashboardResponse(BaseModel):
    profile_completion: int
    total_applications: int
    active_applications: int
    interviews: int
    accepted_applications: int
    rejected_applications: int
    open_programs: int
    next_deadline: str | None = None
    recent_applications: list[DashboardApplication]


class NotificationResponse(BaseModel):
    id: str
    message: str
    target_type: str | None = None
    target_id: str | None = None
    read: bool
    created_at: str


class NotificationPreferencesResponse(BaseModel):
    email_notifications: bool
    sms_notifications: bool
    opportunity_alerts: bool


class NotificationPreferencesUpdateRequest(BaseModel):
    email_notifications: bool = True
    sms_notifications: bool = False
    opportunity_alerts: bool = True


class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    user: UserResponse
    device_token: str | None = None


class AccessTokenResponse(BaseModel):
    access_token: str
    token_type: str
    remember_me: bool = False