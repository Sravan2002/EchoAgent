"""Reproducible, provider-neutral benchmark run metadata."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Literal

from pydantic import Field, field_validator

from .dataset import DatasetManifest
from .metrics import DEFAULT_METRICS_CONFIG, MetricsConfig
from .models import DatasetSplit, Identifier, StrictModel
from .normalization import NORMALIZATION_VERSION


class AudioPreparationConfig(StrictModel):
    """Describes preparation settings; this module does not process audio."""

    sample_rate_hz: int = Field(strict=True, gt=0, le=384_000)
    channels: int = Field(strict=True, ge=1, le=8)
    encoding: Literal["pcm_s16le", "pcm_s24le", "float32", "unknown"]
    trim_silence: bool
    loudness_normalization: Literal["none", "peak", "rms", "unknown"]
    configuration_version: Identifier


class MetricConfiguration(StrictModel):
    normalization_version: Literal["echo-normalization/1.0.0"] = NORMALIZATION_VERSION
    der_collar_seconds: float = Field(strict=True, ge=0, le=10)
    timing_tolerance_seconds: float = Field(strict=True, ge=0, le=10)
    bootstrap_seed: int = Field(strict=True, ge=0)
    bootstrap_resamples: int = Field(strict=True, ge=1, le=1_000_000)
    bootstrap_confidence: float = Field(strict=True, gt=0, lt=1)
    policy_status: Literal["provisional_unapproved"] = "provisional_unapproved"

    @classmethod
    def from_metrics_config(
        cls, config: MetricsConfig = DEFAULT_METRICS_CONFIG
    ) -> MetricConfiguration:
        return cls(
            der_collar_seconds=config.der_collar_seconds,
            timing_tolerance_seconds=config.timing_tolerance_seconds,
            bootstrap_seed=config.bootstrap_seed,
            bootstrap_resamples=config.bootstrap_resamples,
            bootstrap_confidence=config.bootstrap_confidence,
        )


class QualityThresholds(StrictModel):
    """Candidate thresholds remain unapproved and are never applied implicitly."""

    wer_max: float | None = Field(default=None, strict=True, ge=0)
    cer_max: float | None = Field(default=None, strict=True, ge=0)
    der_max: float | None = Field(default=None, strict=True, ge=0)
    timing_within_tolerance_min: float | None = Field(
        default=None, strict=True, ge=0, le=1
    )
    terminal_failure_rate_max: float | None = Field(
        default=None, strict=True, ge=0, le=1
    )
    policy_status: Literal["provisional_unapproved"] = "provisional_unapproved"


class RunManifest(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    fixture_status: Literal["unapproved_planning_fixture"] = (
        "unapproved_planning_fixture"
    )
    run_id: Identifier
    dataset_id: Identifier
    dataset_version: Identifier
    dataset_split: DatasetSplit
    dataset_catalog_sha256: str = Field(strict=True, pattern=r"^[a-f0-9]{64}$")
    gold_annotation_version: Identifier
    normalization_version: Literal["echo-normalization/1.0.0"] = NORMALIZATION_VERSION
    provider_adapter_id: Identifier
    provider_id: Identifier
    model_id: Identifier
    model_version: Identifier
    audio_preparation: AudioPreparationConfig
    metric_configuration: MetricConfiguration
    quality_thresholds: QualityThresholds = Field(default_factory=QualityThresholds)
    run_timestamp_utc: datetime

    @field_validator("run_timestamp_utc")
    @classmethod
    def require_utc_timestamp(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("run_timestamp_utc must be timezone-aware")
        if value.utcoffset().total_seconds() != 0:
            raise ValueError("run_timestamp_utc must use UTC")
        return value

    @property
    def configuration_sha256(self) -> str:
        """Fingerprint fixed scoring inputs, excluding run ID and timestamp."""
        values = self.model_dump(mode="json")
        values.pop("run_id")
        values.pop("run_timestamp_utc")
        payload = json.dumps(
            values, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    @classmethod
    def create(
        cls,
        *,
        run_id: str,
        dataset: DatasetManifest,
        provider_adapter_id: str,
        provider_id: str,
        model_id: str,
        model_version: str,
        audio_preparation: AudioPreparationConfig,
        metric_configuration: MetricConfiguration,
        quality_thresholds: QualityThresholds | None = None,
        run_timestamp_utc: datetime | None = None,
    ) -> RunManifest:
        """Construct a run manifest from a dataset manifest and fixed settings."""
        return cls(
            run_id=run_id,
            dataset_id=dataset.dataset_id,
            dataset_version=dataset.dataset_version,
            dataset_split=dataset.split,
            dataset_catalog_sha256=dataset.catalog_sha256,
            gold_annotation_version=dataset.gold_annotation_version,
            provider_adapter_id=provider_adapter_id,
            provider_id=provider_id,
            model_id=model_id,
            model_version=model_version,
            audio_preparation=audio_preparation,
            metric_configuration=metric_configuration,
            quality_thresholds=quality_thresholds or QualityThresholds(),
            run_timestamp_utc=run_timestamp_utc or datetime.now(timezone.utc),
        )


__all__ = [
    "AudioPreparationConfig",
    "MetricConfiguration",
    "QualityThresholds",
    "RunManifest",
]
