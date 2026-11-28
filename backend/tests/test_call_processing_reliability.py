import base64
import os
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from collections.abc import Sequence
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.call_pipeline.contracts import AnalysisResult
from app.call_pipeline.models import CallSession, TranscriptSegment
from app.call_pipeline.persistence import (
    CallProcessingLeaseLostError,
    SQLiteCallSessionRepository,
)
from app.call_pipeline.processing import CallPipeline
from app.main import app


class ReliabilityTranscriber:
    supported_formats = frozenset({"audio/test"})

    def __init__(self):
        self.calls = 0

    def transcribe(
        self, audio: bytes, audio_mime_type: str
    ) -> Sequence[TranscriptSegment]:
        self.calls += 1
        return [
            TranscriptSegment(
                id="segment-1",
                start_ms=0,
                end_ms=1000,
                text=audio.decode("utf-8"),
                speaker="caller",
                confidence=0.9,
            )
        ]


class ReliabilityAnalyzer:
    def __init__(self):
        self.calls = 0
        self.failure_count = 0
        self.failure_message = "provider-secret: do not expose"
        self.entered = None
        self.release = None
        self.lock = threading.Lock()

    def analyze(
        self,
        transcript: Sequence[TranscriptSegment],
        context: dict[str, object] | None = None,
    ) -> AnalysisResult:
        with self.lock:
            self.calls += 1
            call_number = self.calls
            if self.failure_count:
                self.failure_count -= 1
                should_fail = True
            else:
                should_fail = False

        if self.entered is not None and call_number == 1:
            self.entered.set()
            if not self.release.wait(timeout=10):
                raise TimeoutError("test analyzer was not released")
        if should_fail:
            raise RuntimeError(self.failure_message)

        return type(
            "Analysis",
            (),
            {
                "summary": transcript[0].text,
                "intent": "Test intent",
                "urgency": "low",
                "extracted_details": {"source": transcript[0].text},
                "mode_classification": None,
            },
        )()


class CallProcessingReliabilityTests(unittest.TestCase):
    def setUp(self):
        self.repository = SQLiteCallSessionRepository(":memory:")
        self.transcriber = ReliabilityTranscriber()
        self.analyzer = ReliabilityAnalyzer()
        self.pipeline = CallPipeline(
            self.repository, self.transcriber, self.analyzer
        )
        self.previous_pipeline = getattr(app.state, "call_pipeline", None)
        self.previous_repository = getattr(
            app.state, "call_session_repository", None
        )
        app.state.call_pipeline = self.pipeline
        app.state.call_session_repository = self.repository
        self.client = TestClient(app, raise_server_exceptions=False)
        self.token_patch = patch.dict(
            os.environ,
            {
                "ECHOAGENT_AUTH_MODE": "legacy-single-user",
                "ECHOAGENT_ENVIRONMENT": "development",
                "ECHOAGENT_CALL_HISTORY_TOKEN": "test-token",
                "ECHOAGENT_PROCESSING_FINGERPRINT_KEY": "test-processing-key",
            },
        )
        self.token_patch.start()
        self.headers = {"Authorization": "Bearer test-token"}

    def tearDown(self):
        self.token_patch.stop()
        self.repository.close()
        if self.previous_pipeline is None:
            if hasattr(app.state, "call_pipeline"):
                del app.state.call_pipeline
        else:
            app.state.call_pipeline = self.previous_pipeline
        if self.previous_repository is None:
            if hasattr(app.state, "call_session_repository"):
                del app.state.call_session_repository
        else:
            app.state.call_session_repository = self.previous_repository

    @staticmethod
    def payload(session_id="call-1", audio=b"caller supplied audio"):
        return {
            "audio_base64": base64.b64encode(audio).decode("ascii"),
            "audio_mime_type": "audio/test",
            "session": {
                "id": session_id,
                "created_at": "2026-11-07T10:00:00+00:00",
                "source": "recorded_audio",
                "status": "pending",
            },
        }

    def post(self, payload):
        return self.client.post(
            f"/api/call-sessions/{payload['session']['id']}/process-audio",
            json=payload,
            headers=self.headers,
        )

    def test_completed_replay_returns_saved_result_without_reprocessing(self):
        payload = self.payload()

        first = self.post(payload)
        replay = self.post(payload)
        processing_status = self.client.get(
            "/api/call-sessions/call-1/processing-status",
            headers=self.headers,
        )

        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(replay.status_code, 200, replay.text)
        self.assertEqual(replay.json(), first.json())
        self.assertNotIn("fingerprint", replay.text.lower())
        self.assertEqual(processing_status.status_code, 200)
        self.assertEqual(processing_status.json()["state"], "Completed")
        self.assertEqual(processing_status.json()["transcript_state"], "completed")
        self.assertEqual(self.transcriber.calls, 1)
        self.assertEqual(self.analyzer.calls, 1)
        self.assertEqual(self.repository.get("call-1").status, "completed")

    def test_active_duplicate_is_rejected_without_starting_another_provider_call(self):
        self.analyzer.entered = threading.Event()
        self.analyzer.release = threading.Event()
        payload = self.payload()

        with ThreadPoolExecutor(max_workers=1) as executor:
            first_request = executor.submit(self.post, payload)
            self.assertTrue(self.analyzer.entered.wait(timeout=5))
            processing_status = self.client.get(
                "/api/call-sessions/call-1/processing-status",
                headers=self.headers,
            )
            duplicate = self.post(payload)
            self.analyzer.release.set()
            first = first_request.result(timeout=10)

        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(processing_status.status_code, 200)
        self.assertEqual(processing_status.json()["state"], "Processing")
        self.assertEqual(processing_status.json()["transcript_state"], "partial")
        self.assertEqual(duplicate.status_code, 409, duplicate.text)
        self.assertEqual(self.transcriber.calls, 1)
        self.assertEqual(self.analyzer.calls, 1)

    def test_reusing_session_id_with_a_different_fingerprint_is_rejected(self):
        original = self.post(self.payload(audio=b"first request"))
        changed = self.post(self.payload(audio=b"changed request"))

        self.assertEqual(original.status_code, 200, original.text)
        self.assertEqual(changed.status_code, 409, changed.text)
        self.assertEqual(self.transcriber.calls, 1)
        self.assertEqual(self.repository.get("call-1").summary, "first request")

    def test_failed_attempt_is_saved_safely_and_same_request_can_retry(self):
        self.analyzer.failure_count = 1
        payload = self.payload()

        failed_response = self.post(payload)
        failed_session = self.repository.get("call-1")

        self.assertGreaterEqual(failed_response.status_code, 400)
        self.assertIsNotNone(failed_session)
        self.assertEqual(failed_session.status, "failed")
        self.assertNotIn(self.analyzer.failure_message, failed_response.text)
        self.assertNotIn(
            self.analyzer.failure_message,
            failed_session.model_dump_json(),
        )
        self.assertNotIn("fingerprint", failed_response.text.lower())
        failed_status = self.client.get(
            "/api/call-sessions/call-1/processing-status",
            headers=self.headers,
        )
        self.assertEqual(failed_status.status_code, 200)
        self.assertEqual(failed_status.json()["state"], "Failed")
        self.assertEqual(failed_status.json()["transcript_state"], "partial")
        self.assertEqual(failed_status.json()["error_code"], "analysis_failed")
        self.assertNotIn(self.analyzer.failure_message, failed_status.text)
        self.assertNotIn("fingerprint", failed_status.text.lower())

        retry = self.post(payload)

        self.assertEqual(retry.status_code, 200, retry.text)
        self.assertEqual(retry.json()["status"], "completed")
        self.assertEqual(self.transcriber.calls, 2)
        self.assertEqual(self.analyzer.calls, 2)

    def test_analysis_failure_keeps_partial_transcript_marked_as_incomplete(self):
        self.analyzer.failure_count = 1
        response = self.post(self.payload())

        self.assertGreaterEqual(response.status_code, 400)
        saved = self.repository.get("call-1")
        self.assertIsNotNone(saved)
        self.assertEqual(saved.status, "failed")
        self.assertEqual([segment.text for segment in saved.transcript_segments],
                         ["caller supplied audio"])
        processing_status = self.client.get(
            "/api/call-sessions/call-1/processing-status",
            headers=self.headers,
        )
        self.assertEqual(processing_status.status_code, 200)
        self.assertEqual(processing_status.json()["state"], "Failed")
        self.assertEqual(processing_status.json()["transcript_state"], "partial")

    def test_expired_lease_cannot_overwrite_a_newer_retry(self):
        session = CallSession(
            id="fenced-call",
            created_at="2026-11-07T10:00:00Z",
            source="recorded_audio",
            status="pending",
        )
        stale_claim = self.repository.claim_processing(
            session, "same-fingerprint", lease_seconds=0.05
        )
        time.sleep(0.08)
        retry_claim = self.repository.claim_processing(
            session, "same-fingerprint", lease_seconds=5
        )
        newer_result = CallSession.model_validate(
            {
                **session.model_dump(mode="json"),
                "status": "completed",
                "summary": "newer retry result",
            }
        )
        self.repository.complete_processing(newer_result, retry_claim.lease_token)
        stale_result = CallSession.model_validate(
            {
                **session.model_dump(mode="json"),
                "status": "completed",
                "summary": "expired worker result",
            }
        )

        with self.assertRaises(CallProcessingLeaseLostError):
            self.repository.complete_processing(stale_result, stale_claim.lease_token)

        self.assertEqual(
            self.repository.get("fenced-call").summary,
            "newer retry result",
        )

    def test_concurrent_same_session_requests_cannot_return_each_others_result(self):
        self.analyzer.entered = threading.Event()
        self.analyzer.release = threading.Event()
        first_payload = self.payload("call-shared", b"result-a")
        second_payload = self.payload("call-shared", b"result-b")

        with ThreadPoolExecutor(max_workers=2) as executor:
            first_future = executor.submit(self.post, first_payload)
            self.assertTrue(self.analyzer.entered.wait(timeout=5))
            second_future = executor.submit(self.post, second_payload)
            second = second_future.result(timeout=5)
            self.analyzer.release.set()
            first = first_future.result(timeout=10)

        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(second.status_code, 409, second.text)
        self.assertEqual(first.json()["id"], "call-shared")
        self.assertEqual(first.json()["summary"], "result-a")
        self.assertEqual(self.repository.get("call-shared").summary, "result-a")


if __name__ == "__main__":
    unittest.main()
