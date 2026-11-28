"""Deterministic, fixture-only analysis for tests and local development."""

from collections.abc import Sequence
from dataclasses import dataclass

from app.call_pipeline.contracts import AnalysisResult
from app.call_pipeline.models import ModeClassification, TranscriptSegment
from app.call_pipeline.providers.mock_transcriber import (
    MOCK_AUDIO_FIXTURE,
    MockTranscriber,
)


_MOCK_TRANSCRIPT_FIXTURE = tuple(
    MockTranscriber().transcribe(MOCK_AUDIO_FIXTURE, "audio/wav")
)


@dataclass(frozen=True)
class _MockAnalysisResult:
    summary: str
    intent: str
    urgency: str
    extracted_details: dict[str, object]
    mode_classification: ModeClassification | None = None


class MockAnalyzer:
    """Return fixed analysis only for the exact transcript from ``MockTranscriber``."""

    def __init__(self, *, fail: bool = False) -> None:
        self._fail = fail

    def analyze(
        self,
        transcript: Sequence[TranscriptSegment],
        context: dict[str, object] | None = None,
    ) -> AnalysisResult:
        _ = context
        if tuple(transcript) != _MOCK_TRANSCRIPT_FIXTURE:
            raise ValueError(
                "MockAnalyzer accepts only the MockTranscriber transcript fixture."
            )
        if self._fail:
            raise RuntimeError("Mock analysis failure was explicitly configured.")

        return _MockAnalysisResult(
            summary=(
                "Synthetic mock transcript with two placeholder segments; "
                "no speech content was analyzed."
            ),
            intent="mock_fixture_demonstration",
            urgency="low",
            extracted_details={
                "tone": "neutral",
                "fixture": "mock_stt",
                "segment_count": len(_MOCK_TRANSCRIPT_FIXTURE),
            },
        )
