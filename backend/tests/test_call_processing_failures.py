import os
import unittest
from collections.abc import Sequence
from unittest.mock import patch

from app.call_pipeline.contracts import AnalysisResult
from app.call_pipeline.models import (
    CallMode,
    CallSession,
    ModeClassification,
    StructuredSignal,
    TranscriptSegment,
)
from app.call_pipeline.persistence import SQLiteCallSessionRepository
from app.call_pipeline.processing import CallPipeline, CallProcessingFailedError
from app.request_limits import MAX_TRANSCRIPT_SEGMENTS


class FakeTranscriber:
    supported_formats = frozenset({"audio/test"})

    def __init__(self, segments: Sequence[TranscriptSegment] | None = None):
        self.segments = segments or [
            TranscriptSegment(
                id="segment-1",
                start_ms=0,
                end_ms=1000,
                text="Please call me back.",
                speaker="caller",
                confidence=0.9,
            )
        ]

    def transcribe(
        self, audio: bytes, audio_mime_type: str
    ) -> Sequence[TranscriptSegment]:
        return self.segments


class FakeAnalysis:
    summary = "Caller requested a callback."
    intent = "Request a callback"
    urgency = "low"
    extracted_details = {"action": "call back"}
    mode_classification: ModeClassification | None = None


class FakeAnalyzer:
    def analyze(
        self,
        transcript: Sequence[TranscriptSegment],
        context: dict[str, object] | None = None,
    ) -> AnalysisResult:
        return FakeAnalysis()


class CallProcessingFailureTests(unittest.TestCase):
    def setUp(self):
        self.repository = SQLiteCallSessionRepository(":memory:")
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
        self.session = CallSession(
            id="recorded-call",
            created_at="2026-11-07T10:00:00Z",
            source="recorded_audio",
            status="pending",
        )

    def tearDown(self):
        self.token_patch.stop()
        self.repository.close()

    def assert_failure_persisted(
        self,
        error_code: str,
        transcript_state: str,
        expected_segments: int,
    ):
        saved = self.repository.get(self.session.id)
        self.assertIsNotNone(saved)
        self.assertEqual(saved.status, "failed")
        self.assertEqual(len(saved.transcript_segments), expected_segments)
        self.assertIsNone(saved.summary)
        self.assertIsNone(saved.intent)
        self.assertIsNone(saved.extracted_details)

        status = self.repository.get_processing_status(self.session.id)
        self.assertIsNotNone(status)
        self.assertEqual(status.state, "Failed")
        self.assertEqual(status.transcript_state, transcript_state)
        self.assertEqual(status.error_code, error_code)

    def test_analyzer_failure_persists_failed_session_and_partial_transcript(self):
        provider_detail = "provider-secret: analysis failed"

        class FailingAnalyzer:
            def analyze(
                self,
                transcript: Sequence[TranscriptSegment],
                context: dict[str, object] | None = None,
            ) -> AnalysisResult:
                raise RuntimeError(provider_detail)

        pipeline = CallPipeline(
            self.repository, FakeTranscriber(), FailingAnalyzer()
        )

        with self.assertRaises(CallProcessingFailedError) as raised:
            pipeline.process_audio(
                self.session, b"provided test audio", "audio/test"
            )

        self.assertEqual(raised.exception.error_code, "analysis_failed")
        self.assertNotIn(provider_detail, str(raised.exception))
        self.assert_failure_persisted("analysis_failed", "partial", 1)
        status = self.repository.get_processing_status(self.session.id)
        self.assertNotIn(provider_detail, str(status))

    def test_duplicate_transcript_ids_persist_failed_status_without_partial_output(self):
        segment = TranscriptSegment(
            id="duplicate",
            start_ms=0,
            end_ms=1000,
            text="Same segment ID",
            speaker="caller",
            confidence=0.9,
        )
        pipeline = CallPipeline(
            self.repository,
            FakeTranscriber([segment, segment]),
            FakeAnalyzer(),
        )

        with self.assertRaises(CallProcessingFailedError) as raised:
            pipeline.process_audio(
                self.session, b"provided test audio", "audio/test"
            )

        self.assertEqual(raised.exception.error_code, "transcript_invalid")
        self.assert_failure_persisted("transcript_invalid", "failed", 0)

    def test_classifier_failure_persists_failed_session_and_partial_transcript(self):
        provider_detail = "classifier-secret: classification failed"

        class FailingClassifier:
            def classify(
                self, signals: Sequence[StructuredSignal]
            ) -> ModeClassification:
                raise RuntimeError(provider_detail)

        pipeline = CallPipeline(
            self.repository,
            FakeTranscriber(),
            FakeAnalyzer(),
            FailingClassifier(),
        )

        with self.assertRaises(CallProcessingFailedError) as raised:
            pipeline.process_audio(
                self.session,
                b"provided test audio",
                "audio/test",
                signals=[],
            )

        self.assertEqual(raised.exception.error_code, "classification_failed")
        self.assertNotIn(provider_detail, str(raised.exception))
        self.assert_failure_persisted("classification_failed", "partial", 1)

    def test_unbounded_transcriber_is_stopped_at_incremental_segment_limit(self):
        generated = []

        class UnboundedTranscriber:
            supported_formats = frozenset({"audio/test"})

            def transcribe(self, audio, audio_mime_type):
                index = 0
                while True:
                    generated.append(index)
                    yield TranscriptSegment(
                        id=f"segment-{index}",
                        start_ms=index,
                        end_ms=index,
                        text="x",
                        speaker="caller",
                        confidence=0.9,
                    )
                    index += 1

        pipeline = CallPipeline(
            self.repository, UnboundedTranscriber(), FakeAnalyzer()
        )

        with self.assertRaises(CallProcessingFailedError) as raised:
            pipeline.process_audio(
                self.session, b"provided test audio", "audio/test"
            )

        self.assertEqual(raised.exception.error_code, "transcript_invalid")
        self.assertLessEqual(len(generated), MAX_TRANSCRIPT_SEGMENTS + 1)
        self.assert_failure_persisted("transcript_invalid", "failed", 0)


if __name__ == "__main__":
    unittest.main()
