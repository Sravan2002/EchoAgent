import os
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.call_pipeline.persistence import SQLiteCallSessionRepository
from app.call_pipeline.router import get_call_session_repository
from app.main import app


class CallHistoryApiTests(unittest.TestCase):
    def setUp(self):
        self.database_path = Path(__file__).with_name(".call_history_test.sqlite3")
        for suffix in ("", "-wal", "-shm"):
            path = Path(f"{self.database_path}{suffix}")
            if path.exists():
                path.unlink()
        self.repository = SQLiteCallSessionRepository(self.database_path)
        app.dependency_overrides[get_call_session_repository] = (
            lambda: self.repository
        )
        self.client = TestClient(app)
        self.token_patch = patch.dict(
            os.environ,
            {
                "ECHOAGENT_AUTH_MODE": "legacy-single-user",
                "ECHOAGENT_ENVIRONMENT": "development",
                "ECHOAGENT_CALL_HISTORY_TOKEN": "test-token",
            },
        )
        self.token_patch.start()

    def tearDown(self):
        self.token_patch.stop()
        app.dependency_overrides.pop(get_call_session_repository, None)
        for suffix in ("", "-wal", "-shm"):
            path = Path(f"{self.database_path}{suffix}")
            if path.exists():
                path.unlink()

    @staticmethod
    def payload(
        session_id="call-1",
        created_at="2026-11-07T10:00:00+00:00",
        status="completed",
        segments=None,
    ):
        return {
            "id": session_id,
            "created_at": created_at,
            "source": "recorded_audio",
            "status": status,
            "caller_name": "Private Caller",
            "transcript_segments": segments
            if segments is not None
            else [
                {
                    "id": "segment-1",
                    "start_ms": 0,
                    "end_ms": 1200,
                    "text": "Private transcript text",
                    "speaker": "caller",
                    "confidence": 0.9,
                }
            ],
            "summary": "Private summary",
        }

    def test_api_requires_configured_bearer_token(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ECHOAGENT_CALL_HISTORY_TOKEN", None)
            unavailable = self.client.get("/api/call-sessions")
        self.assertEqual(unavailable.status_code, 503)
        self.assertNotIn("test-token", unavailable.text)

        self.assertEqual(
            self.client.get("/api/call-sessions").status_code, 401
        )
        invalid = self.client.get(
            "/api/call-sessions",
            headers={"Authorization": "Bearer wrong-token"},
        )
        self.assertEqual(invalid.status_code, 401)
        self.assertNotIn("wrong-token", invalid.text)

    def test_create_upsert_get_newest_first_and_delete(self):
        headers = {"Authorization": "Bearer test-token"}
        first = self.client.post(
            "/api/call-sessions", json=self.payload(), headers=headers
        )
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(len(first.json()["transcript_segments"]), 1)

        update = self.payload(
            status="reviewed",
            segments=[
                {
                    "id": "segment-1",
                    "start_ms": 0,
                    "end_ms": 1400,
                    "text": "Updated private text",
                    "speaker": "caller",
                    "confidence": 0.95,
                },
                {
                    "id": "segment-2",
                    "start_ms": 1500,
                    "end_ms": 1900,
                    "text": "Another private segment",
                    "speaker": "agent",
                    "confidence": 0.8,
                },
            ],
        )
        updated = self.client.post(
            "/api/call-sessions", json=update, headers=headers
        )
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(updated.json()["status"], "reviewed")
        self.assertEqual(len(updated.json()["transcript_segments"]), 2)
        self.assertEqual(
            updated.json()["transcript_segments"][0]["text"],
            "Updated private text",
        )

        newer = self.payload(
            session_id="call-2",
            created_at="2026-11-08T10:00:00+00:00",
            segments=[],
        )
        self.assertEqual(
            self.client.post(
                "/api/call-sessions", json=newer, headers=headers
            ).status_code,
            200,
        )
        listed = self.client.get("/api/call-sessions", headers=headers)
        self.assertEqual(
            [entry["id"] for entry in listed.json()], ["call-2", "call-1"]
        )

        fetched = self.client.get(
            "/api/call-sessions/call-1", headers=headers
        )
        self.assertEqual(fetched.status_code, 200)
        self.assertEqual(len(fetched.json()["transcript_segments"]), 2)
        deleted = self.client.delete(
            "/api/call-sessions/call-1", headers=headers
        )
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(
            self.client.get(
                "/api/call-sessions/call-1", headers=headers
            ).status_code,
            404,
        )

    def test_newest_first_orders_fractional_timestamps(self):
        headers = {"Authorization": "Bearer test-token"}
        for session_id, created_at in (
            ("earlier", "2026-11-07T10:00:00.100Z"),
            ("later", "2026-11-07T10:00:00.900Z"),
        ):
            response = self.client.post(
                "/api/call-sessions",
                json=self.payload(
                    session_id=session_id,
                    created_at=created_at,
                    segments=[],
                ),
                headers=headers,
            )
            self.assertEqual(response.status_code, 200, response.text)

        listed = self.client.get("/api/call-sessions", headers=headers)
        self.assertEqual(
            [entry["id"] for entry in listed.json()], ["later", "earlier"]
        )

    def test_hfp_requires_explicit_external_audio_confirmation(self):
        payload = self.payload()
        payload["source"] = "bluetooth_hfp"
        rejected = self.client.post(
            "/api/call-sessions",
            json=payload,
            headers={"Authorization": "Bearer test-token"},
        )
        self.assertEqual(rejected.status_code, 422)

        payload["source_external_confirmed"] = True
        accepted = self.client.post(
            "/api/call-sessions",
            json=payload,
            headers={"Authorization": "Bearer test-token"},
        )
        self.assertEqual(accepted.status_code, 200, accepted.text)

    def test_history_content_is_not_written_to_application_logs(self):
        import logging

        from unittest.mock import patch

        from app.main import generate_ai_message
        from app.models.message_request import (
            Audience,
            ContactMemory,
            Language,
            MessageRequest,
            Mode,
        )

        request = MessageRequest(
            mode=Mode.BUSY,
            audience=Audience.FAMILY,
            language=Language.ENGLISH,
            contacts=["Private Caller"],
            memories=[
                ContactMemory(
                    contactName="Private Caller",
                    instructions="Private memory",
                )
            ],
        )
        with patch("app.main.generate_message", return_value="Private reply"):
            with self.assertLogs("app.main", level=logging.INFO) as captured:
                generate_ai_message(request)
        output = "\n".join(captured.output)
        self.assertIn("Message generation completed.", output)
        self.assertNotIn("Private Caller", output)
        self.assertNotIn("Private memory", output)
        self.assertNotIn("Private reply", output)


if __name__ == "__main__":
    unittest.main()
