from datetime import datetime, timedelta, timezone
import logging
from secrets import randbelow, token_urlsafe
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials
from google.auth.exceptions import GoogleAuthError, TransportError
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from sqlalchemy import func, update
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from Backend.api.deps import bearer_scheme, can_manage_staff, get_current_user
from Backend.core.captcha import verify_turnstile
from Backend.core.config import settings
from Backend.core.audit import record_audit_event
from Backend.core.mailer import email_configured, send_email
from Backend.core.staff_access import staff_permissions
from Backend.core.two_factor import (
    decrypt_secret,
    encrypt_secret,
    hash_recovery_code,
    matching_step,
    new_recovery_codes,
    new_secret,
    setup_qr_code,
)
from Backend.core.login_risk import (
    LoginRisk,
    account_risk_key,
    get_login_risk,
    record_login_outcome,
    request_client_fingerprint,
    request_risk_keys,
)
from Backend.core.security import (
    create_access_token,
    create_refresh_token,
    create_staff_session,
    STAFF_SESSION_SECONDS,
    create_trusted_device_token,
    create_two_factor_challenge,
    email_code_matches,
    get_user_id_from_refresh_token,
    get_user_id_from_token,
    hash_one_time_secret,
    hash_password,
    verify_one_time_secret,
    two_factor_challenge_stage,
    unknown_account_hash,
    verify_password,
    verify_trusted_device_token,
)
from Backend.core.rate_limit import enforce_local_rate_limit, enforce_rate_limit
from Backend.database import get_session
from Database.models import admin_two_factor, audit_event, consent_log, password_reset, registration_verification, user
from Database.schemas import (
    AccessTokenResponse,
    ForgotPasswordRequest,
    GoogleLoginRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserResponse,
    VerificationStartResponse,
    VerifyEmailRequest,
)
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/auth", tags=["authentication"])
logger = logging.getLogger(__name__)
REFRESH_COOKIE_NAME = "fortune-intern-refresh-token"
RESEND_COOLDOWN = timedelta(seconds=60)
TWO_FACTOR_DAILY_FAILURES = 10


class StaffSessionRequest(BaseModel):
    password: str | None = Field(default=None, min_length=1, max_length=256)
    google_access_token: str | None = Field(default=None, min_length=1, max_length=4096)


@router.post("/staff-session")
def start_staff_session(
    payload: StaffSessionRequest,
    request: Request,
    account: user = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    if not can_manage_staff(account) and not staff_permissions(account):
        raise HTTPException(403, "Staff access is required")
    enforce_rate_limit(session, request, "staff-session", str(account.id),
                       ip_limit=100, identity_limit=8, window_seconds=900)
    if bool(payload.password) == bool(payload.google_access_token):
        raise HTTPException(422, "Choose one sign-in method")
    if payload.password:
        confirmed = account.password_hash is not None and verify_password(payload.password, account.password_hash)
    else:
        if not settings.google_client_id or not account.google_sub:
            raise HTTPException(403, "This account does not have Google staff sign-in")
        claims = _google_access_token_claims(payload.google_access_token)
        confirmed = claims.get("sub") == account.google_sub and claims.get("email_verified") is True
    if not confirmed:
        raise HTTPException(403, "Could not confirm your staff sign-in")
    if can_manage_staff(account):
        # Administrators can do everything, so a password or Google sign-in alone is not enough.
        two_factor = _locked_two_factor(session, account)
        if two_factor and two_factor.secret:
            return {"two_factor": "verify",
                    "challenge": create_two_factor_challenge(account.id, account.token_version, "verify")}
        # Someone who only knows the password must not be able to connect their own phone.
        session.commit()
        code = f"{randbelow(1_000_000):06d}"
        _send_two_factor_code(account.email, code)
        return {"two_factor": "email",
                "challenge": create_two_factor_challenge(account.id, account.token_version, "email", code)}
    return _open_staff_session(session, request, account)


def _open_staff_session(session: Session, request: Request, account: user, *, two_factor: bool = False) -> dict:
    record_audit_event(session, request, actor_id=account.id, action="auth.staff_session",
                       object_type="security", object_id=None)
    session.commit()
    return {"token": create_staff_session(account.id, account.token_version, two_factor=two_factor),
            "expires_in": STAFF_SESSION_SECONDS}


def _send_two_factor_code(email: str, code: str) -> None:
    if not email_configured():
        raise HTTPException(503, "Email delivery is not configured, so two-step sign-in cannot be set up")
    try:
        send_email({
            "from": settings.resend_from_email,
            "to": [email],
            "subject": "Your administrator setup code",
            "text": (
                f"Your code to set up two-step sign-in for Fortune Intern Network is {code}. "
                "It expires in 10 minutes.\n\n"
                "If you did not just sign in to the staff workspace, someone knows your password: change it now."
            ),
        })
    except Exception as error:
        logger.exception("Failed to send two-factor setup code")
        raise HTTPException(503, "We could not send your setup code. Please try again in a moment.") from error


def _send_two_factor_alert(email: str, event: str) -> None:
    """Best effort: a mail problem must not stop an administrator from signing in."""
    if not email_configured():
        logger.warning("Skipping two-factor alert: email is not configured")
        return
    try:
        send_email({
            "from": settings.resend_from_email,
            "to": [email],
            "subject": "Security alert for your administrator account",
            "text": (
                f"{event}\n\nIf this was you, there is nothing to do. If it was not you, reset your password "
                f"now at {settings.frontend_url}/login and tell the other administrators."
            ),
        })
    except Exception:
        logger.exception("Failed to send two-factor alert")


def _two_factor_failures_today(session: Session, account: user) -> int:
    return session.exec(select(func.count(audit_event.id)).where(
        audit_event.object_type == "security", audit_event.object_id == str(account.id),
        audit_event.action == "auth.two_factor", audit_event.result == "failure",
        audit_event.created_at > datetime.now(timezone.utc) - timedelta(days=1),
    )).one()


def _locked_two_factor(session: Session, account: user) -> admin_two_factor | None:
    """Locked until commit, so two requests at the same moment cannot use one code or restart a setup."""
    return session.exec(
        select(admin_two_factor).where(admin_two_factor.user_id == account.id)
        .with_for_update().execution_options(populate_existing=True)
    ).first()


def _start_two_factor_setup(session: Session, account: user, two_factor: admin_two_factor) -> dict:
    """The current authenticator keeps working until a code from the new one is entered."""
    secret = new_secret()
    two_factor.pending_secret = encrypt_secret(secret)
    two_factor.updated_at = datetime.now(timezone.utc)
    session.add(two_factor)
    return {
        "two_factor": "setup",
        "challenge": create_two_factor_challenge(account.id, account.token_version, "setup"),
        "secret": secret,
        "qr_code": setup_qr_code(secret, account.email),
    }


class TwoFactorRequest(BaseModel):
    challenge: str = Field(min_length=1, max_length=2048)
    code: str = Field(min_length=6, max_length=32)


@router.post("/staff-session/two-factor")
def finish_staff_session(
    payload: TwoFactorRequest,
    request: Request,
    account: user = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    if not can_manage_staff(account):
        raise HTTPException(403, "Administrator access required")
    enforce_rate_limit(session, request, "staff-two-factor", str(account.id),
                       ip_limit=100, identity_limit=8, window_seconds=900)
    stage = two_factor_challenge_stage(payload.challenge, account.id, account.token_version)
    two_factor = _locked_two_factor(session, account)
    if stage == "email":
        usable = not (two_factor and two_factor.secret)
    else:
        usable = bool(two_factor and (two_factor.pending_secret if stage == "setup" else two_factor.secret))
    if stage is None or not usable:
        raise HTTPException(403, detail={"code": "two_factor_restart", "message": "This sign-in expired. Please start again."})

    code = "".join(payload.code.split())
    # Short codes could be guessed over many days. Recovery codes are too long for that, so they still work.
    failures = _two_factor_failures_today(session, account)
    blocked = failures >= TWO_FACTOR_DAILY_FAILURES
    step = None
    if stage == "email":
        if not blocked and email_code_matches(payload.challenge, account.id, code):
            answer = _start_two_factor_setup(session, account, two_factor or admin_two_factor(user_id=account.id))
            try:
                session.commit()
            except IntegrityError:
                # A double click started this setup a moment earlier.
                session.rollback()
                raise HTTPException(409, "Please try again") from None
            return answer
    elif not blocked:
        secret = decrypt_secret(two_factor.pending_secret if stage == "setup" else two_factor.secret)
        # A new authenticator has no used codes yet.
        step = matching_step(secret, code, 0 if stage == "setup" else two_factor.last_step) if secret else None
    if step is not None:
        two_factor.last_step = step
        two_factor.updated_at = datetime.now(timezone.utc)
        recovery_codes = None
        if stage == "setup":
            recovery_codes = new_recovery_codes()
            two_factor.secret, two_factor.pending_secret = two_factor.pending_secret, None
            two_factor.recovery_hashes = [hash_recovery_code(value) for value in recovery_codes]
            record_audit_event(session, request, actor_id=account.id, action="auth.two_factor.enabled",
                               object_type="security", object_id=str(account.id))
        session.add(two_factor)
        answer = _open_staff_session(session, request, account, two_factor=True)
        if recovery_codes:
            _send_two_factor_alert(account.email, "An authenticator app was connected to your administrator account.")
            return {**answer, "recovery_codes": recovery_codes}
        return answer

    recovery_hash = hash_recovery_code(code)
    if stage == "verify" and recovery_hash in two_factor.recovery_hashes:
        # The phone is gone: this code is used up and a new authenticator must be connected.
        two_factor.recovery_hashes = [value for value in two_factor.recovery_hashes if value != recovery_hash]
        answer = _start_two_factor_setup(session, account, two_factor)
        record_audit_event(session, request, actor_id=account.id, action="auth.two_factor.recovery",
                           object_type="security", object_id=str(account.id))
        session.commit()
        _send_two_factor_alert(account.email, "A recovery code was used to sign in to your administrator account.")
        return answer

    if blocked:
        raise HTTPException(429, "Too many wrong codes in the last 24 hours. Use a recovery code, or try again later.")
    record_audit_event(session, request, actor_id=account.id, action="auth.two_factor",
                       object_type="security", object_id=str(account.id), result="failure",
                       context={"error_category": "invalid_code"})
    session.commit()
    if failures + 1 == TWO_FACTOR_DAILY_FAILURES:
        _send_two_factor_alert(account.email, "Someone who knows your password entered too many wrong sign-in codes. "
                               "App codes are blocked for up to 24 hours; recovery codes still work.")
    raise HTTPException(403, "That code is not correct. Check for the newest code and try again.")


class AccountDeletionRequest(BaseModel):
    confirmation: str = Field(min_length=1, max_length=20)


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def send_verification_email(email: str, code: str) -> None:
    if not email_configured():
        raise HTTPException(status_code=503, detail="Email verification is not configured")

    try:
        send_email({
            "from": settings.resend_from_email,
            "to": [email],
            "subject": "Verify your Fortune Intern Network account",
            "text": (
                f"Your Fortune Intern Network verification code is {code}. "
                f"It expires in {settings.verification_code_expire_minutes} minutes."
            ),
        })
    except Exception as error:
        logger.exception("Failed to send verification email")
        raise HTTPException(
            status_code=503,
            detail="We could not send your verification code. Please try again in a moment.",
        ) from error


def _send_code(session: Session, pending: registration_verification, code: str) -> None:
    try:
        send_verification_email(pending.email, code)
    except HTTPException:
        # No code went out, so do not make the student sit through the resend cooldown.
        pending.created_at = datetime.now(timezone.utc) - RESEND_COOLDOWN
        session.add(pending)
        session.commit()
        raise


def send_password_reset_email(email: str, token: str) -> None:
    if not email_configured():
        raise HTTPException(status_code=503, detail="Email delivery is not configured")

    query = urlencode({"email": email, "token": token})
    reset_link = f"{settings.frontend_url}/reset-password.html?{query}"
    try:
        send_email({
            "from": settings.resend_from_email,
            "to": [email],
            "subject": "Reset your Fortune Intern Network password",
            "text": (
                f"We received a request to reset your password. Use the link below to choose a new one:\n\n"
                f"{reset_link}\n\n"
                f"This link expires in {settings.password_reset_token_expire_minutes} minutes. "
                f"If you didn't request this, you can safely ignore this email."
            ),
        })
    except Exception as error:
        logger.exception("Failed to send password reset email")
        raise HTTPException(status_code=503, detail="Unable to send password reset email") from error


def serialize_user(account: user) -> UserResponse:
    return UserResponse(id=str(account.id), name=account.name, email=account.email, is_admin=account.is_admin, staff_permissions=staff_permissions(account))


# The website passes /api/auth on to this API (Frontend/vercel.json), so the browser sees one site:
# the cookie works in Safari, and "strict" keeps other websites from using it.
def _set_refresh_cookie(
    response: Response,
    account: user,
    remember_me: bool = False,
) -> None:
    is_secure = settings.environment != "development"
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=create_refresh_token(
            account.id,
            account.token_version,
            remember_me,
        ),
        max_age=(
            settings.refresh_token_expire_days * 24 * 60 * 60
            if remember_me
            else None
        ),
        httponly=True,
        secure=is_secure,
        samesite="strict",
        path="/api/auth",
    )


def _clear_refresh_cookie(response: Response) -> None:
    is_secure = settings.environment != "development"
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        httponly=True,
        secure=is_secure,
        samesite="strict",
        path="/api/auth",
    )


def create_auth_response(
    account: user,
    client_fingerprint: str,
    response: Response,
    remember_me: bool = False,
) -> TokenResponse:
    _set_refresh_cookie(response, account, remember_me)
    return TokenResponse(
        access_token=create_access_token(account.id, account.token_version),
        token_type="bearer",
        user=serialize_user(account),
        device_token=create_trusted_device_token(account.email, client_fingerprint),
    )


def validate_email(email: str) -> str:
    normalized_email = email.strip().lower()
    if "@" not in normalized_email:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A valid email address is required",
        )
    return normalized_email


def _record_consents(
    session: Session,
    account: user,
    *,
    terms_accepted_at: datetime,
    privacy_accepted_at: datetime,
) -> None:
    account.terms_accepted_at = terms_accepted_at
    account.privacy_accepted_at = privacy_accepted_at
    session.add_all(
        [
            consent_log(
                account_id=account.id,
                consent_type="terms",
                accepted_at=terms_accepted_at,
            ),
            consent_log(
                account_id=account.id,
                consent_type="privacy",
                accepted_at=privacy_accepted_at,
            ),
        ]
    )


@router.post("/login", response_model=TokenResponse)
def login(
    credentials: LoginRequest,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
):
    email = validate_email(credentials.email)
    client_ip = request.client.host if request.client else "unknown"
    fingerprint = request_client_fingerprint(request)
    trusted_device = verify_trusted_device_token(
        credentials.trusted_device_token,
        email,
        fingerprint,
    )
    challenged = False

    def challenge() -> None:
        # A token works once, so a login is challenged at most once.
        nonlocal challenged
        if not trusted_device and not challenged:
            verify_turnstile(credentials.captcha_token, client_ip)
            challenged = True

    enforce_rate_limit(
        session, request, "login", f"{email}:{client_ip}",
        ip_limit=500,
        identity_limit=10,
        window_seconds=60,
        identity_window_seconds=900,
        # A busy campus network gets a security check instead of being locked out.
        on_ip_limit=challenge,
    )
    # The account itself is watched too, so guesses spread over many addresses are noticed.
    risk_keys = (*request_risk_keys(request, fingerprint), account_risk_key(email))
    risk = get_login_risk(session, risk_keys)
    # Give the database connection back during slow work (security check, password check).
    session.commit()
    if risk.medium or risk.high:
        challenge()

    account = session.exec(select(user).where(user.email == email)).first()
    session.commit()
    # Do the same slow check for unknown emails, so the reply time does not reveal who has an account.
    stored_hash = account.password_hash if account and account.password_hash else None
    password_matches = verify_password(credentials.password, stored_hash or unknown_account_hash())
    if not account or not stored_hash or not password_matches:
        record_login_outcome(session, risk_keys, failed=True)
        next_risk = LoginRisk(
            attempts=risk.attempts + 1,
            failures=risk.failures + 1,
        )
        if (
            (not risk.medium and next_risk.medium)
            or (not risk.high and next_risk.high)
        ):
            logger.warning(
                "login cohort now requires an additional verification step",
                extra={
                    "auth_action": "login",
                    "source_ip": client_ip,
                    "risk_attempts": next_risk.attempts,
                    "risk_failures": next_risk.failures,
                },
            )
        record_audit_event(session, request, actor_id=account.id if account else None, action="auth.login",
                           object_type="security", object_id=None, result="failure",
                           context={"error_category": "invalid_credentials"})
        session.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    record_login_outcome(session, risk_keys, failed=False)
    if account.is_suspended:
        logger.warning(
            "suspended account login rejected",
            extra={
                "auth_action": "login",
                "source_ip": request.client.host if request.client else None,
            },
        )
        record_audit_event(session, request, actor_id=account.id, action="auth.login",
                           object_type="security", object_id=str(account.id), result="rejected",
                           context={"error_category": "account_suspended"})
        session.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account suspended")
    if account.deletion_requested_at is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is scheduled for deletion",
        )

    record_audit_event(session, request, actor_id=account.id, action="auth.login",
                       object_type="security", object_id=str(account.id))
    session.commit()
    return create_auth_response(
        account,
        fingerprint,
        response,
        credentials.remember_me,
    )


@router.post("/refresh", response_model=AccessTokenResponse)
def refresh_access_token(
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
):
    refresh_token = request.cookies.get(REFRESH_COOKIE_NAME)
    if not refresh_token:
        _clear_refresh_cookie(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token is required",
        )

    try:
        account_id, token_version, remember_me = get_user_id_from_refresh_token(refresh_token)
    except HTTPException:
        _clear_refresh_cookie(response)
        raise

    account = session.get(user, account_id)
    if (
        not account
        or account.is_suspended
        or account.deletion_requested_at is not None
        or account.token_version != token_version
    ):
        _clear_refresh_cookie(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has expired",
        )

    # Per account only: every page load comes here, and a whole campus can share one address.
    enforce_local_rate_limit("token-refresh", str(account.id), limit=60, window_seconds=60)
    _set_refresh_cookie(response, account, remember_me)
    return AccessTokenResponse(
        access_token=create_access_token(account.id, account.token_version),
        token_type="bearer",
        remember_me=remember_me,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: Session = Depends(get_session),
):
    """End every session of this account, so a copied token stops working too."""
    _clear_refresh_cookie(response)
    try:
        refresh_token = request.cookies.get(REFRESH_COOKIE_NAME)
        if refresh_token:
            account_id, token_version, _ = get_user_id_from_refresh_token(refresh_token)
        else:
            account_id, token_version = get_user_id_from_token(credentials)
    except HTTPException:
        pass  # Nothing valid to end.
    else:
        # An old token must not end sessions started after it was cancelled.
        session.execute(
            update(user).where(user.id == account_id, user.token_version == token_version)
            .values(token_version=user.token_version + 1)
        )
        session.commit()
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


GOOGLE_TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"


def _google_access_token_claims(access_token: str) -> dict:
    """Verify an access token from the custom Google button and return its user claims.

    The token must have been issued to this app's client ID; a token issued to any
    other app is rejected, so it cannot be replayed here.
    """
    try:
        with httpx.Client(timeout=10) as client:
            info = client.post(GOOGLE_TOKENINFO_URL, data={"access_token": access_token})
            if info.status_code != 200:
                raise HTTPException(status_code=401, detail="Invalid Google credential")
            token_info = info.json()
            if token_info.get("aud") != settings.google_client_id:
                raise HTTPException(status_code=401, detail="Invalid Google credential")
            profile = client.get(
                GOOGLE_USERINFO_URL,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if profile.status_code != 200:
                raise HTTPException(status_code=401, detail="Invalid Google credential")
            claims = profile.json()
    except (httpx.HTTPError, ValueError) as error:
        raise HTTPException(status_code=503, detail="Google sign-in is temporarily unavailable") from error
    if not isinstance(claims, dict) or claims.get("sub") != token_info.get("sub"):
        raise HTTPException(status_code=401, detail="Invalid Google credential")
    return claims


@router.post("/google", response_model=TokenResponse)
def google_login(
    payload: GoogleLoginRequest,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
):
    client_ip = request.client.host if request.client else "unknown"
    enforce_rate_limit(
        session, request, "google-login", client_ip,
        ip_limit=settings.auth_ip_limit,
        identity_limit=settings.auth_ip_limit,
        window_seconds=60,
    )
    if not settings.google_client_id:
        raise HTTPException(status_code=503, detail="Google sign-in is not configured")

    if payload.access_token is not None:
        claims = _google_access_token_claims(payload.access_token)
    else:
        try:
            claims = id_token.verify_oauth2_token(
                payload.credential,
                google_requests.Request(),
                settings.google_client_id,
            )
        except TransportError as error:
            raise HTTPException(status_code=503, detail="Google sign-in is temporarily unavailable") from error
        except (ValueError, GoogleAuthError) as error:
            raise HTTPException(status_code=401, detail="Invalid Google credential") from error

    subject = claims.get("sub")
    email_claim = claims.get("email")
    if (
        not isinstance(subject, str)
        or not isinstance(email_claim, str)
        or claims.get("email_verified") is not True
    ):
        raise HTTPException(status_code=401, detail="Google account has no verified email")

    email = validate_email(email_claim)
    enforce_rate_limit(
        session, request, "google-login-email", email,
        ip_limit=settings.auth_ip_limit,
        identity_limit=10,
        window_seconds=60,
        identity_window_seconds=900,
    )
    account = session.exec(select(user).where(user.google_sub == subject)).first()
    if not account:
        account = session.exec(select(user).where(user.email == email)).first()
        if account:
            if account.google_sub and account.google_sub != subject:
                raise HTTPException(status_code=409, detail="This email is linked to another Google account")
            account.google_sub = subject
        else:
            if not payload.terms_accepted or not payload.privacy_accepted:
                raise HTTPException(
                    status_code=422,
                    detail="You must accept the Terms and Conditions and Privacy Policy to create an account",
                )
            name = claims.get("name")
            if not isinstance(name, str) or not name.strip():
                name = email.partition("@")[0]
            accepted_at = datetime.now(timezone.utc)
            account = user(
                name=name.strip(),
                email=email,
                password_hash=None,
                google_sub=subject,
                terms_accepted_at=accepted_at,
                privacy_accepted_at=accepted_at,
            )
            session.add(account)
            _record_consents(
                session,
                account,
                terms_accepted_at=accepted_at,
                privacy_accepted_at=accepted_at,
            )
    if account.deletion_requested_at is not None:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is scheduled for deletion",
        )

    session.add(account)
    record_audit_event(session, request, actor_id=account.id, action="auth.google.login",
                       object_type="security", object_id=str(account.id),
                       result="rejected" if account.is_suspended else "success")
    try:
        session.commit()
    except IntegrityError:
        # A double click created or linked the same account a moment earlier: use that one.
        session.rollback()
        account = session.exec(select(user).where(user.google_sub == subject)).first()
        if account is None:
            raise HTTPException(status_code=409, detail="Please try signing in again") from None
    session.refresh(account)
    if account.is_suspended:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account suspended")
    return create_auth_response(
        account,
        request_client_fingerprint(request),
        response,
        payload.remember_me,
    )


@router.post("/register", response_model=VerificationStartResponse, status_code=status.HTTP_202_ACCEPTED)
def register(
    credentials: RegisterRequest,
    request: Request,
    session: Session = Depends(get_session),
):
    if not credentials.terms_accepted or not credentials.privacy_accepted:
        raise HTTPException(
            status_code=422,
            detail="You must accept the Terms and Conditions and Privacy Policy to create an account",
        )
    email = validate_email(credentials.email)
    client_ip = request.client.host if request.client else None
    enforce_rate_limit(
        session, request, "register", email,
        ip_limit=500,
        identity_limit=5,
        window_seconds=60,
        identity_window_seconds=3600,
        on_ip_limit=lambda: verify_turnstile(credentials.captcha_token, client_ip),
    )
    name = credentials.name.strip()
    if len(name) < 2:
        raise HTTPException(status_code=422, detail="Your name is required")
    if len(credentials.password) < 8:
        raise HTTPException(
            status_code=422,
            detail="Password must be at least 8 characters",
        )
    if session.exec(select(user).where(user.email == email)).first():
        return VerificationStartResponse(
            message="Verification code sent",
            email=email,
        )

    accepted_at = datetime.now(timezone.utc)
    code = f"{randbelow(1_000_000):06d}"
    pending_registration = session.exec(
        select(registration_verification).where(registration_verification.email == email)
    ).first()
    if not pending_registration:
        pending_registration = registration_verification(
            name=name,
            email=email,
            password_hash=hash_password(credentials.password),
            code_hash=hash_one_time_secret(code, "registration-code"),
            terms_accepted_at=accepted_at,
            privacy_accepted_at=accepted_at,
            failed_attempts=0,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=settings.verification_code_expire_minutes),
        )
    else:
        pending_registration.name = name
        pending_registration.password_hash = hash_password(credentials.password)
        pending_registration.code_hash = hash_one_time_secret(code, "registration-code")
        pending_registration.terms_accepted_at = accepted_at
        pending_registration.privacy_accepted_at = accepted_at
        pending_registration.failed_attempts = 0
        pending_registration.expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.verification_code_expire_minutes)
        pending_registration.created_at = datetime.now(timezone.utc)

    session.add(pending_registration)
    try:
        session.commit()
    except IntegrityError:
        # A double click already started this registration and sent its code.
        session.rollback()
    else:
        _send_code(session, pending_registration, code)
    return VerificationStartResponse(
        message="Verification code sent",
        email=email,
    )


@router.post("/resend-verification", response_model=MessageResponse, status_code=status.HTTP_202_ACCEPTED)
def resend_verification(
    payload: ResendVerificationRequest,
    request: Request,
    session: Session = Depends(get_session),
):
    email = validate_email(payload.email)
    enforce_rate_limit(
        session, request, "resend-verification", email,
        ip_limit=500,
        identity_limit=5,
        window_seconds=60,
        identity_window_seconds=3600,
    )
    response = MessageResponse(message="If a pending registration exists, a new code has been sent")
    pending_registration = session.exec(
        select(registration_verification).where(registration_verification.email == email)
    ).first()
    if not pending_registration:
        return response

    now = datetime.now(timezone.utc)
    cooldown_ends = _as_utc(pending_registration.created_at) + RESEND_COOLDOWN
    if cooldown_ends > now:
        return response

    code = f"{randbelow(1_000_000):06d}"
    pending_registration.code_hash = hash_one_time_secret(code, "registration-code")
    pending_registration.failed_attempts = 0
    pending_registration.expires_at = now + timedelta(minutes=settings.verification_code_expire_minutes)
    pending_registration.created_at = now
    session.add(pending_registration)
    session.commit()
    _send_code(session, pending_registration, code)
    return response


@router.post("/verify-email", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def verify_email(
    payload: VerifyEmailRequest,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
):
    email = validate_email(payload.email)
    enforce_rate_limit(
        session, request, "verify-email", email,
        ip_limit=1000,
        identity_limit=10,
        window_seconds=60,
        identity_window_seconds=900,
    )
    pending_registration = session.exec(
        select(registration_verification).where(registration_verification.email == email)
    ).first()
    if not pending_registration:
        raise HTTPException(status_code=400, detail="No pending registration was found for this email")

    if _as_utc(pending_registration.expires_at) <= datetime.now(timezone.utc):
        # Keep the registration: "Resend code" needs it. Daily maintenance removes abandoned ones.
        raise HTTPException(status_code=400, detail="This code has expired. Choose Resend code to get a new one.")

    if pending_registration.failed_attempts >= settings.verification_code_max_attempts:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many incorrect codes. Request a new verification code.",
        )

    if not verify_one_time_secret(
        payload.code.strip(),
        pending_registration.code_hash,
        "registration-code",
    ):
        pending_registration.failed_attempts += 1
        session.add(pending_registration)
        session.commit()
        if pending_registration.failed_attempts >= settings.verification_code_max_attempts:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many incorrect codes. Request a new verification code.",
            )
        raise HTTPException(status_code=400, detail="Invalid verification code")

    if (
        pending_registration.terms_accepted_at is None
        or pending_registration.privacy_accepted_at is None
    ):
        session.delete(pending_registration)
        session.commit()
        raise HTTPException(
            status_code=400,
            detail="Restart registration and accept the current Terms and Privacy Policy",
        )

    if session.exec(select(user).where(user.email == email)).first():
        session.delete(pending_registration)
        session.commit()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists")

    account = user(
        name=pending_registration.name,
        email=pending_registration.email,
        password_hash=pending_registration.password_hash,
        terms_accepted_at=pending_registration.terms_accepted_at,
        privacy_accepted_at=pending_registration.privacy_accepted_at,
    )
    session.add(account)
    _record_consents(
        session,
        account,
        terms_accepted_at=pending_registration.terms_accepted_at,
        privacy_accepted_at=pending_registration.privacy_accepted_at,
    )
    session.delete(pending_registration)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        ) from error
    session.refresh(account)
    return create_auth_response(account, request_client_fingerprint(request), response)


@router.post("/forgot-password", response_model=MessageResponse)
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    session: Session = Depends(get_session),
):
    email = validate_email(payload.email)
    enforce_rate_limit(
        session, request, "forgot-password", email,
        ip_limit=500,
        identity_limit=5,
        window_seconds=60,
        identity_window_seconds=3600,
    )
    generic_response = MessageResponse(
        message="If an account with that email exists, a password reset link has been sent"
    )

    account = session.exec(select(user).where(user.email == email)).first()
    if not account:
        return generic_response

    pending_resets = session.exec(
        select(password_reset).where(password_reset.user_id == account.id, password_reset.used == False)  # noqa: E712
    ).all()
    for pending_reset in pending_resets:
        pending_reset.used = True
        session.add(pending_reset)

    token = token_urlsafe(32)
    reset_request = password_reset(
        user_id=account.id,
        token_hash=hash_one_time_secret(token, "password-reset"),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=settings.password_reset_token_expire_minutes),
    )
    session.add(reset_request)
    record_audit_event(session, request, actor_id=None, action="auth.password_reset.request",
                       object_type="security", object_id=str(account.id))
    session.commit()
    send_password_reset_email(email, token)
    return generic_response


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    session: Session = Depends(get_session),
):
    email = validate_email(payload.email)
    enforce_rate_limit(
        session, request, "reset-password", email,
        ip_limit=500,
        identity_limit=10,
        window_seconds=60,
        identity_window_seconds=900,
    )
    if len(payload.new_password) < 8:
        raise HTTPException(status_code=422, detail="Password must be at least 8 characters")

    account = session.exec(select(user).where(user.email == email)).first()
    if not account:
        raise HTTPException(status_code=400, detail="Invalid or expired password reset link")

    candidates = session.exec(
        select(password_reset)
        .where(password_reset.user_id == account.id, password_reset.used == False)  # noqa: E712
        .order_by(password_reset.created_at.desc())
    ).all()
    matching_reset = next(
        (
            candidate
            for candidate in candidates
            if verify_one_time_secret(
                payload.token,
                candidate.token_hash,
                "password-reset",
            )
        ),
        None,
    )
    if not matching_reset or matching_reset.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Invalid or expired password reset link")

    account.password_hash = hash_password(payload.new_password)
    account.updated_at = datetime.now(timezone.utc)
    account.token_version += 1
    matching_reset.used = True
    session.add(account)
    session.add(matching_reset)
    record_audit_event(session, request, actor_id=account.id, action="auth.password_reset.complete",
                       object_type="security", object_id=str(account.id))
    session.commit()
    return MessageResponse(message="Password has been reset successfully")


@router.get("/me", response_model=UserResponse)
def me(account: user = Depends(get_current_user)):
    return serialize_user(account)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    payload: AccountDeletionRequest,
    request: Request,
    account: user = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    if payload.confirmation != "delete":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail='Type "delete" to confirm account deletion',
        )

    now = datetime.now(timezone.utc)
    account.deletion_requested_at = now
    account.updated_at = now
    account.token_version += 1
    session.add(account)
    record_audit_event(
        session,
        request,
        actor_id=account.id,
        action="account.delete",
        object_type="user",
        object_id=None,
    )
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
