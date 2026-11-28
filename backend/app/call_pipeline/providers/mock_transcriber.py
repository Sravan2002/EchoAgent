"""Deterministic, fixture-only transcription for tests and local development."""

from collections.abc import Sequence

from app.call_pipeline.models import TranscriptSegment


# A valid one-sample, mono, 8 kHz, unsigned 8-bit PCM WAV file.
MOCK_AUDIO_FIXTURE = (
    b"RIFF\x25\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00"
    b"\x40\x1f\x00\x00\x40\x1f\x00\x00\x01\x00\x08\x00"
    b"data\x01\x00\x00\x00\x80"
)


class MockTranscriber:
    """Return fixed mock segments only for ``MOCK_AUDIO_FIXTURE``.

    This class does not recognize audio. Set ``fail=True`` to raise a
    predictable error after input validation when testing failure handling.
    """

    supported_formats = frozenset({"audio/wav"})

    def __init__(self, *, fail: bool = False) -> None:
        self._fail = fail

    def transcribe(
        self, audio: bytes, audio_mime_type: str
    ) -> Sequence[TranscriptSegment]:
        if audio_mime_type.lower() not in self.supported_formats:
            raise ValueError("MockTranscriber supports only audio/wav.")
        if audio != MOCK_AUDIO_FIXTURE:
            raise ValueError("MockTranscriber accepts only MOCK_AUDIO_FIXTURE.")
        if self._fail:
            raise RuntimeError("Mock transcription failure was explicitly configured.")

        return (
            TranscriptSegment(
                id="mock-segment-1",
                start_ms=0,
                end_ms=500,
                text="Mock fixture segment one; not recognized speech.",
                speaker="speaker_1",
                confidence=1.0,
            ),
            TranscriptSegment(
                id="mock-segment-2",
                start_ms=500,
                end_ms=1000,
                text="Mock fixture segment two; not recognized speech.",
                speaker="speaker_2",
                confidence=1.0,
            ),
        )
