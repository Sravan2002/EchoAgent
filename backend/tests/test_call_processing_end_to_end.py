"""HTTP-to-SQLite processing tests using deterministic local mock providers.

The transcriber exports ``MOCK_AUDIO_FIXTURE``. Its MIME type and the
expected transcript and analysis values are stated explicitly below because
the provider modules do not export those as public fixtures.

Replay, conflicting-payload, concurrent-request, and stale-worker fencing
coverage is already provided by ``test_call_processing_reliability.py``:
``test_completed_replay_returns_saved_result_without_reprocessing``,
``test_reusing_session_id_with_a_different_fingerprint_is_rejected``,
``test_active_duplicate_is_rejected_without_starting_another_provider_call``,
``test_concurrent_same_session_requests_cannot_return_each_others_result``,
and ``test_expired_lease_cannot_overwrite_a_newer_retry``.
"""

import base64
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.call_pipeline.models import CallMode, SignalCategory, StructuredSignal
from app.call_pipeline.persistence import SQLiteCallSessionRepository
from app.call_pipeline.processing import CallPipeline
from app.call_pipeline.providers.mock_analyzer import MockAnalyzer
from app.call_pipeline.providers.mock_transcriber import (
    MOCK_AUDIO_FIXTURE,
    MockTranscriber,
)
from app.main import app


AUTH_TOKEN = "end-to-end-test-token"
SESSION_ID = "mock-provider-e2e-call"
MOCK_AUDIO_MIME_TYPE = "audio/wav"
MOCK_EXPECTED_TRANSCRIPT = [
    {
        "id": "mock-segment-1",
        "start_ms": 0,
        "end_ms": 500,
        "text": "Mock fixture segment one; not recognized speech.",
        "speaker": "speaker_1",
        "confidence": 1.0,
    },
    {
        "id": "mock-segment-2",
        "start_ms": 500,
        "end_ms": 1000,
        "text": "Mock fixture segment two; not recognized speech.",
        "speaker": "speaker_2",
        "confidence": 1.0,
    },
]
MOCK_ANALYSIS_SUMMARY = (
    "Synthetic mock transcript with two placeholder segments; "
    "no speech content was analyzed."
)
MOCK_ANALYSIS_INTENT = "mock_fixture_demonstration"
MOCK_ANALYSIS_URGENCY = "low"
MOCK_ANALYSIS_DETAILS = {
    "tone": "neutral",
    "fixture": "mock_stt",
    "segment_count": 2,
}


class CallProcessingEndToEndTests(unittest.TestCase):
    def setUp(self):
        self.repository = SQLiteCallSessionRepository(":memory:")
        self.transcriber = MockTranscriber()
        self.analyzer = MockAnalyzer()
        self.pipeline = CallPipeline(
            self.repository, self.transcriber, self.analyzer
        )

        self._previous_pipeline = getattr(app.state, "call_pipeline", None)
        self._had_pipeline = hasattr(app.state, "call_pipeline")
        self._previous_repository = getattr(
            app.state, "call_session_repository", None
        )
        self._had_repository = hasattr(app.state, "call_session_repository")
        app.state.call_pipeline = self.pipeline
        app.state.call_session_repository = self.repository

        self._token_patch = patch.dict(
            os.environ,
            {
                "ECHOAGENT_AUTH_MODE": "legacy-single-user",
                "ECHOAGENT_ENVIRONMENT": "development",
                "ECHOAGENT_CALL_HISTORY_TOKEN": AUTH_TOKEN,
                "ECHOAGENT_PROCESSING_FINGERPRINT_KEY": "test-processing-key",
            },
        )
        self._token_patch.start()
        self.client = TestClient(app)
        self.headers = {"Authorization": f"Bearer {AUTH_TOKEN}"}

    def tearDown(self):
        self.client.close()
        self._token_patch.stop()
        self.repository.close()

        if self._had_pipeline:
            app.state.call_pipeline = self._previous_pipeline
        elif hasattr(app.state, "call_pipeline"):
            del app.state.call_pipeline

        if self._had_repository:
            app.state.call_session_repository = self._previous_repository
        elif hasattr(app.state, "call_session_repository"):
            del app.state.call_session_repository

    @staticmethod
    def payload(session_id=SESSION_ID, audio=MOCK_AUDIO_FIXTURE):
        return {
            "audio_base64": base64.b64encode(audio).decode("ascii"),
            "audio_mime_type": MOCK_AUDIO_MIME_TYPE,
            "session": {
                "id": session_id,
                "created_at": "2026-11-07T10:00:00+00:00",
                "source": "recorded_audio",
                "status": "pending",
            },
            "context": {"test_fixture": "deterministic"},
            "signals": [
                {
                    "category": SignalCategory.CALLER_CONTEXT.value,
                    "mode": CallMode.BUSY.value,
                    "weight": 0.8,
                    "context": "Caller is a known work contact.",
                    "evidence": "Mock caller context",
                },
                {
                    "category": SignalCategory.CALENDAR_CONTEXT.value,
                    "mode": CallMode.BUSY.value,
                    "weight": 0.8,
                    "context": "A work meeting is in progress.",
                    "evidence": "Mock calendar context",
                },
            ],
        }

    def post(self, payload):
        return self.client.post(
            f"/api/call-sessions/{payload['session']['id']}/process-audio",
            json=payload,
            headers=self.headers,
        )

    def status(self, session_id=SESSION_ID):
        return self.client.get(
            f"/api/call-sessions/{session_id}/processing-status",
            headers=self.headers,
        )

    def test_completed_processing_is_visible_in_history_and_status(self):
        response = self.post(self.payload())

        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual(result["id"], SESSION_ID)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["transcript_segments"], MOCK_EXPECTED_TRANSCRIPT)
        self.assertEqual(result["summary"], MOCK_ANALYSIS_SUMMARY)
        self.assertEqual(result["intent"], MOCK_ANALYSIS_INTENT)
        self.assertEqual(result["urgency"], MOCK_ANALYSIS_URGENCY)
        self.assertEqual(result["extracted_details"], MOCK_ANALYSIS_DETAILS)
        self.assertEqual(result["mode_classification"]["mode"], "Busy")

        persisted = self.repository.get(SESSION_ID)
        self.assertIsNotNone(persisted)
        self.assertEqual(persisted.model_dump(mode="json"), result)

        history = self.client.get("/api/call-sessions", headers=self.headers)
        self.assertEqual(history.status_code, 200, history.text)
        self.assertEqual([item["id"] for item in history.json()], [SESSION_ID])
        fetched = self.client.get(
            f"/api/call-sessions/{SESSION_ID}", headers=self.headers
        )
        self.assertEqual(fetched.status_code, 200, fetched.text)
        self.assertEqual(fetched.json(), result)

        processing_status = self.status()
        self.assertEqual(processing_status.status_code, 200)
        self.assertEqual(processing_status.json()["state"], "Completed")
        self.assertEqual(processing_status.json()["transcript_state"], "completed")
        self.assertEqual(processing_status.json()["attempt"], 1)
        self.assertIsNone(processing_status.json()["error_code"])

    def test_completed_request_replays_and_changed_input_conflicts(self):
        payload = self.payload()
        with (
            patch.object(
                self.transcriber,
                "transcribe",
                wraps=self.transcriber.transcribe,
            ) as transcribe,
            patch.object(
                self.analyzer,
                "analyze",
                wraps=self.analyzer.analyze,
            ) as analyze,
        ):
            first = self.post(payload)
            replay = self.post(payload)

        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(replay.status_code, 200, replay.text)
        self.assertEqual(replay.json(), first.json())
        transcribe.assert_called_once()
        analyze.assert_called_once()
        self.assertEqual(self.status().json()["attempt"], 1)

        changed_payload = self.payload()
        changed_payload["context"]["test_fixture"] = "different"
        conflict = self.post(changed_payload)
        self.assertEqual(conflict.status_code, 409, conflict.text)
        self.assertEqual(self.status().json()["attempt"], 1)

    def test_analysis_failure_persists_partial_transcript_and_safe_status(self):
        provider_detail = "Mock analysis failure was explicitly configured."
        app.state.call_pipeline = CallPipeline(
            self.repository,
            self.transcriber,
            MockAnalyzer(fail=True),
        )
        response = self.post(self.payload())

        self.assertEqual(response.status_code, 503, response.text)
        self.assertNotIn(provider_detail, response.text)
        failed_session = self.repository.get(SESSION_ID)
        self.assertIsNotNone(failed_session)
        self.assertEqual(failed_session.status, "failed")
        self.assertEqual(
            [
                segment.model_dump(mode="json")
                for segment in failed_session.transcript_segments
            ],
            MOCK_EXPECTED_TRANSCRIPT,
        )
        self.assertIsNone(failed_session.summary)

        processing_status = self.status()
        self.assertEqual(processing_status.status_code, 200)
        self.assertEqual(processing_status.json()["state"], "Failed")
        self.assertEqual(processing_status.json()["transcript_state"], "partial")
        self.assertEqual(processing_status.json()["error_code"], "analysis_failed")
        self.assertNotIn(provider_detail, processing_status.text)

    def test_transcription_failure_can_be_retried_with_the_same_request(self):
        provider_detail = (
            "Mock transcription failure was explicitly configured."
        )
        app.state.call_pipeline = CallPipeline(
            self.repository,
            MockTranscriber(fail=True),
            self.analyzer,
        )
        failed_response = self.post(self.payload())

        self.assertEqual(failed_response.status_code, 503, failed_response.text)
        self.assertNotIn(provider_detail, failed_response.text)
        failed_session = self.repository.get(SESSION_ID)
        self.assertIsNotNone(failed_session)
        self.assertEqual(failed_session.status, "failed")
        self.assertEqual(failed_session.transcript_segments, [])
        failed_status = self.status()
        self.assertEqual(failed_status.status_code, 200)
        self.assertEqual(failed_status.json()["state"], "Failed")
        self.assertEqual(failed_status.json()["transcript_state"], "failed")
        self.assertEqual(
            failed_status.json()["error_code"], "transcription_failed"
        )

        app.state.call_pipeline = self.pipeline
        retry = self.post(self.payload())

        self.assertEqual(retry.status_code, 200, retry.text)
        self.assertEqual(retry.json()["status"], "completed")
        self.assertEqual(
            retry.json()["transcript_segments"],
            MOCK_EXPECTED_TRANSCRIPT,
        )
        retried_status = self.status()
        self.assertEqual(retried_status.status_code, 200)
        self.assertEqual(retried_status.json()["state"], "Completed")
        self.assertEqual(retried_status.json()["transcript_state"], "completed")
        self.assertEqual(retried_status.json()["attempt"], 2)


if __name__ == "__main__":
    unittest.main()
