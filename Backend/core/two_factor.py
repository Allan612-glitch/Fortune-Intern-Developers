"""Authenticator app codes (TOTP, RFC 6238) and recovery codes for administrators."""
import base64
import hmac
from hashlib import sha256
from secrets import token_bytes, token_hex
from time import time
from urllib.parse import quote, urlencode

from cryptography.fernet import Fernet, InvalidToken
from reportlab.graphics.barcode.qr import QrCodeWidget

from Backend.core.config import settings
from Backend.core.security import hash_one_time_secret

ISSUER = "Fortune Intern"
STEP_SECONDS = 30
RECOVERY_CODE_COUNT = 8
RECOVERY_PURPOSE = "two-factor-recovery"


def new_secret() -> str:
    return base64.b32encode(token_bytes(20)).decode()


def _cipher() -> Fernet:
    key = hmac.new(settings.jwt_secret.encode(), b"two-factor-secret", sha256).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt_secret(secret: str) -> str:
    return _cipher().encrypt(secret.encode()).decode()


def decrypt_secret(stored: str) -> str | None:
    """None when JWT_SECRET changed since the secret was saved."""
    try:
        return _cipher().decrypt(stored.encode()).decode()
    except InvalidToken:
        return None


def totp_code(secret: str, step: int) -> str:
    digest = hmac.new(base64.b32decode(secret), step.to_bytes(8, "big"), "sha1").digest()
    offset = digest[-1] & 0x0F
    number = int.from_bytes(digest[offset:offset + 4], "big") & 0x7FFFFFFF
    return f"{number % 1_000_000:06d}"


def matching_step(secret: str, code: str, last_step: int) -> int | None:
    """The time step this code belongs to. Codes up to last_step were already used."""
    current = int(time()) // STEP_SECONDS
    # One step either side allows for a phone clock that is slightly off.
    for step in (current - 1, current, current + 1):
        if step > last_step and hmac.compare_digest(totp_code(secret, step).encode(), code.encode()):
            return step
    return None


def new_recovery_codes() -> list[str]:
    return ["-".join((token_hex(2), token_hex(2), token_hex(2))) for _ in range(RECOVERY_CODE_COUNT)]


def hash_recovery_code(code: str) -> str:
    return hash_one_time_secret(code.replace("-", "").lower(), RECOVERY_PURPOSE)


def setup_qr_code(secret: str, email: str) -> str:
    """An SVG data link, so the secret is never sent to an outside QR service."""
    label = quote(f"{ISSUER}:{email}")
    uri = f"otpauth://totp/{label}?{urlencode({'secret': secret, 'issuer': ISSUER}, quote_via=quote)}"
    qr = QrCodeWidget(uri, barLevel="M").qr
    qr.make()
    count = qr.getModuleCount()
    dots = "".join(f"M{x + 4} {y + 4}h1v1h-1z" for y in range(count) for x in range(count) if qr.isDark(y, x))
    size = count + 8
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" shape-rendering="crispEdges">'
        f'<path fill="#fff" d="M0 0h{size}v{size}H0z"/><path d="{dots}"/></svg>'
    )
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()
