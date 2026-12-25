"""Profile photos are kept in Cloudflare R2, not in the database."""
import unittest
from base64 import b64encode
from io import BytesIO, StringIO
from time import time
from contextlib import redirect_stdout
from unittest.mock import patch
from uuid import uuid4

from botocore.exceptions import ClientError, EndpointConnectionError
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.exc import OperationalError
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from Backend import move_photos
from Backend.api.deps import get_current_user
from Backend.core import photos
from Backend.core.account_deletion import purge_account
from Backend.database import get_session
from Backend.main import create_app
from Database.models import user, user_profile

OFFLINE = EndpointConnectionError(endpoint_url="https://r2.example.test")


def picture(kind="PNG", color="#F5B731"):
    output = BytesIO()
    Image.new("RGB", (800, 600), color=color).save(output, format=kind)
    return output.getvalue()


def data_url(content, kind="jpeg"):
    return f"data:image/{kind};base64," + b64encode(content).decode()


class PhotoTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        SQLModel.metadata.create_all(self.engine)
        self.files = {}
        for name, fake in (
            ("upload_file", lambda key, content, content_type=None: self.files.__setitem__(key, content)),
            ("download_file", self.download),
            ("delete_file", lambda key: self.files.pop(key, None)),
        ):
            patcher = patch.object(photos.storage, name, side_effect=fake)
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)
        with Session(self.engine) as session:
            account = user(name="Student", email="student@example.test")
            session.add(account)
            session.commit()
            self.account_id = account.id
        self.app = create_app()

        def sessions():
            with Session(self.engine, expire_on_commit=False) as session:
                yield session

        def current_user():
            with Session(self.engine) as session:
                return session.get(user, self.account_id)

        self.app.dependency_overrides[get_session] = sessions
        self.app.dependency_overrides[get_current_user] = current_user
        self.client = TestClient(self.app, raise_server_exceptions=False)
        self.addCleanup(self.client.close)

    def download(self, key):
        if key not in self.files:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        return self.files[key], "image/jpeg"

    def upload(self, content=None):
        return self.client.put("/api/profile/photo", files={"file": ("me.png", content or picture(), "image/png")})

    def saved(self):
        with Session(self.engine) as session:
            return session.exec(select(user_profile.profile_picture)).first()

    def save(self, value):
        with Session(self.engine) as session:
            session.add(user_profile(user_id=self.account_id, profile_picture=value))
            session.commit()

    def test_the_picture_is_in_storage_and_the_database_keeps_only_its_key(self):
        response = self.upload()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(list(self.files), [self.saved()])
        self.assertLess(len(self.saved()), 80)
        address = response.json()["profile_picture"]
        self.assertTrue(address.startswith("/api/profile-photos/"))
        self.assertNotIn(str(self.account_id), address)
        self.assertNotIn("signature", self.saved())
        self.assertEqual(self.client.get("/api/profile").json()["profile_picture"], address)

        # An <img> sends no sign-in token, and showing a photo must not use the database.
        self.app.dependency_overrides.clear()
        shown = self.client.get(address)
        self.assertEqual(shown.status_code, 200)
        self.assertEqual(shown.headers["content-type"], "image/jpeg")
        self.assertTrue(shown.headers["cache-control"].startswith("private, max-age="))
        with Image.open(BytesIO(shown.content)) as image:
            self.assertEqual((image.format, image.size), ("JPEG", (512, 384)))

    def test_a_new_photo_gets_a_new_address_and_the_old_file_is_deleted(self):
        first = self.upload().json()["profile_picture"]
        second = self.upload(picture(color="#112233")).json()["profile_picture"]
        self.assertNotEqual(first, second)
        self.assertEqual(list(self.files), [self.saved()])
        gone = self.client.get(first)
        self.assertEqual((gone.status_code, gone.headers["cache-control"]), (404, "no-store"))

    def test_a_new_photo_is_kept_when_the_old_file_cannot_be_deleted(self):
        self.upload()
        self.delete_file.side_effect = OFFLINE
        with self.assertLogs("Backend.core.photos", "ERROR"):
            response = self.upload()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get(response.json()["profile_picture"]).status_code, 200)

    def test_storage_trouble_keeps_the_current_photo(self):
        self.upload()
        before = self.saved()
        self.upload_file.side_effect = OFFLINE
        self.assertEqual(self.upload().status_code, 503)
        self.assertEqual(self.saved(), before)
        self.assertIn(before, self.files)
        self.download_file.side_effect = OFFLINE
        self.assertEqual(self.client.get(photos.photo_url(before)).status_code, 503)

    def test_a_failed_save_leaves_no_file_behind(self):
        with patch("Backend.api.routes.profiles.save_profile", side_effect=OperationalError("x", {}, Exception())):
            self.assertEqual(self.upload().status_code, 503)
        self.assertEqual(self.files, {})

    def test_photos_still_in_the_database_keep_working_and_can_be_replaced(self):
        old = data_url(picture("JPEG"))
        self.save(old)
        self.assertEqual(self.client.get("/api/profile").json()["profile_picture"], old)
        self.assertEqual(self.upload().status_code, 200)
        self.assertEqual(list(self.files), [self.saved()])

    def test_only_photo_addresses_are_served(self):
        self.files["resumes/private.pdf"] = b"secret"
        for name in ("..%2Fresumes%2Fprivate.pdf", "private.pdf"):
            self.assertIn(self.client.get(f"/api/profile-photos/{name}").status_code, {404, 422})
        self.assertEqual(self.client.get(f"/api/profile-photos/{uuid4()}").status_code, 404)
        self.download_file.assert_not_called()

    def test_a_photo_link_needs_its_signature_and_expires(self):
        address = self.upload().json()["profile_picture"]
        plain, _, signature = address.partition("&signature=")
        self.assertEqual(self.client.get(address.split("?")[0]).status_code, 404)
        self.assertEqual(self.client.get(f"{plain}&signature={'0' * len(signature)}").status_code, 404)
        later = plain.replace("expires=", "expires=9")
        self.assertEqual(self.client.get(f"{later}&signature={signature}").status_code, 404)
        self.download_file.assert_not_called()
        self.assertEqual(self.client.get(address).status_code, 200)
        with patch.object(photos.time, "time", return_value=time() + 2 * 86400 + 1):
            self.assertEqual(self.client.get(address).status_code, 404)

    def test_photo_uploads_are_limited_per_student(self):
        with patch("Backend.api.routes.profiles.photos.normalize_photo", return_value=b"x"):
            answers = [self.upload(b"x").status_code for _ in range(21)]
        self.assertEqual((answers.count(200), answers[-1]), (20, 429))

    def test_deleting_an_account_deletes_its_photo(self):
        self.upload()
        with Session(self.engine) as session:
            purge_account(session, session.get(user, self.account_id))
        self.assertEqual(self.files, {})

    def run_move(self, apply):
        output = StringIO()
        with patch.object(move_photos, "engine", self.engine), redirect_stdout(output):
            code = move_photos.main(apply)
        return code, output.getvalue()

    def test_move_counts_first_then_moves_and_can_run_again(self):
        located = BytesIO()
        details = Image.Exif()
        details[0x010E] = "Taken at home"
        Image.new("RGB", (300, 200)).save(located, format="JPEG", exif=details)
        original = located.getvalue()
        self.assertIn(b"Exif", original)
        self.save(data_url(original))
        with Session(self.engine) as session:
            other = user(name="Other", email="other@example.test")
            none = user(name="None", email="none@example.test")
            session.add_all([other, none])
            session.flush()
            session.add(user_profile(user_id=other.id, profile_picture=data_url(picture("PNG"), "png")))
            session.add(user_profile(user_id=none.id, profile_picture=""))
            session.commit()
        code, output = self.run_move(False)
        self.assertEqual((code, self.files), (0, {}))
        self.assertIn("2 photos", output)
        self.assertEqual(self.run_move(True)[0], 0)
        self.assertEqual(len(self.files), 2)
        self.assertTrue(all(content.startswith(b"\xff\xd8\xff") for content in self.files.values()))
        self.assertNotIn(b"Exif", self.files[self.saved()])
        self.assertIn("0 photos", self.run_move(True)[1])
        self.assertEqual(len(self.files), 2)

    def test_move_leaves_damaged_photos_and_stops_when_storage_is_down(self):
        self.save("data:image/png;base64,bm90IGFuIGltYWdl")
        self.assertEqual(self.run_move(True)[0], 1)
        self.assertTrue(self.saved().startswith("data:"))
        with Session(self.engine) as session:
            row = session.exec(select(user_profile)).one()
            row.profile_picture = data_url(picture("JPEG"))
            session.add(row)
            session.commit()
        self.upload_file.side_effect = OFFLINE
        code, output = self.run_move(True)
        self.assertEqual(code, 1)
        self.assertIn("Stopped", output)
        self.assertTrue(self.saved().startswith("data:"))

    def test_move_never_overwrites_a_photo_changed_meanwhile(self):
        self.save(data_url(picture("JPEG")))

        def change_during_upload(key, content, content_type=None):
            self.files[key] = content
            with Session(self.engine) as session:
                row = session.exec(select(user_profile)).one()
                row.profile_picture = "profile-photos/newer.jpg"
                session.add(row)
                session.commit()

        self.upload_file.side_effect = change_during_upload
        self.assertEqual(self.run_move(True)[0], 0)
        self.assertEqual(self.saved(), "profile-photos/newer.jpg")
        self.assertEqual(self.files, {})


if __name__ == "__main__":
    unittest.main()
