import os
import unittest
import uuid

from fastapi.testclient import TestClient

from app.accounts import create_session_token, database_connection
from app.main import app


@unittest.skipUnless(os.getenv("MANUS_WEBDEV_TEST_ACTIVE") == "1", "requires manus-webdev-test isolated DB")
class AccountWorkspaceIsolationTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.ids = [f"test-{uuid.uuid4().hex}" for _ in range(2)]
        connection = database_connection()
        try:
            with connection.cursor() as cursor:
                for open_id in self.ids:
                    cursor.execute(
                        "INSERT INTO mm_users (open_id, display_name, login_provider) VALUES (%s,%s,%s)",
                        (open_id, "Integration Test", "manus"),
                    )
        finally:
            connection.close()

    def tearDown(self):
        connection = database_connection()
        try:
            with connection.cursor() as cursor:
                for open_id in self.ids:
                    cursor.execute("DELETE FROM mm_workspace WHERE open_id=%s", (open_id,))
                    cursor.execute("DELETE FROM mm_users WHERE open_id=%s", (open_id,))
        finally:
            connection.close()

    def signed_in(self, open_id):
        self.client.cookies.set("webdev_app_session", create_session_token(open_id, "Integration Test"))

    def test_workspace_state_persists_and_isolated_by_open_id(self):
        self.signed_in(self.ids[0])
        initial = self.client.get("/api/workspace/state")
        self.assertEqual(initial.status_code, 200, initial.text)
        self.assertIsNone(initial.json()["state"])

        payload = {
            "chat": [{"id": "one", "role": "user", "text": "Explain bioavailability"}],
            "tasks": [{"id": "task-1", "subject": "Pharmacology", "topic": "ADME", "done": False}],
            "history": [{"id": 100, "subject": "Pharmacology", "score": 3, "total": 5}],
            "target": 3,
            "model": "gpt-5-mini",
        }
        saved = self.client.put("/api/workspace/state", json=payload)
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertTrue(saved.json()["saved"])
        restored = self.client.get("/api/workspace/state")
        self.assertEqual(restored.json()["state"], payload)

        self.client.cookies.set("webdev_app_session", create_session_token(self.ids[1], "Other Test"))
        isolated = self.client.get("/api/workspace/state")
        self.assertEqual(isolated.status_code, 200, isolated.text)
        self.assertIsNone(isolated.json()["state"])

    def test_workspace_and_ai_endpoints_require_sign_in(self):
        self.client.cookies.clear()
        self.assertEqual(self.client.get("/api/workspace/state").status_code, 401)
        self.assertEqual(self.client.post("/api/ai/chat", json={"messages": [{"role": "user", "content": "hi"}]}).status_code, 401)
        self.assertEqual(self.client.post("/api/ai/notes", json={"mode": "Revision notes", "topic": "ADME"}).status_code, 401)


if __name__ == "__main__":
    unittest.main()
