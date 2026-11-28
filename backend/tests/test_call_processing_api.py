import base64
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.call_pipeline.models import CallSession
from app.call_pipeline.persistence import SQLiteCallSessionRepository
from app.call_pipeline.processing import (
    MAX_AUDIO_BYTES,
    UnsupportedAudioFormatError,
)
from app.main import app


class FakeCallPipeline:
    def __init__(self, repository):
        self.repository = repository
        self.calls = []

    def process_audio(
        self, session, audio, audio_mime_type, context=None, signals=()
    ):
        if audio_mime_type.lower() != "audio/test":
            raise UnsupportedAudioFormatError("Audio format is not supported.")
        self.calls.append((session, audio, audio_mime_type, context, signals))
        processed = CallSession.model_validate(
            {
                **session.model_dump(),
                "status": "completed",
                "summary": "Processed by the test pipeline.",
            }
        )
        return self.repository.upsert(processed)


class CallProcessingApiTests(unittest.TestCase):
    def setUp(self):
        self.repository = SQLiteCallSessionRepository(":memory:")
        self.pipeline = FakeCallPipeline(self.repository)
        self.previous_pipeline = getattr(app.state, "call_pipeline", None)
        app.state.call_pipeline = self.pipeline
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
        self.repository.close()
        if self.previous_pipeline is None:
            if hasattr(app.state, "call_pipeline"):
                del app.state.call_pipeline
        else:
            app.state.call_pipeline = self.previous_pipeline

    @staticmethod
    def session(session_id="call-1"):
        return {
            "id": session_id,
            "created_at": "2026-11-07T10:00:00+00:00",
            "source": "recorded_audio",
            "status": "processing",
        }

    @classmethod
    def payload(cls, session_id="call-1", audio=b"caller supplied audio"):
        return {
            "audio_base64": base64.b64encode(audio).decode("ascii"),
            "audio_mime_type": "audio/test",
            "session": cls.session(session_id),
            "context": {"contact": "known caller"},
            "signals": [],
        }

    def test_requires_existing_bearer_token(self):
        response = self.client.post(
            "/api/call-sessions/call-1/process-audio",
            json=self.payload(),
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(self.pipeline.calls, [])

    def test_returns_safe_unavailable_when_pipeline_is_not_configured(self):
        del app.state.call_pipeline

        response = self.client.post(
            "/api/call-sessions/call-1/process-audio",
            json=self.payload(),
            headers={"Authorization": "Bearer test-token"},
        )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"], "Call audio processing is unavailable.")

    def test_processes_supplied_audio_and_returns_persisted_session(self):
        payload = self.payload()

        response = self.client.post(
            "/api/call-sessions/call-1/process-audio",
            json=payload,
            headers={"Authorization": f"Bearer {os.environ['ECHOAGENT_CALL_HISTORY_TOKEN']}"},
        )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "completed")
        self.assertEqual(
            response.json()["summary"], "Processed by the test pipeline."
        )
        self.assertEqual(self.repository.get("call-1").status, "completed")
        session, audio, audio_mime_type, context, signals = self.pipeline.calls[0]
        self.assertEqual(session.id, "call-1")
        self.assertEqual(audio, b"caller supplied audio")
        self.assertEqual(audio_mime_type, "audio/test")
        self.assertEqual(context, {"contact": "known caller"})
        self.assertEqual(signals, [])

    def test_rejects_path_and_session_id_mismatch(self):
        response = self.client.post(
            "/api/call-sessions/path-id/process-audio",
            json=self.payload(session_id="body-id"),
            headers={"Authorization": "Bearer test-token"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.pipeline.calls, [])

    def test_rejects_oversized_and_empty_audio(self):
        oversized = self.client.post(
            "/api/call-sessions/call-1/process-audio",
            json=self.payload(audio=b"x" * (MAX_AUDIO_BYTES + 1)),
            headers={"Authorization": "Bearer test-token"},
        )
        empty = self.client.post(
            "/api/call-sessions/call-1/process-audio",
            json=self.payload(audio=b""),
            headers={"Authorization": "Bearer test-token"},
        )

        self.assertEqual(oversized.status_code, 413)
        self.assertEqual(empty.status_code, 422)
        self.assertEqual(self.pipeline.calls, [])

    def test_requires_well_formed_audio_mime_metadata(self):
        missing = self.payload()
        del missing["audio_mime_type"]
        malformed = self.payload()
        malformed["audio_mime_type"] = "audio"
        non_audio = self.payload()
        non_audio["audio_mime_type"] = "text/plain"

        for payload in (missing, malformed, non_audio):
            with self.subTest(payload=payload.get("audio_mime_type")):
                response = self.client.post(
                    "/api/call-sessions/call-1/process-audio",
                    json=payload,
                    headers={"Authorization": "Bearer test-token"},
                )
                self.assertEqual(response.status_code, 422)

        self.assertEqual(self.pipeline.calls, [])

    def test_rejects_unsupported_audio_format_safely(self):
        payload = self.payload()
        payload["audio_mime_type"] = "audio/unsupported"

        response = self.client.post(
            "/api/call-sessions/call-1/process-audio",
            json=payload,
            headers={"Authorization": "Bearer test-token"},
        )

        self.assertEqual(response.status_code, 415)
        self.assertEqual(response.json()["detail"], "Audio format is not supported.")
        self.assertEqual(self.pipeline.calls, [])

    def test_accepts_parameterized_mime_syntax_before_capability_check(self):
        payload = self.payload()
        payload["audio_mime_type"] = "audio/webm; codecs=opus"

        response = self.client.post(
            "/api/call-sessions/call-1/process-audio",
            json=payload,
            headers={"Authorization": f"Bearer {os.environ['ECHOAGENT_CALL_HISTORY_TOKEN']}"},
        )

        self.assertEqual(response.status_code, 415)
        self.assertEqual(response.json()["detail"], "Audio format is not supported.")
        self.assertEqual(self.pipeline.calls, [])

    def test_rejects_malformed_base64(self):
        payload = self.payload()
        payload["audio_base64"] = "!!!!"

        response = self.client.post(
            "/api/call-sessions/call-1/process-audio",
            json=payload,
            headers={"Authorization": "Bearer test-token"},
        )

        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            response.json()["detail"],
            "audio_base64 must contain valid Base64 data.",
        )
        self.assertEqual(self.pipeline.calls, [])

    def test_rejects_too_many_signals_at_request_validation(self):
        payload = self.payload()
        payload["signals"] = [
            {
                "category": "caller_context",
                "mode": "busy",
                "weight": 0.5,
                "context": "context",
                "evidence": "evidence",
            }
        ] * 101

        response = self.client.post(
            "/api/call-sessions/call-1/process-audio",
            json=payload,
            headers={"Authorization": "Bearer test-token"},
        )

        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.pipeline.calls, [])


if __name__ == "__main__":
    unittest.main()
