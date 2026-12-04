import unittest
from unittest.mock import MagicMock, patch

import httpx
from fastapi import HTTPException
from pydantic import ValidationError

from Backend.api.routes import auth
from Database.schemas import GoogleLoginRequest

CLIENT_ID = "our-client.apps.googleusercontent.com"


def _response(status_code: int, body: dict) -> MagicMock:
    response = MagicMock()
    response.status_code = status_code
    response.json.return_value = body
    return response


def _mock_client(tokeninfo: MagicMock, userinfo: MagicMock | None = None) -> MagicMock:
    client = MagicMock()
    client.post.return_value = tokeninfo
    client.get.return_value = userinfo
    client.__enter__.return_value = client
    return client


class TestGoogleLoginRequest(unittest.TestCase):
    def test_requires_exactly_one_token(self):
        GoogleLoginRequest(credential="id-token")
        GoogleLoginRequest(access_token="access-token")
        with self.assertRaises(ValidationError):
            GoogleLoginRequest()
        with self.assertRaises(ValidationError):
            GoogleLoginRequest(credential="id-token", access_token="access-token")


class TestGoogleAccessTokenClaims(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(auth.settings, "google_client_id", CLIENT_ID)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _claims(self, client: MagicMock):
        with patch.object(auth.httpx, "Client", return_value=client):
            return auth._google_access_token_claims("token")

    def test_returns_userinfo_for_token_issued_to_this_app(self):
        claims = {"sub": "123", "email": "a@example.test", "email_verified": True, "name": "A"}
        client = _mock_client(
            _response(200, {"aud": CLIENT_ID, "sub": "123"}),
            _response(200, claims),
        )
        self.assertEqual(self._claims(client), claims)

    def test_rejects_token_issued_to_another_app(self):
        client = _mock_client(_response(200, {"aud": "other-app", "sub": "123"}))
        with self.assertRaises(HTTPException) as raised:
            self._claims(client)
        self.assertEqual(raised.exception.status_code, 401)
        client.get.assert_not_called()

    def test_rejects_invalid_token(self):
        client = _mock_client(_response(400, {"error": "invalid_token"}))
        with self.assertRaises(HTTPException) as raised:
            self._claims(client)
        self.assertEqual(raised.exception.status_code, 401)

    def test_rejects_subject_mismatch(self):
        client = _mock_client(
            _response(200, {"aud": CLIENT_ID, "sub": "123"}),
            _response(200, {"sub": "999", "email": "a@example.test", "email_verified": True}),
        )
        with self.assertRaises(HTTPException) as raised:
            self._claims(client)
        self.assertEqual(raised.exception.status_code, 401)

    def test_network_error_returns_503(self):
        client = _mock_client(_response(200, {}))
        client.post.side_effect = httpx.ConnectError("down")
        with self.assertRaises(HTTPException) as raised:
            self._claims(client)
        self.assertEqual(raised.exception.status_code, 503)


if __name__ == "__main__":
    unittest.main()
