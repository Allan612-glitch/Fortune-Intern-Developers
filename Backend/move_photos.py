"""Move profile photos that are still inside the database to Cloudflare R2.

Run from the repository root, only after the new version of the site is live:
    python -m Backend.move_photos            count the photos, change nothing
    python -m Backend.move_photos --apply    move them

It is safe to stop and run again: photos already moved are skipped.
"""
import sys
from base64 import b64decode

from sqlalchemy import func, update
from sqlmodel import Session, select

from Backend.core.config import settings  # noqa: F401  (loads .env before storage reads it)
from Backend.core.photos import STORAGE_ERRORS, discard_photo, normalize_photo, store_photo
from Backend.database import engine
from Database.models import user_profile

IN_DATABASE = user_profile.profile_picture.startswith("data:")


def move_photo(session: Session, profile_id) -> bool:
    """Move one photo. False means the student changed it meanwhile, so nothing was done."""
    current = session.exec(select(user_profile.profile_picture).where(user_profile.id == profile_id)).first()
    session.rollback()  # Do not hold a database connection while uploading.
    if not current or not current.startswith("data:"):
        return False
    # Redrawing the picture proves it is one and drops hidden camera details such as location.
    key = store_photo(normalize_photo(b64decode(current.partition(",")[2], validate=True)))
    try:
        result = session.execute(
            update(user_profile)
            .where(user_profile.id == profile_id, user_profile.profile_picture == current)
            .values(profile_picture=key)
        )
        session.commit()
    except Exception:
        session.rollback()
        discard_photo(key)
        raise
    if result.rowcount == 0:
        discard_photo(key)
        return False
    return True


def main(apply: bool) -> int:
    with Session(engine) as session:
        count, size = session.exec(
            select(func.count(), func.coalesce(func.sum(func.length(user_profile.profile_picture)), 0)).where(IN_DATABASE)
        ).one()
        print(f"{count} photos are still in the database ({size / 1024 / 1024:.1f} MB).")
        if not apply:
            print("Nothing was changed. Add --apply to move them.")
            return 0
        ids = session.exec(select(user_profile.id).where(IN_DATABASE)).all()
        session.rollback()
        moved = failed = 0
        for profile_id in ids:
            try:
                moved += move_photo(session, profile_id)
            except STORAGE_ERRORS as error:
                print(f"Stopped after {moved} photos: Cloudflare R2 did not accept a photo ({type(error).__name__}). "
                      "Check the R2 settings and run this again.")
                return 1
            except (OSError, ValueError) as error:
                failed += 1
                print(f"Profile {profile_id}: the saved photo is damaged and was left as it is ({type(error).__name__}).")
        print(f"Moved {moved} photos. {failed} could not be moved.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main("--apply" in sys.argv[1:]))
