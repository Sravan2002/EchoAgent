import base64
import asyncio
import os
import unittest
from collections.abc import Sequence
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.call_pipeline.contracts import AnalysisResult
from app.call_pipeline.models import TranscriptSegment
from app.call_pipeline.persistence import SQLiteCallSessionRepository
from app.call_pipeline.processing import CallPipeline
from app.main import app
from app.request_limits import MAX_BUFFERED_REQUESTS, RequestBodyLimitMiddleware


class LimitTranscriber:
    supported_formats = frozenset({"audio/test"})

    def __init__(self, segments=None):
        self.segments = segments or [
            TranscriptSegment(
                id="segment-1",
                start_ms=0,
                end_ms=1000,
                text="Transcript",
                speaker="caller",
                confidence=0.9,
            )
        ]
        self.calls = 0

    def transcribe(
        self, audio: bytes, audio_mime_type: str
    ) -> Sequence[TranscriptSegment]:
        self.calls += 1
        return self.segments


class LimitAnalyzer:
    def __init__(self, details=None):
        self.details = {"action": "test"} if details is None else details
        self.context = None
        self.calls = 0

    def analyze(
        self,
        transcript: Sequence[TranscriptSegment],
        context: dict[str, object] | None = None,
    ) -> AnalysisResult:
        self.calls += 1
        self.context = context
        return type(
            "Analysis",
            (),
            {
                "summary": "Valid result",
                "intent": "Test intent",
                "urgency": "low",
                "extracted_details": self.details,
                "mode_classification": None,
            },
        )()


class RequestAndOutputLimitsTests(unittest.TestCase):
    def setUp(self):
        self.repository = SQLiteCallSessionRepository(":memory:")
        self.transcriber = LimitTranscriber()
        self.analyzer = LimitAnalyzer()
        self.pipeline = CallPipeline(
            self.repository, self.transcriber, self.analyzer
        )
        self.previous_pipeline = getattr(app.state, "call_pipeline", None)
        app.state.call_pipeline = self.pipeline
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

    @staticmethod
    def session(session_id="limit-call"):
        return {
            "id": session_id,
            "created_at": "2026-11-07T10:00:00+00:00",
            "source": "recorded_audio",
            "status": "pending",
        }

    @classmethod
    def payload(cls, session_id="limit-call", audio=b"test audio"):
        return {
            "audio_base64": base64.b64encode(audio).decode("ascii"),
            "audio_mime_type": "audio/test",
            "session": cls.session(session_id),
        }

    def process(self, payload):
        return self.client.post(
            f"/api/call-sessions/{payload['session']['id']}/process-audio",
            json=payload,
            headers=self.headers,
        )

    def assert_not_completed_or_persisted(self, session_id):
        saved = self.repository.get(session_id)
        if saved is not None:
            self.assertEqual(saved.status, "failed")
            self.assertIsNone(saved.summary)
            self.assertIsNone(saved.intent)
            self.assertIsNone(saved.extracted_details)

    def test_oversized_raw_json_body_is_rejected_before_route_invocation(self):
        payload = self.payload()
        encoded = (
            b'{"audio_base64":"'
            + payload["audio_base64"].encode("ascii")
            + b'","audio_mime_type":"audio/test","session":{"id":"limit-call",'
            b'"created_at":"2026-11-07T10:00:00+00:00","source":"recorded_audio",'
            b'"status":"pending"}}'
        )
        # Whitespace keeps the body valid JSON while exceeding the request cap.
        raw_body = encoded + b" " * (32 * 1024 * 1024)

        response = self.client.post(
            "/api/call-sessions/limit-call/process-audio",
            content=raw_body,
            headers={**self.headers, "Content-Type": "application/json"},
        )

        self.assertEqual(response.status_code, 413, response.text)
        self.assertEqual(self.transcriber.calls, 0)
        self.assertEqual(self.analyzer.calls, 0)
        self.assertIsNone(self.repository.get("limit-call"))

    def test_transcript_segment_length_limit_prevents_completion(self):
        invalid_segment = TranscriptSegment.model_construct(
            id="too-long",
            start_ms=0,
            end_ms=1,
            text="x" * 20_001,
            speaker="caller",
            confidence=0.9,
        )
        self.transcriber.segments = [invalid_segment]

        response = self.process(self.payload())

        self.assertGreaterEqual(response.status_code, 400)
        self.assert_not_completed_or_persisted("limit-call")

    def test_transcript_total_size_limit_prevents_completion(self):
        self.transcriber.segments = [
            TranscriptSegment(
                id=f"segment-{index}",
                start_ms=index,
                end_ms=index + 1,
                text="x" * 20_000,
                speaker="caller",
                confidence=0.9,
            )
            for index in range(220)
        ]

        response = self.process(self.payload())

        self.assertGreaterEqual(response.status_code, 400)
        self.assert_not_completed_or_persisted("limit-call")

    def test_transcript_segment_count_limit_prevents_completion(self):
        self.transcriber.segments = [
            TranscriptSegment(
                id=f"segment-{index}",
                start_ms=index,
                end_ms=index,
                text="x",
                speaker="caller",
                confidence=0.9,
            )
            for index in range(10_001)
        ]

        response = self.process(self.payload())

        self.assertGreaterEqual(response.status_code, 400)
        self.assert_not_completed_or_persisted("limit-call")

    def test_extracted_details_depth_limit_prevents_completion(self):
        details = "leaf"
        for _ in range(100):
            details = {"nested": details}
        self.analyzer.details = details

        response = self.process(self.payload())

        self.assertGreaterEqual(response.status_code, 400)
        self.assert_not_completed_or_persisted("limit-call")

    def test_extracted_details_item_limit_prevents_completion(self):
        self.analyzer.details = {f"key-{index}": index for index in range(10_001)}

        response = self.process(self.payload())

        self.assertGreaterEqual(response.status_code, 400)
        self.assert_not_completed_or_persisted("limit-call")

    def test_extracted_details_serialized_size_limit_prevents_completion(self):
        self.analyzer.details = {
            "value": "provider-output-secret " + "x" * (2 * 1024 * 1024)
        }

        response = self.process(self.payload())

        self.assertGreaterEqual(response.status_code, 400)
        self.assertNotIn("provider-output-secret", response.text)
        self.assert_not_completed_or_persisted("limit-call")

    def test_oversized_context_is_rejected_before_analysis(self):
        payload = self.payload()
        payload["context"] = {"user_context": "x" * (2 * 1024 * 1024)}

        response = self.process(payload)

        self.assertGreaterEqual(response.status_code, 400)
        self.assertNotIn("x" * 100, response.text)
        self.assertEqual(self.analyzer.calls, 0)
        self.assert_not_completed_or_persisted("limit-call")


class RequestBodyLimitMiddlewareTests(unittest.IsolatedAsyncioTestCase):
    async def test_protected_route_authenticates_before_reading_request_body(self):
        body_read = False
        app_invoked = False

        async def inner(scope, receive, send):
            nonlocal app_invoked
            app_invoked = True

        middleware = RequestBodyLimitMiddleware(
            inner,
            max_body_bytes=10,
        )
        response_messages = []

        async def receive():
            nonlocal body_read
            body_read = True
            return {"type": "http.request", "body": b"x" * 11, "more_body": False}

        async def send(message):
            response_messages.append(message)

        with patch.dict(
            os.environ,
            {
                "ECHOAGENT_AUTH_MODE": "legacy-single-user",
                "ECHOAGENT_ENVIRONMENT": "development",
                "ECHOAGENT_CALL_HISTORY_TOKEN": "secret",
            },
        ):
            await middleware(
                {
                    "type": "http",
                    "method": "POST",
                    "path": "/api/call-sessions/id/process-audio",
                    "headers": [],
                },
                receive,
                send,
            )

        self.assertFalse(body_read)
        self.assertFalse(app_invoked)
        self.assertEqual(response_messages[0]["status"], 401)

    async def test_buffered_request_concurrency_is_bounded(self):
        async def inner(scope, receive, send):
            await receive()

        middleware = RequestBodyLimitMiddleware(
            inner,
            max_body_bytes=10,
        )
        release_body = asyncio.Event()
        requests_started = [
            asyncio.Event() for _ in range(MAX_BUFFERED_REQUESTS)
        ]
        responses = [[] for _ in range(MAX_BUFFERED_REQUESTS + 1)]

        async def blocked_request(index):
            async def receive():
                requests_started[index].set()
                await release_body.wait()
                return {"type": "http.request", "body": b"x", "more_body": False}

            async def send(message):
                responses[index].append(message)

            await middleware(
                {
                    "type": "http",
                    "method": "POST",
                    "path": "/small",
                    "headers": [(b"content-length", b"1")],
                },
                receive,
                send,
            )

        active_requests = [
            asyncio.create_task(blocked_request(index))
            for index in range(MAX_BUFFERED_REQUESTS)
        ]
        await asyncio.gather(*(event.wait() for event in requests_started))

        async def third_receive():
            self.fail("an excess request should not read a body while saturated")

        async def third_send(message):
            responses[MAX_BUFFERED_REQUESTS].append(message)

        await middleware(
            {
                "type": "http",
                "method": "POST",
                "path": "/small",
                "headers": [(b"content-length", b"1")],
            },
            third_receive,
            third_send,
        )
        self.assertEqual(responses[MAX_BUFFERED_REQUESTS][0]["status"], 503)

        release_body.set()
        await asyncio.gather(*active_requests)

    async def test_fragmented_body_over_limit_is_rejected_despite_underreported_length(self):
        invoked = False

        async def inner(scope, receive, send):
            nonlocal invoked
            invoked = True

        middleware = RequestBodyLimitMiddleware(inner, max_body_bytes=10)
        messages = iter(
            [
                {
                    "type": "http.request",
                    "body": b"123456",
                    "more_body": True,
                },
                {
                    "type": "http.request",
                    "body": b"78901",
                    "more_body": False,
                },
            ]
        )
        response_messages = []

        async def receive():
            return next(messages)

        async def send(message):
            response_messages.append(message)

        await middleware(
            {
                "type": "http",
                "method": "POST",
                "path": "/test",
                "headers": [(b"content-length", b"1")],
            },
            receive,
            send,
        )

        self.assertFalse(invoked)
        self.assertEqual(response_messages[0]["status"], 413)

    async def test_oversized_content_length_is_rejected_before_body_read(self):
        invoked = False
        read_body = False

        async def inner(scope, receive, send):
            nonlocal invoked
            invoked = True

        middleware = RequestBodyLimitMiddleware(inner, max_body_bytes=10)
        response_messages = []

        async def receive():
            nonlocal read_body
            read_body = True
            return {"type": "http.request", "body": b"x", "more_body": False}

        async def send(message):
            response_messages.append(message)

        await middleware(
            {
                "type": "http",
                "method": "POST",
                "path": "/test",
                "headers": [(b"content-length", b"11")],
            },
            receive,
            send,
        )

        self.assertFalse(invoked)
        self.assertFalse(read_body)
        self.assertEqual(response_messages[0]["status"], 413)


if __name__ == "__main__":
    unittest.main()
