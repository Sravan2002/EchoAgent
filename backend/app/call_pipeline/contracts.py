from collections.abc import Sequence
from datetime import datetime
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.call_pipeline.models import (
    CallMode,
    CallSource,
    ModeClassification,
    StructuredSignal,
    TranscriptSegment,
)


class AudioSessionStart(BaseModel):
    """Explicitly describe a supported audio source before session start."""

    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=1, max_length=200)
    source: CallSource
    external_audio_confirmed: bool = False

    @model_validator(mode="after")
    def require_confirmed_hfp(self):
        if (
            self.source is CallSource.BLUETOOTH_HFP
            and not self.external_audio_confirmed
        ):
            raise ValueError("bluetooth_hfp requires confirmed external audio")
        return self


class AudioChunk(BaseModel):
    """A provider-agnostic chunk supplied by an upstream, explicitly approved source."""

    model_config = ConfigDict(extra="forbid")

    sequence_number: int = Field(ge=0)
    audio: bytes = Field(min_length=1, max_length=1_048_576)
    captured_at: datetime | None = None


@runtime_checkable
class AudioSessionOrchestrator(Protocol):
    """Lifecycle contract only; this project supplies no audio-source adapter."""

    def start(self, session: AudioSessionStart) -> None: ...

    def receive_chunk(
        self, session_id: str, chunk: AudioChunk
    ) -> Sequence[TranscriptSegment]: ...

    def persist_partial_transcript(
        self,
        session_id: str,
        segments: Sequence[TranscriptSegment],
    ) -> None: ...

    def interrupt(self, session_id: str, reason: str) -> None: ...

    def stop(self, session_id: str) -> None: ...


@runtime_checkable
class Transcriber(Protocol):
    """Implementations may transcribe supplied audio; no provider is selected here."""

    supported_formats: frozenset[str]

    def transcribe(
        self, audio: bytes, audio_mime_type: str
    ) -> Sequence[TranscriptSegment]: ...


class AnalysisResult(Protocol):
    summary: str | None
    intent: str | None
    urgency: str | None
    extracted_details: dict[str, object] | list[object] | None
    mode_classification: ModeClassification | None


@runtime_checkable
class Analyzer(Protocol):
    """Provider-independent contract for analyzing an existing transcript."""

    def analyze(
        self,
        transcript: Sequence[TranscriptSegment],
        context: dict[str, object] | None = None,
    ) -> AnalysisResult: ...


@runtime_checkable
class Classifier(Protocol):
    """Classify structured contextual signals without model or network access."""

    def classify(
        self,
        signals: Sequence[StructuredSignal],
    ) -> ModeClassification: ...
