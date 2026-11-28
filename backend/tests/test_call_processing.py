import os
import unittest
from collections.abc import Sequence
from unittest.mock import patch

from app.call_pipeline.contracts import AnalysisResult
from app.call_pipeline.models import (
    CallMode,
    CallSession,
    ModeClassification,
    SignalCategory,
    StructuredSignal,
    TranscriptSegment,
)
from app.call_pipeline.persistence import SQLiteCallSessionRepository
from app.call_pipeline.processing import (
    CallPipeline,
    CallProcessingFailedError,
    MAX_AUDIO_BYTES,
)


class FakeTranscriber:
    supported_formats = frozenset({"audio/test"})

    def __init__(self):
        self.audio: bytes | None = None
        self.audio_mime_type: str | None = None

    def transcribe(
        self, audio: bytes, audio_mime_type: str
    ) -> Sequence[TranscriptSegment]:
        self.audio = audio
        self.audio_mime_type = audio_mime_type
        return [
            TranscriptSegment(
                id="segment-1",
                start_ms=0,
                end_ms=1200,
                text="Please call me back.",
                speaker="caller",
                confidence=0.9,
            )
        ]


class FakeAnalysis:
    summary = "Caller requested a callback."
    intent = "Request a callback"
    urgency = "low"
    extracted_details = {"action": "call back"}
    mode_classification: ModeClassification | None = None


class FakeAnalyzer:
    def __init__(self):
        self.transcript: Sequence[TranscriptSegment] | None = None
        self.context: dict[str, object] | None = None

    def analyze(
        self,
        transcript: Sequence[TranscriptSegment],
        context: dict[str, object] | None = None,
    ) -> AnalysisResult:
        self.transcript = transcript
        self.context = context
        return FakeAnalysis()


class CallProcessingTests(unittest.TestCase):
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
        self.transcriber = FakeTranscriber()
        self.analyzer = FakeAnalyzer()
        self.pipeline = CallPipeline(
            self.repository, self.transcriber, self.analyzer
        )
        self.session = CallSession(
            id="recorded-call",
            created_at="2026-11-07T10:00:00Z",
            source="recorded_audio",
            status="processing",
        )

    def tearDown(self):
        self.token_patch.stop()
        self.repository.close()

    def test_processes_supplied_audio_and_persists_analysis(self):
        audio = b"explicit test audio input"
        context = {"contact": "known caller"}
        signals = [
            StructuredSignal(
                category=SignalCategory.CALLER_CONTEXT,
                mode=CallMode.BUSY,
                weight=0.8,
                context="caller is a frequent work contact",
                evidence="saved contact category",
            ),
            StructuredSignal(
                category=SignalCategory.CALENDAR_CONTEXT,
                mode=CallMode.BUSY,
                weight=0.8,
                context="work meeting is in progress",
                evidence="calendar event overlaps call",
            ),
        ]

        processed = self.pipeline.process_audio(
            self.session,
            audio,
            "audio/test",
            context=context,
            signals=signals,
        )

        self.assertEqual(self.transcriber.audio, audio)
        self.assertEqual(self.transcriber.audio_mime_type, "audio/test")
        self.assertEqual(self.analyzer.transcript, processed.transcript_segments)
        self.assertEqual(self.analyzer.context, context)
        self.assertEqual(processed.status, "completed")
        self.assertEqual(processed.summary, "Caller requested a callback.")
        self.assertEqual(processed.intent, "Request a callback")
        self.assertEqual(processed.urgency, "low")
        self.assertEqual(processed.extracted_details, {"action": "call back"})
        self.assertEqual(processed.mode_classification.mode, CallMode.BUSY)
        self.assertEqual(processed.transcript_segments[0].text, "Please call me back.")
        self.assertEqual(self.repository.get(self.session.id), processed)

    def test_processing_without_structured_evidence_stays_unknown(self):
        processed = self.pipeline.process_audio(
            self.session, b"test audio", "audio/test"
        )

        self.assertEqual(
            processed.mode_classification.mode,
            CallMode.UNKNOWN,
        )
        self.assertEqual(processed.mode_classification.confidence, 0)

    def test_rejects_empty_or_oversized_audio_before_provider_calls(self):
        for audio in (b"", b"x" * (MAX_AUDIO_BYTES + 1)):
            with self.subTest(audio_size=len(audio)):
                with self.assertRaises(ValueError):
                    self.pipeline.process_audio(self.session, audio, "audio/test")

        self.assertIsNone(self.transcriber.audio)
        self.assertIsNone(self.repository.get(self.session.id))

    def test_accepts_audio_at_the_maximum_decoded_size(self):
        audio = b"x" * MAX_AUDIO_BYTES

        self.pipeline.process_audio(self.session, audio, "audio/test")

        self.assertEqual(self.transcriber.audio, audio)

    def test_rejects_unsupported_format_before_transcriber(self):
        with self.assertRaisesRegex(ValueError, "Audio format is not supported"):
            self.pipeline.process_audio(
                self.session, b"test audio", "audio/unsupported"
            )

        self.assertIsNone(self.transcriber.audio)
        self.assertIsNone(self.repository.get(self.session.id))

    def test_rejects_too_many_signals_before_transcriber(self):
        signal = StructuredSignal(
            category="caller_context",
            mode=CallMode.BUSY,
            weight=0.5,
            context="context",
            evidence="evidence",
        )
        signals = [signal] * 101

        with self.assertRaisesRegex(ValueError, "maximum is 100"):
            self.pipeline.process_audio(
                self.session, b"test audio", "audio/test", signals=signals
            )

        self.assertIsNone(self.transcriber.audio)

    def test_provider_failure_persists_failed_session_without_success_output(self):
        class FailingTranscriber:
            supported_formats = frozenset({"audio/test"})

            def transcribe(
                self, audio: bytes, audio_mime_type: str
            ) -> Sequence[TranscriptSegment]:
                raise RuntimeError("transcription provider failed")

        pipeline = CallPipeline(
            self.repository, FailingTranscriber(), self.analyzer
        )
        with self.assertRaises(CallProcessingFailedError) as raised:
            pipeline.process_audio(self.session, b"test audio", "audio/test")

        self.assertEqual(raised.exception.error_code, "transcription_failed")
        self.assertNotIn("transcription provider failed", str(raised.exception))
        saved = self.repository.get(self.session.id)
        self.assertIsNotNone(saved)
        self.assertEqual(saved.status, "failed")
        self.assertEqual(saved.transcript_segments, [])
        self.assertIsNone(saved.summary)
        status = self.repository.get_processing_status(self.session.id)
        self.assertEqual(status.state, "Failed")
        self.assertEqual(status.transcript_state, "failed")
        self.assertEqual(status.error_code, "transcription_failed")


if __name__ == "__main__":
    unittest.main()
