"""Strict, provider-neutral schemas for isolated STT benchmark data."""

from __future__ import annotations

from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


FIXTURE_STATUS = "unapproved_planning_fixture"

Identifier = Annotated[
    str,
    StringConstraints(
        strict=True,
        strip_whitespace=True,
        min_length=1,
        max_length=96,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$",
    ),
]
TokenText = Annotated[
    str,
    StringConstraints(strict=True, min_length=1, max_length=128, pattern=r"^\S+$"),
]
BoundedName = Annotated[
    str,
    StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=96),
]
Seconds = Annotated[float, Field(strict=True, ge=0, le=86_400)]
Probability = Annotated[float, Field(strict=True, ge=0, le=1)]


class StrictModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class LanguageLabel(StrEnum):
    TELUGU_INDIA = "te-IN"
    ENGLISH_INDIA = "en-IN"
    UNDETERMINED = "und"


class SpeechMode(StrEnum):
    TELUGU = "te-IN"
    ENGLISH = "en-IN"
    CODE_SWITCH = "code-switch"


class DatasetSplit(StrEnum):
    TRAIN = "train"
    DEVELOPMENT = "development"
    TEST = "test"


class WordAnnotation(StrictModel):
    word_id: Identifier
    start_seconds: Seconds
    end_seconds: Seconds
    text: TokenText
    speaker_id: Identifier | None
    language: LanguageLabel
    kind: Literal["speech", "unintelligible"] = "speech"

    @model_validator(mode="after")
    def validate_interval_and_kind(self) -> WordAnnotation:
        if self.end_seconds <= self.start_seconds:
            raise ValueError("word end_seconds must be greater than start_seconds")
        if self.kind == "unintelligible" and (
            self.text != "[unintelligible]" or self.language != LanguageLabel.UNDETERMINED
        ):
            raise ValueError(
                "unintelligible words must use the fixed marker and language 'und'"
            )
        if self.kind == "speech" and self.language == LanguageLabel.UNDETERMINED:
            raise ValueError("speech words require a known language label")
        return self


class NonSpeechEvent(StrictModel):
    event_id: Identifier
    start_seconds: Seconds
    end_seconds: Seconds
    event_type: Literal["laughter", "cough", "breath", "other_non_speech"]
    speaker_id: Identifier | None

    @model_validator(mode="after")
    def validate_interval(self) -> NonSpeechEvent:
        if self.end_seconds <= self.start_seconds:
            raise ValueError("event end_seconds must be greater than start_seconds")
        return self


class OverlapGroup(StrictModel):
    overlap_group_id: Identifier
    start_seconds: Seconds
    end_seconds: Seconds
    member_ids: tuple[Identifier, ...] = Field(min_length=2, max_length=32)

    @model_validator(mode="after")
    def validate_group(self) -> OverlapGroup:
        if self.end_seconds <= self.start_seconds:
            raise ValueError("overlap end_seconds must be greater than start_seconds")
        if len(set(self.member_ids)) != len(self.member_ids):
            raise ValueError("overlap member_ids must be unique")
        return self


class Annotation(StrictModel):
    annotation_id: Identifier
    annotator_id: Identifier
    speakers: tuple[Identifier, ...] = Field(max_length=32)
    words: tuple[WordAnnotation, ...] = Field(max_length=100_000)
    events: tuple[NonSpeechEvent, ...] = Field(max_length=10_000)
    overlap_groups: tuple[OverlapGroup, ...] = Field(max_length=10_000)

    @model_validator(mode="after")
    def validate_references_and_overlaps(self) -> Annotation:
        if len(set(self.speakers)) != len(self.speakers):
            raise ValueError("speaker identifiers must be unique within an annotation")

        element_ids: set[str] = set()
        element_intervals: dict[str, tuple[float, float, str | None]] = {}
        for item in (*self.words, *self.events):
            item_id = item.word_id if isinstance(item, WordAnnotation) else item.event_id
            if item_id in element_ids:
                raise ValueError("word and event identifiers must be unique")
            element_ids.add(item_id)
            speaker_id = item.speaker_id
            if speaker_id is not None and speaker_id not in self.speakers:
                raise ValueError(f"unknown speaker reference: {speaker_id}")
            element_intervals[item_id] = (
                item.start_seconds,
                item.end_seconds,
                speaker_id,
            )

        group_ids: set[str] = set()
        for group in self.overlap_groups:
            if group.overlap_group_id in group_ids:
                raise ValueError("overlap group identifiers must be unique")
            group_ids.add(group.overlap_group_id)
            if any(member_id not in element_intervals for member_id in group.member_ids):
                raise ValueError("overlap group references an unknown word or event")
            members = [element_intervals[member_id] for member_id in group.member_ids]
            shared_start = max(interval[0] for interval in members)
            shared_end = min(interval[1] for interval in members)
            if shared_end <= shared_start:
                raise ValueError("overlap members must have a positive shared interval")
            if group.start_seconds < shared_start or group.end_seconds > shared_end:
                raise ValueError("overlap group bounds must fit the shared member interval")
            known_speakers = {interval[2] for interval in members if interval[2] is not None}
            if len(known_speakers) < 2:
                raise ValueError("overlap groups must identify at least two speakers")
        return self


class Adjudication(StrictModel):
    adjudicator_id: Identifier
    source_annotation_ids: tuple[Identifier, Identifier]
    resolved_annotation: Annotation

    @model_validator(mode="after")
    def validate_adjudication(self) -> Adjudication:
        if self.source_annotation_ids[0] == self.source_annotation_ids[1]:
            raise ValueError("adjudication must reference two distinct annotations")
        if self.resolved_annotation.annotator_id != self.adjudicator_id:
            raise ValueError("resolved annotation annotator must be the adjudicator")
        return self


class GoldAnnotationRecord(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    fixture_status: Literal["unapproved_planning_fixture"] = FIXTURE_STATUS
    record_id: Identifier
    clip_id: Identifier
    clip_duration_seconds: Annotated[float, Field(strict=True, gt=0, le=86_400)]
    independent_annotations: tuple[Annotation, Annotation]
    adjudication: Adjudication

    @model_validator(mode="after")
    def validate_gold_record(self) -> GoldAnnotationRecord:
        first, second = self.independent_annotations
        if first.annotation_id == second.annotation_id:
            raise ValueError("independent annotation identifiers must be distinct")
        if first.annotator_id == second.annotator_id:
            raise ValueError("independent annotations require different annotators")
        if self.adjudication.adjudicator_id in {first.annotator_id, second.annotator_id}:
            raise ValueError("adjudicator must be independent of both annotators")
        expected_sources = {first.annotation_id, second.annotation_id}
        if set(self.adjudication.source_annotation_ids) != expected_sources:
            raise ValueError("adjudication must reference both independent annotations")

        annotations = (*self.independent_annotations, self.adjudication.resolved_annotation)
        annotation_ids = [annotation.annotation_id for annotation in annotations]
        if len(set(annotation_ids)) != len(annotation_ids):
            raise ValueError("all annotation identifiers must be distinct")
        for annotation in annotations:
            for item in (*annotation.words, *annotation.events):
                if item.end_seconds > self.clip_duration_seconds:
                    raise ValueError("annotation time bounds exceed clip duration")
        return self


class FailureCode(StrEnum):
    TIMEOUT = "timeout"
    RATE_LIMITED = "rate_limited"
    PROVIDER_ERROR = "provider_error"
    INVALID_RESPONSE = "invalid_response"
    UNSUPPORTED_INPUT = "unsupported_input"
    CANCELLED = "cancelled"


class FailureDetails(StrictModel):
    code: FailureCode
    retryable: bool


class ProviderAttempt(StrictModel):
    """Content-free metadata for one provider attempt in a benchmark run."""

    attempt_number: Annotated[int, Field(strict=True, ge=1, le=6)]
    status: Literal["succeeded", "failed"]
    latency_ms: Annotated[int, Field(strict=True, ge=0, le=86_400_000)]
    cost_usd: Annotated[
        Decimal,
        Field(
            strict=True,
            ge=Decimal("0"),
            le=Decimal("10000"),
            max_digits=12,
            decimal_places=6,
        ),
    ] | None = None
    billable: bool = False
    failure: FailureDetails | None = None

    @model_validator(mode="after")
    def validate_attempt(self) -> ProviderAttempt:
        if self.status == "failed" and self.failure is None:
            raise ValueError("failed attempts require failure details")
        if self.status == "succeeded" and self.failure is not None:
            raise ValueError("successful attempts cannot include failure details")
        return self


class ProviderMetadata(StrictModel):
    """Bounded allowlist of provider-native scalar metadata; arbitrary keys are rejected."""

    request_id: Annotated[str, StringConstraints(strict=True, max_length=128)] | None = None
    region: Annotated[str, StringConstraints(strict=True, max_length=64)] | None = None
    response_format: Annotated[str, StringConstraints(strict=True, max_length=48)] | None = None
    model_revision: Annotated[str, StringConstraints(strict=True, max_length=64)] | None = None
    provider_status: Annotated[str, StringConstraints(strict=True, max_length=48)] | None = None
    finish_reason: Annotated[str, StringConstraints(strict=True, max_length=48)] | None = None
    input_audio_seconds: Annotated[float, Field(strict=True, ge=0, le=86_400)] | None = None
    output_audio_seconds: Annotated[float, Field(strict=True, ge=0, le=86_400)] | None = None
    input_units: Annotated[int, Field(strict=True, ge=0, le=10_000_000)] | None = None
    output_units: Annotated[int, Field(strict=True, ge=0, le=10_000_000)] | None = None


class WordResult(StrictModel):
    word_id: Identifier
    start_seconds: Seconds
    end_seconds: Seconds
    text: TokenText
    speaker_id: Identifier | None
    language: LanguageLabel
    confidence: Probability | None = None

    @model_validator(mode="after")
    def validate_interval(self) -> WordResult:
        if self.end_seconds <= self.start_seconds:
            raise ValueError("word end_seconds must be greater than start_seconds")
        return self


class ResultEnvelope(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    fixture_status: Literal["unapproved_planning_fixture"] = FIXTURE_STATUS
    run_id: Identifier
    clip_id: Identifier
    clip_duration_seconds: Annotated[float, Field(strict=True, gt=0, le=86_400)]
    provider: BoundedName
    model: BoundedName
    status: Literal["succeeded", "failed"]
    latency_ms: Annotated[int, Field(strict=True, ge=0, le=86_400_000)]
    retry_count: Annotated[int, Field(strict=True, ge=0, le=5)] = 0
    attempts: tuple[ProviderAttempt, ...] = Field(default=(), max_length=6)
    cost_usd: Annotated[
        Decimal, Field(strict=True, ge=Decimal("0"), le=Decimal("10000"), max_digits=12, decimal_places=6)
    ] | None = None
    speaker_ids: tuple[Identifier, ...] = Field(max_length=32)
    words: tuple[WordResult, ...] = Field(max_length=100_000)
    failure: FailureDetails | None = None
    provider_metadata: ProviderMetadata | None = None

    @model_validator(mode="after")
    def validate_result(self) -> ResultEnvelope:
        if self.retry_count and not self.attempts:
            raise ValueError("retry outcomes require explicit attempt records")
        if self.attempts:
            if len(self.attempts) != self.retry_count + 1:
                raise ValueError("attempt count must equal retry_count + 1")
            if tuple(attempt.attempt_number for attempt in self.attempts) != tuple(
                range(1, len(self.attempts) + 1)
            ):
                raise ValueError("attempt numbers must be ordered and contiguous")
            if any(
                attempt.status != "failed" for attempt in self.attempts[:-1]
            ):
                raise ValueError("attempts may continue only after a failed attempt")
            if any(
                attempt.failure is None or not attempt.failure.retryable
                for attempt in self.attempts[:-1]
            ):
                raise ValueError("a later attempt requires a retryable prior failure")
            if self.attempts[-1].status != self.status:
                raise ValueError("final attempt status must match the result status")
            if self.attempts[-1].failure != self.failure:
                raise ValueError("final attempt failure details must match the result")
            if (
                self.cost_usd is not None
                and all(attempt.cost_usd is not None for attempt in self.attempts)
                and sum(
                    (
                        attempt.cost_usd or Decimal("0")
                        for attempt in self.attempts
                    ),
                    Decimal("0"),
                )
                != self.cost_usd
            ):
                raise ValueError("result cost must equal the sum of attempt costs")
        if len(set(self.speaker_ids)) != len(self.speaker_ids):
            raise ValueError("result speaker identifiers must be unique")
        word_ids: set[str] = set()
        for word in self.words:
            if word.word_id in word_ids:
                raise ValueError("result word identifiers must be unique")
            word_ids.add(word.word_id)
            if word.speaker_id is not None and word.speaker_id not in self.speaker_ids:
                raise ValueError(f"unknown speaker reference: {word.speaker_id}")
            if word.end_seconds > self.clip_duration_seconds:
                raise ValueError("result word time bounds exceed clip duration")
        if self.status == "succeeded":
            if self.failure is not None:
                raise ValueError("successful results cannot include failure details")
        else:
            if self.failure is None:
                raise ValueError("failed results require a failure code")
            if self.words or self.speaker_ids:
                raise ValueError("failed results cannot include transcript words or speakers")
        return self
