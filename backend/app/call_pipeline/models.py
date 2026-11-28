import json
from enum import Enum
from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.request_limits import (
    MAX_EXTRACTED_DETAILS_BYTES,
    MAX_EXTRACTED_DETAILS_DEPTH,
    MAX_EXTRACTED_DETAILS_ITEMS,
    MAX_TRANSCRIPT_SEGMENTS,
    MAX_TRANSCRIPT_SERIALIZED_BYTES,
    MAX_TRANSCRIPT_TEXT_BYTES,
    validate_json_value_limits,
)


class CallSource(str, Enum):
    RECORDED_AUDIO = "recorded_audio"
    IN_APP_MICROPHONE = "in_app_microphone"
    BLUETOOTH_HFP = "bluetooth_hfp"


class CallMode(str, Enum):
    HOSPITAL = "Hospital"
    BUSY = "Busy"
    EMERGENCY = "Emergency"
    TRAVEL = "Travel"
    NORMAL = "Normal"
    UNKNOWN = "Unknown"


class ModeClassification(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: CallMode
    confidence: float = Field(ge=0, le=1)
    rationale: str = Field(min_length=1, max_length=2000)
    evidence: list[str] = Field(default_factory=list, max_length=50)

    @field_validator("evidence")
    @classmethod
    def validate_evidence_length(cls, value: list[str]) -> list[str]:
        if any(len(item) > 1000 for item in value):
            raise ValueError("classification evidence items must not exceed 1000 characters")
        return value


class TranscriptSegment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=200)
    start_ms: int = Field(ge=0, le=9_223_372_036_854_775_807)
    end_ms: int = Field(ge=0, le=9_223_372_036_854_775_807)
    text: str = Field(max_length=20000)
    speaker: str = Field(min_length=1, max_length=200)
    confidence: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def validate_time_range(self):
        if self.end_ms < self.start_ms:
            raise ValueError("end_ms must be greater than or equal to start_ms")
        return self


class CallSession(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=200)
    created_at: datetime
    source: CallSource
    source_external_confirmed: bool = False
    status: str = Field(min_length=1, max_length=100)
    caller_name: str | None = Field(default=None, max_length=500)
    phone_number: str | None = Field(default=None, max_length=100)
    transcript_segments: list[TranscriptSegment] = Field(
        default_factory=list, max_length=MAX_TRANSCRIPT_SEGMENTS
    )
    summary: str | None = Field(default=None, max_length=20000)
    intent: str | None = Field(default=None, max_length=2000)
    urgency: str | None = Field(default=None, max_length=200)
    extracted_details: dict[str, object] | list[object] | None = None
    mode_classification: ModeClassification | None = None

    @field_validator("created_at")
    @classmethod
    def normalize_created_at(cls, value: datetime) -> datetime:
        if value.utcoffset() is None:
            raise ValueError("created_at must include a timezone")
        return value.astimezone(timezone.utc)

    @model_validator(mode="after")
    def validate_source_and_segment_ids(self):
        if (
            self.source is CallSource.BLUETOOTH_HFP
            and not self.source_external_confirmed
        ):
            raise ValueError(
                "bluetooth_hfp requires confirmed external audio"
            )
        segment_ids = [segment.id for segment in self.transcript_segments]
        if len(segment_ids) != len(set(segment_ids)):
            raise ValueError("transcript segment IDs must be unique per session")

        transcript_text_bytes = sum(
            len(segment.text.encode("utf-8")) for segment in self.transcript_segments
        )
        if transcript_text_bytes > MAX_TRANSCRIPT_TEXT_BYTES:
            raise ValueError(
                "transcript text must not exceed "
                f"{MAX_TRANSCRIPT_TEXT_BYTES} aggregate UTF-8 bytes"
            )

        transcript_json = [
            segment.model_dump(mode="json") for segment in self.transcript_segments
        ]
        serialized_transcript_bytes = len(
            json.dumps(
                transcript_json,
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8")
        )
        if serialized_transcript_bytes > MAX_TRANSCRIPT_SERIALIZED_BYTES:
            raise ValueError(
                "serialized transcript must not exceed "
                f"{MAX_TRANSCRIPT_SERIALIZED_BYTES} bytes"
            )

        if self.extracted_details is not None:
            validate_json_value_limits(
                self.extracted_details,
                max_items=MAX_EXTRACTED_DETAILS_ITEMS,
                max_depth=MAX_EXTRACTED_DETAILS_DEPTH,
                max_serialized_bytes=MAX_EXTRACTED_DETAILS_BYTES,
                label="extracted_details",
            )
        return self


class SignalCategory(str, Enum):
    CONVERSATION_CONTEXT = "conversation_context"
    CALLER_CONTEXT = "caller_context"
    CALENDAR_CONTEXT = "calendar_context"
    LOCATION_CONTEXT = "location_context"
    DEVICE_CONTEXT = "device_context"
    USER_CONTEXT = "user_context"


class StructuredSignal(BaseModel):
    """A pre-interpreted contextual signal; it is not raw transcript text."""

    model_config = ConfigDict(extra="forbid")

    category: SignalCategory
    mode: CallMode
    weight: float = Field(gt=0, le=1)
    context: str = Field(min_length=1, max_length=500)
    evidence: str = Field(min_length=1, max_length=1000)
