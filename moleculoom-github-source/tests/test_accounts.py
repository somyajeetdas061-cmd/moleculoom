import os
import unittest
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.accounts import create_session_token, validate_session_token
from app.main import app


class ManusSessionTests(unittest.TestCase):
    def setUp(self):
        self.original_overrides = app.dependency_overrides.copy()
        app.dependency_overrides.clear()
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.original_overrides)

    def test_session_token_is_bound_to_project_and_signature(self):
        env = {"MANUS_PROJECT_ID": "project-one", "MANUS_JWT_SECRET": "test-signing-secret"}
        with patch.dict(os.environ, env, clear=True):
            token = create_session_token("user-open-id", "Learner")
            claims = validate_session_token(token)
            self.assertEqual(claims["openId"], "user-open-id")
            header, payload, signature = token.split(".")
            tampered = f"{header}.{payload}.{('A' if signature[0] != 'A' else 'B')}{signature[1:]}"
            with self.assertRaises(HTTPException) as invalid_signature:
                validate_session_token(tampered)
            self.assertEqual(invalid_signature.exception.status_code, 401)
            with patch.dict(os.environ, {"MANUS_PROJECT_ID": "different-project"}):
                with self.assertRaises(HTTPException) as wrong_project:
                    validate_session_token(token)
                self.assertEqual(wrong_project.exception.status_code, 401)

    def test_oauth_start_uses_same_origin_and_short_lived_http_only_nonce(self):
        env = {
            "MANUS_PROJECT_ID": "project-one",
            "MANUS_OAUTH_PORTAL_URL": "https://auth.example",
        }
        with patch.dict(os.environ, env, clear=True):
            trusted_headers = {
                "Origin": "https://moleculoom.example",
                "Host": "moleculoom.example",
                "X-Forwarded-Proto": "https",
            }
            response = self.client.post("/api/auth/start", headers=trusted_headers)
            self.assertEqual(response.status_code, 200, response.text)
            url = urlsplit(response.json()["redirectUrl"])
            query = parse_qs(url.query)
            self.assertEqual(url.scheme + "://" + url.netloc + url.path, "https://auth.example/app-auth")
            self.assertEqual(query["appId"], ["project-one"])
            self.assertEqual(query["redirectUri"], ["https://moleculoom.example/api/auth/callback"])
            self.assertEqual(query["responseType"], ["code"])
            cookie = response.cookies.get("moleculoom_oauth_nonce")
            self.assertTrue(cookie)
            header = response.headers["set-cookie"].lower()
            self.assertIn("httponly", header)
            self.assertIn("secure", header)
            self.assertIn("samesite=none", header)

            rejected = self.client.post("/api/auth/start", headers={
                **trusted_headers, "Origin": "https://attacker.example",
            })
            self.assertEqual(rejected.status_code, 400)

    def test_oauth_start_accepts_forwarded_public_origin_from_dev_proxy(self):
        env = {
            "MANUS_PROJECT_ID": "project-one",
            "MANUS_OAUTH_PORTAL_URL": "https://auth.example",
        }
        with patch.dict(os.environ, env, clear=True):
            response = self.client.post("/api/auth/start", headers={
                "Origin": "http://localhost:5173",
                "Host": "127.0.0.1:8000",
                "X-Forwarded-Host": "localhost:5173",
                "X-Forwarded-Proto": "http",
            })
        self.assertEqual(response.status_code, 200, response.text)
        query = parse_qs(urlsplit(response.json()["redirectUrl"]).query)
        self.assertEqual(query["redirectUri"], ["http://localhost:5173/api/auth/callback"])

    def test_session_token_rejects_empty_or_oversized_open_id(self):
        env = {"MANUS_PROJECT_ID": "project-one", "MANUS_JWT_SECRET": "test-signing-secret"}
        for open_id in ("", "x" * 192):
            with self.subTest(open_id_length=len(open_id)), patch.dict(os.environ, env, clear=True):
                token = create_session_token(open_id, "Learner")
                with self.assertRaises(HTTPException) as rejected:
                    validate_session_token(token)
                self.assertEqual(rejected.exception.status_code, 401)


if __name__ == "__main__":
    unittest.main()
