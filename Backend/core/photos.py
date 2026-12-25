"""Profile photos: the picture lives in Cloudflare R2, the database keeps only its short key."""
import hashlib
import hmac
import logging
import time
from io import BytesIO
from uuid import UUID, uuid4

from botocore.exceptions import BotoCoreError, ClientError
from PIL import Image, ImageOps

from Backend.core import storage
from Backend.core.config import settings

logger = logging.getLogger(__name__)

KEY_PREFIX = "profile-photos/"
LINK_DAY_SECONDS = 86400
STORAGE_ERRORS = (BotoCoreError, ClientError, RuntimeError)


def normalize_photo(raw: bytes) -> bytes:
    """Return a small JPEG without camera details such as location."""
    with Image.open(BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as source:
        if source.width * source.height > 20_000_000:
            raise ValueError("Photo dimensions are too large")
        photo = ImageOps.exif_transpose(source)
        photo.thumbnail((512, 512))
        output = BytesIO()
        photo.convert("RGB").save(output, format="JPEG", quality=82, optimize=True)
    return output.getvalue()


def storage_key(value: str | None) -> str | None:
    """The R2 key of a saved photo, or None for no photo or one still inside the database."""
    return value if value and value.startswith(KEY_PREFIX) else None


def _signature(photo_id: str, expires: int) -> str:
    return hmac.new(settings.jwt_secret.encode(), f"profile-photo\0{photo_id}\0{expires}".encode(), hashlib.sha256).hexdigest()


def photo_url(value: str | None) -> str | None:
    """What the website shows. Photos not moved to R2 yet are complete images and pass through.

    The link works for one to two days, so a copied link does not stay open for ever. It stays
    the same for a whole day, so browsers can keep the picture instead of loading it every time.
    """
    key = storage_key(value)
    if not key:
        return value
    photo_id = key.removeprefix(KEY_PREFIX).removesuffix(".jpg")
    expires = (int(time.time()) // LINK_DAY_SECONDS + 2) * LINK_DAY_SECONDS
    return f"/api/profile-photos/{photo_id}?expires={expires}&signature={_signature(photo_id, expires)}"


def link_seconds_left(photo_id: UUID, expires: int, signature: str) -> int:
    """How long a photo link still works, or 0 when it is forged or too old."""
    if not hmac.compare_digest(signature.encode(), _signature(str(photo_id), expires).encode()):
        return 0
    return max(0, expires - int(time.time()))


def store_photo(content: bytes) -> str:
    # A new photo always gets a new address, so browsers never show the old one.
    key = f"{KEY_PREFIX}{uuid4()}.jpg"
    storage.upload_file(key, content, content_type="image/jpeg")
    return key


def load_photo(photo_id: UUID) -> bytes | None:
    try:
        return storage.download_file(f"{KEY_PREFIX}{photo_id}.jpg")[0]
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") in {"NoSuchKey", "404"}:
            return None
        raise


def discard_photo(value: str | None) -> None:
    """Delete a photo nobody uses any more. A leftover file must not fail the student's request."""
    key = storage_key(value)
    if not key:
        return
    try:
        storage.delete_file(key)
    except STORAGE_ERRORS:
        logger.exception("unused profile photo could not be deleted", extra={"storage_key": key})
