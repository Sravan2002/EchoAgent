"""Content-minimized deterministic scoring and subgroup reports."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Literal

from pydantic import Field, model_validator

from .dataset import DatasetManifest
from .manifest import RunManifest
from .metrics import (
    DEFAULT_METRICS_CONFIG,
    ErrorRate,
    MetricsConfig,
    character_error_rate_tokens,
    denominator_report,
    diarization_error_rate,
    operational_summary,
    speaker_cluster_bootstrap_ci,
    word_error_rate_tokens,
    word_timing_errors,
)
from .models import (
    DatasetSplit,
    Identifier,
    LanguageLabel,
    ResultEnvelope,
    SpeechMode,
    StrictModel,
    WordAnnotation,
)


class BenchmarkSample(StrictModel):
    """Synthetic-only scoring input; audio and identity fields are disallowed."""

    fixture_status: Literal["unapproved_planning_fixture"] = (
        "unapproved_planning_fixture"
    )
    clip_id: Identifier
    row_id: Identifier
    pair_id: Identifier
    split: DatasetSplit
    speech_mode: SpeechMode
    recording_condition: Literal[
        "clean_close_microphone",
        "mild_room_reverberation",
        "modest_microphone_distance_change",
        "low_level_controlled_background_sound",
    ]
    delivery_speed: Literal["slow", "comfortable", "brisk"]
    interaction_challenge: Literal["none", "disfluency", "interruption", "overlap"]
    reference_text: str = Field(strict=True, max_length=100_000)
    reference_words: tuple[WordAnnotation, ...] = Field(max_length=100_000)
    audio_duration_seconds: float = Field(strict=True, gt=0, le=86_400)
    result: ResultEnvelope | None = None
    quality_pass: bool | None = None
    quality_rule_id: str | None = Field(default=None, max_length=96)
    billable: bool = False

    @model_validator(mode="after")
    def validate_sample(self) -> BenchmarkSample:
        if self.quality_pass is not None and not self.quality_rule_id:
            raise ValueError("quality_pass requires an explicit quality_rule_id")
        expected_text = " ".join(word.text for word in self.reference_words)
        if self.reference_text != expected_text:
            raise ValueError("reference_text must match the ordered gold word records")
        if self.result is not None:
            if self.result.clip_id != self.clip_id:
                raise ValueError("result clip_id must match the sample")
            if abs(
                self.result.clip_duration_seconds - self.audio_duration_seconds
            ) > 1e-6:
                raise ValueError("result and sample durations must match")
        for word in self.reference_words:
            if word.end_seconds > self.audio_duration_seconds:
                raise ValueError("reference word exceeds sample duration")
            if (
                self.speech_mode == SpeechMode.TELUGU
                and word.language not in {LanguageLabel.TELUGU_INDIA, LanguageLabel.UNDETERMINED}
            ):
                raise ValueError("Telugu-only samples cannot contain English words")
            if (
                self.speech_mode == SpeechMode.ENGLISH
                and word.language not in {LanguageLabel.ENGLISH_INDIA, LanguageLabel.UNDETERMINED}
            ):
                raise ValueError("English-only samples cannot contain Telugu words")
        return self


def _result_words(sample: BenchmarkSample) -> list[dict[str, Any]]:
    if sample.result is None or sample.result.status != "succeeded":
        return []
    return [
        {
            "text": word.text,
            "start": word.start_seconds,
            "end": word.end_seconds,
            "speaker_id": word.speaker_id,
            "language": word.language.value,
        }
        for word in sample.result.words
    ]


def _speaker_intervals(words: list[Any]) -> list[dict[str, Any]]:
    return [
        {
            "start": word.start_seconds if isinstance(word, WordAnnotation) else word["start"],
            "end": word.end_seconds if isinstance(word, WordAnnotation) else word["end"],
            "speaker_id": word.speaker_id if isinstance(word, WordAnnotation) else word["speaker_id"],
        }
        for word in words
        if (
            word.speaker_id is not None
            if isinstance(word, WordAnnotation)
            else word["speaker_id"] is not None
        )
    ]


def _speaker_seconds(words: tuple[WordAnnotation, ...]) -> float:
    intervals: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for word in words:
        if word.speaker_id is not None:
            intervals[word.speaker_id].append(
                (word.start_seconds, word.end_seconds)
            )
    total = 0.0
    for speaker_intervals in intervals.values():
        merged: list[list[float]] = []
        for start, end in sorted(speaker_intervals):
            if not merged or start > merged[-1][1]:
                merged.append([start, end])
            else:
                merged[-1][1] = max(merged[-1][1], end)
        total += sum(end - start for start, end in merged)
    return total


def _unattributed_speaker_seconds(words: tuple[WordAnnotation, ...]) -> float:
    intervals = sorted(
        (word.start_seconds, word.end_seconds)
        for word in words
        if word.speaker_id is None
    )
    merged: list[list[float]] = []
    for start, end in intervals:
        if not merged or start > merged[-1][1]:
            merged.append([start, end])
        else:
            merged[-1][1] = max(merged[-1][1], end)
    return sum(end - start for start, end in merged)


def _speaker_streams(
    sample: BenchmarkSample,
    config: MetricsConfig,
) -> tuple[dict[tuple[str, Any], list[Any]], dict[tuple[str, Any], list[Any]]]:
    hypothesis_words = _result_words(sample)
    if sample.result is None or sample.result.status != "succeeded":
        hypothesis_words = []
    reference_intervals = _speaker_intervals(list(sample.reference_words))
    hypothesis_intervals = _speaker_intervals(hypothesis_words)
    reference_intervals.sort(
        key=lambda item: (item["start"], item["end"], str(item["speaker_id"]))
    )
    hypothesis_intervals.sort(
        key=lambda item: (item["start"], item["end"], str(item["speaker_id"]))
    )
    mapping = diarization_error_rate(
        reference_intervals, hypothesis_intervals, config=config
    ).speaker_mapping
    reverse_mapping = {hypothesis: reference for reference, hypothesis in mapping.items()}

    reference_streams: dict[tuple[str, Any], list[Any]] = defaultdict(list)
    hypothesis_streams: dict[tuple[str, Any], list[Any]] = defaultdict(list)
    for word in sample.reference_words:
        key = ("unattributed", "") if word.speaker_id is None else ("speaker", word.speaker_id)
        reference_streams[key].append(word)
    for word in hypothesis_words:
        speaker_id = word["speaker_id"]
        if speaker_id is None:
            key = ("unattributed", "")
        elif speaker_id in reverse_mapping:
            key = ("speaker", reverse_mapping[speaker_id])
        else:
            key = ("unmatched_hypothesis", speaker_id)
        hypothesis_streams[key].append(word)

    for stream in (*reference_streams.values(), *hypothesis_streams.values()):
        stream.sort(
            key=lambda word: (
                word.start_seconds if isinstance(word, WordAnnotation) else word["start"],
                word.end_seconds if isinstance(word, WordAnnotation) else word["end"],
            )
        )
    return reference_streams, hypothesis_streams


def _word_error_rate_for_sample(
    sample: BenchmarkSample, config: MetricsConfig
) -> ErrorRate:
    reference_streams, hypothesis_streams = _speaker_streams(sample, config)
    totals = [0, 0, 0, 0, 0, 0]
    for key in sorted(set(reference_streams) | set(hypothesis_streams), key=repr):
        reference = [word.text for word in reference_streams.get(key, [])]
        hypothesis = [
            word["text"] for word in hypothesis_streams.get(key, [])
        ]
        reference_words = reference_streams.get(key, [])
        hypothesis_words = hypothesis_streams.get(key, [])
        metric = word_error_rate_tokens(
            reference,
            hypothesis,
            reference_languages=[word.language.value for word in reference_words],
            hypothesis_languages=[word["language"] for word in hypothesis_words],
        )
        for index, field in enumerate(
            ("errors", "reference_units", "hypothesis_units", "substitutions", "deletions", "insertions")
        ):
            totals[index] += getattr(metric, field)
    return ErrorRate(
        errors=totals[0],
        reference_units=totals[1],
        hypothesis_units=totals[2],
        substitutions=totals[3],
        deletions=totals[4],
        insertions=totals[5],
        rate=totals[0] / totals[1] if totals[1] else None,
    )


def _combined_error_rate(
    rows: list[BenchmarkSample],
    *,
    character: bool,
    config: MetricsConfig = DEFAULT_METRICS_CONFIG,
) -> dict[str, Any]:
    totals = {
        "errors": 0,
        "reference_units": 0,
        "hypothesis_units": 0,
        "substitutions": 0,
        "deletions": 0,
        "insertions": 0,
        "empty_reference_clips": 0,
    }
    for sample in rows:
        if character:
            reference_streams, hypothesis_streams = _speaker_streams(sample, config)
            metrics = [
                character_error_rate_tokens(
                    [word.text for word in reference_streams.get(key, [])],
                    [word["text"] for word in hypothesis_streams.get(key, [])],
                    reference_languages=[
                        word.language.value for word in reference_streams.get(key, [])
                    ],
                    hypothesis_languages=[
                        word["language"] for word in hypothesis_streams.get(key, [])
                    ],
                )
                for key in sorted(
                    set(reference_streams) | set(hypothesis_streams), key=repr
                )
            ]
        else:
            metrics = [_word_error_rate_for_sample(sample, config)]
        for metric in metrics:
            for field in (
                "errors",
                "reference_units",
                "hypothesis_units",
                "substitutions",
                "deletions",
                "insertions",
            ):
                totals[field] += getattr(metric, field)
        if sum(metric.reference_units for metric in metrics) == 0:
            totals["empty_reference_clips"] += 1
    totals["rate"] = (
        totals["errors"] / totals["reference_units"]
        if totals["reference_units"]
        else None
    )
    return totals


def _combined_diarization(rows: list[BenchmarkSample], config: MetricsConfig) -> dict[str, Any]:
    missed = false_alarm = confusion = reference_speaker_seconds = scoring_seconds = 0.0
    ignored_unattributed_reference_speaker_seconds = 0.0
    unattributed_reference_words = 0
    clips_scored = 0
    for sample in rows:
        ignored_unattributed_reference_speaker_seconds += (
            _unattributed_speaker_seconds(sample.reference_words)
        )
        unattributed_reference_words += sum(
            word.speaker_id is None for word in sample.reference_words
        )
        hypothesis = _result_words(sample)
        if sample.result is None or sample.result.status != "succeeded":
            hypothesis = []
        reference = _speaker_intervals(list(sample.reference_words))
        hypothesized = _speaker_intervals(hypothesis)
        reference.sort(
            key=lambda item: (item["start"], item["end"], str(item["speaker_id"]))
        )
        hypothesized.sort(
            key=lambda item: (item["start"], item["end"], str(item["speaker_id"]))
        )
        if not reference and not hypothesized:
            continue
        metric = diarization_error_rate(reference, hypothesized, config=config)
        missed += metric.missed_speaker_seconds
        false_alarm += metric.false_alarm_speaker_seconds
        confusion += metric.speaker_confusion_seconds
        reference_speaker_seconds += metric.reference_speaker_seconds
        scoring_seconds += metric.scoring_seconds
        clips_scored += 1
    return {
        "clips_scored": clips_scored,
        "missed_speaker_seconds": missed,
        "false_alarm_speaker_seconds": false_alarm,
        "speaker_confusion_seconds": confusion,
        "reference_speaker_seconds": reference_speaker_seconds,
        "ignored_unattributed_reference_speaker_seconds": (
            ignored_unattributed_reference_speaker_seconds
        ),
        "unattributed_reference_words": unattributed_reference_words,
        "scoring_seconds": scoring_seconds,
        "rate": (
            (missed + false_alarm + confusion) / reference_speaker_seconds
            if reference_speaker_seconds
            else None
        ),
    }


def _combined_timing(rows: list[BenchmarkSample], config: MetricsConfig) -> dict[str, Any]:
    matched = within = reference_words = hypothesis_words = 0
    timing_evaluable = timing_failures = 0
    start_abs = end_abs = midpoint_abs = duration_abs = 0.0
    start_bias = end_bias = 0.0
    start_errors: list[float] = []
    end_errors: list[float] = []
    clips_scored = 0
    for sample in rows:
        reference_streams, hypothesis_streams = _speaker_streams(sample, config)
        clip_evaluable = 0
        for key in sorted(set(reference_streams) | set(hypothesis_streams), key=repr):
            metric = word_timing_errors(
                [
                    {
                        "text": word.text,
                        "start": word.start_seconds,
                        "end": word.end_seconds,
                        "language": word.language.value,
                    }
                    for word in reference_streams.get(key, [])
                ],
                hypothesis_streams.get(key, []),
                config=config,
            )
            reference_words += metric.reference_words
            hypothesis_words += metric.hypothesis_words
            timing_evaluable += metric.timing_evaluable_words
            timing_failures += metric.timing_failure_words
            clip_evaluable += metric.timing_evaluable_words
            if metric.matched_words:
                matched += metric.matched_words
                within += metric.within_tolerance_words
                start_abs += (metric.start_mae_seconds or 0) * metric.matched_words
                end_abs += (metric.end_mae_seconds or 0) * metric.matched_words
                midpoint_abs += (metric.midpoint_mae_seconds or 0) * metric.matched_words
                duration_abs += (metric.duration_mae_seconds or 0) * metric.matched_words
                start_bias += (metric.start_bias_seconds or 0) * metric.matched_words
                end_bias += (metric.end_bias_seconds or 0) * metric.matched_words
                start_errors.extend(metric.start_absolute_errors_seconds)
                end_errors.extend(metric.end_absolute_errors_seconds)
        if clip_evaluable:
            clips_scored += 1
    return {
        "clips_scored": clips_scored,
        "matched_words": matched,
        "timing_evaluable_words": timing_evaluable,
        "timing_failure_words": timing_failures,
        "reference_words": reference_words,
        "hypothesis_words": hypothesis_words,
        "tolerance_seconds": config.timing_tolerance_seconds,
        "within_tolerance_words": within,
        "within_tolerance_rate": (
            within / timing_evaluable if timing_evaluable else None
        ),
        "start_mae_seconds": start_abs / matched if matched else None,
        "end_mae_seconds": end_abs / matched if matched else None,
        "start_median_absolute_seconds": _linear_quantile(start_errors, 0.5),
        "end_median_absolute_seconds": _linear_quantile(end_errors, 0.5),
        "start_p95_absolute_seconds": _linear_quantile(start_errors, 0.95),
        "end_p95_absolute_seconds": _linear_quantile(end_errors, 0.95),
        "midpoint_mae_seconds": midpoint_abs / matched if matched else None,
        "duration_mae_seconds": duration_abs / matched if matched else None,
        "start_bias_seconds": start_bias / matched if matched else None,
        "end_bias_seconds": end_bias / matched if matched else None,
    }


def _linear_quantile(values: list[float], probability: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction


def _section(rows: list[BenchmarkSample], config: MetricsConfig) -> dict[str, Any]:
    successful = [
        row for row in rows
        if row.result is not None and row.result.status == "succeeded"
    ]
    operational_rows = []
    attempt_rows: list[dict[str, Any]] = []
    for row in rows:
        result = row.result
        succeeded = result is not None and result.status == "succeeded"
        operational_rows.append(
            {
                "success": succeeded,
                "failure_category": (
                    "missing_result"
                    if result is None
                    else result.failure.code.value
                    if result.failure is not None
                    else "unknown_failure"
                ),
                "retry_count": result.retry_count if result is not None else 0,
                "billable": row.billable,
                "cost": float(result.cost_usd or 0) if result is not None else 0,
                "latency_ms": result.latency_ms if result is not None else None,
                "audio_duration_seconds": row.audio_duration_seconds,
                "valid": succeeded,
                "quality_pass": row.quality_pass is True,
            }
        )
        if result is None:
            attempt_rows.append(
                {
                    "success": False,
                    "failure_category": "missing_result",
                    "retry_count": 0,
                    "billable": False,
                    "cost": 0,
                    "latency_ms": None,
                    "audio_duration_seconds": 0,
                    "valid": False,
                }
            )
        if result is not None:
            attempts = result.attempts
            if not attempts:
                attempt_rows.append(
                    {
                        "success": succeeded,
                        "failure_category": (
                            result.failure.code.value
                            if result.failure is not None
                            else "unknown_failure"
                        ),
                        "retry_count": 0,
                        "billable": row.billable,
                        "cost": float(result.cost_usd or 0),
                        "latency_ms": result.latency_ms,
                        "audio_duration_seconds": 0,
                        "valid": False,
                    }
                )
            else:
                for attempt in attempts:
                    attempt_rows.append(
                        {
                            "success": attempt.status == "succeeded",
                            "failure_category": (
                                attempt.failure.code.value
                                if attempt.failure is not None
                                else "unknown_failure"
                            ),
                            "retry_count": 0,
                            "billable": attempt.billable,
                            "cost": float(attempt.cost_usd or 0),
                            "latency_ms": attempt.latency_ms,
                            "audio_duration_seconds": 0,
                            "valid": False,
                        }
                    )

    denominator_rows = [
        {
            "reference_text": row.reference_text,
            "audio_duration_seconds": row.audio_duration_seconds,
            "reference_speaker_seconds": _speaker_seconds(row.reference_words),
            "valid": row.result is not None and row.result.status == "succeeded",
            "quality_pass": row.quality_pass is True,
        }
        for row in rows
    ]
    wer = _combined_error_rate(rows, character=False, config=config)
    cer = _combined_error_rate(rows, character=True, config=config)
    denominators = denominator_report(denominator_rows).__dict__
    denominators["reference_words"] = wer["reference_units"]
    denominators["reference_graphemes"] = cer["reference_units"]
    terminal_operations = operational_summary(operational_rows)
    attempt_operations = operational_summary(attempt_rows)
    operations = {
        **terminal_operations.__dict__,
        "terminal_clips": terminal_operations.records,
        "terminal_clip_failure_rate": terminal_operations.failure_rate,
        "cost_per_eligible_submitted_minute": (
            terminal_operations.cost_per_submitted_minute
        ),
        "eligible_attempts": attempt_operations.records,
        "attempt_failure_rate": attempt_operations.failure_rate,
        "attempt_failure_categories": attempt_operations.categorized_failures,
        "attempt_latency_observations": attempt_operations.latency_observations,
        "attempt_latency_p50_ms": attempt_operations.latency_p50_ms,
        "attempt_latency_p95_ms": attempt_operations.latency_p95_ms,
        "attempt_billable_failures": attempt_operations.billable_failures,
        "attempt_billable_failure_cost": attempt_operations.billable_failure_cost,
        "attempt_total_cost": attempt_operations.total_cost,
        "clips_without_provider_result": sum(
            row.result is None for row in rows
        ),
    }
    return {
        "counts": {
            "clips": len(rows),
            "successful_results": len(successful),
            "failed_results": len(rows) - len(successful),
            "missing_results": sum(row.result is None for row in rows),
            "quality_pass_clips": sum(
                row.quality_pass is True
                and row.result is not None
                and row.result.status == "succeeded"
                for row in rows
            ),
            "quality_pass_claimed_on_invalid_clips": sum(
                row.quality_pass is True
                and (row.result is None or row.result.status != "succeeded")
                for row in rows
            ),
            "quality_rule_ids": sorted(
                {row.quality_rule_id for row in rows if row.quality_rule_id}
            ),
        },
        "denominators": denominators,
        "wer": wer,
        "cer": cer,
        "der": _combined_diarization(rows, config),
        "word_timing": _combined_timing(rows, config),
        "operations": operations,
    }


def _clustered_statistic(
    rows: list[dict[str, Any]], metric_name: str, config: MetricsConfig
) -> float | None:
    samples = [row["sample"] for row in rows]
    if metric_name == "wer":
        return _combined_error_rate(samples, character=False, config=config)["rate"]
    if metric_name == "cer":
        return _combined_error_rate(samples, character=True, config=config)["rate"]
    if metric_name == "der":
        return _combined_diarization(samples, config)["rate"]
    if metric_name == "word_timing_within_tolerance":
        return _combined_timing(samples, config)["within_tolerance_rate"]
    raise ValueError(f"unsupported clustered metric: {metric_name}")


def _clustered_confidence_intervals(
    rows: list[BenchmarkSample], config: MetricsConfig
) -> dict[str, Any]:
    bootstrap_rows = [
        {"pair_id": row.pair_id, "sample": row}
        for row in rows
    ]
    return {
        metric_name: speaker_cluster_bootstrap_ci(
            bootstrap_rows,
            lambda sampled, name=metric_name: _clustered_statistic(
                sampled, name, config
            ),
            cluster_field="pair_id",
            config=config,
        ).__dict__
        for metric_name in (
            "wer",
            "cer",
            "der",
            "word_timing_within_tolerance",
        )
    }


def _dataset_completeness(
    rows: list[BenchmarkSample], dataset: DatasetManifest
) -> dict[str, Any]:
    supplied = {row.row_id for row in rows}
    missing = sorted(row.row_id for row in dataset.rows if row.row_id not in supplied)
    return {
        "manifest_rows": len(dataset.rows),
        "supplied_clips": len(rows),
        "missing_manifest_rows": len(missing),
        "missing_row_ids": missing,
        "complete": not missing,
    }


def score_dataset(
    samples: tuple[BenchmarkSample, ...] | list[BenchmarkSample],
    dataset: DatasetManifest,
    run: RunManifest,
    *,
    require_complete: bool = False,
) -> dict[str, Any]:
    """Score only supplied fixture results; never logs or returns transcript text.

    Partial inputs are scored over the supplied clips only and flagged under
    ``dataset_completeness``; ``require_complete=True`` rejects them instead.
    """
    rows = sorted(samples, key=lambda row: row.clip_id)
    if run.dataset_id != dataset.dataset_id or run.dataset_version != dataset.dataset_version:
        raise ValueError("run manifest dataset identity/version mismatch")
    if (
        run.dataset_split != dataset.split
        or run.dataset_catalog_sha256 != dataset.catalog_sha256
        or run.gold_annotation_version != dataset.gold_annotation_version
    ):
        raise ValueError("run manifest does not match the dataset manifest")
    if run.normalization_version != run.metric_configuration.normalization_version:
        raise ValueError("run normalization versions do not match")
    if len({row.clip_id for row in rows}) != len(rows):
        raise ValueError("clip identifiers must be unique within a run")
    if len({row.row_id for row in rows}) != len(rows):
        raise ValueError("planned row identifiers must be unique within a run")
    manifest_rows = {row.row_id: row for row in dataset.rows}
    if any(row.row_id not in manifest_rows for row in rows):
        raise ValueError("sample row is not present in the dataset manifest")
    if any(manifest_rows[row.row_id].pair_id != row.pair_id for row in rows):
        raise ValueError("sample speaker pair does not match the dataset manifest")
    if any(manifest_rows[row.row_id].speech_mode != row.speech_mode for row in rows):
        raise ValueError("sample speech mode does not match the dataset manifest")
    if any(
        manifest_rows[row.row_id].delivery_speed != row.delivery_speed
        or manifest_rows[row.row_id].recording_condition != row.recording_condition
        or manifest_rows[row.row_id].interaction_challenge
        != row.interaction_challenge
        for row in rows
    ):
        raise ValueError("sample subgroup metadata does not match the dataset manifest")
    if any(row.split != dataset.split for row in rows):
        raise ValueError("sample split does not match the dataset manifest")
    if any(row.result is not None and row.result.run_id != run.run_id for row in rows):
        raise ValueError("provider results must belong to this run")
    if any(
        row.result is not None
        and (row.result.provider != run.provider_id or row.result.model != run.model_id)
        for row in rows
    ):
        raise ValueError("provider results must match the run provider/model identifiers")
    completeness = _dataset_completeness(rows, dataset)
    if require_complete and not completeness["complete"]:
        raise ValueError(
            f"dataset is incomplete: {completeness['missing_manifest_rows']} "
            "manifest rows have no supplied sample"
        )

    config = MetricsConfig(
        der_collar_seconds=run.metric_configuration.der_collar_seconds,
        timing_tolerance_seconds=run.metric_configuration.timing_tolerance_seconds,
        bootstrap_seed=run.metric_configuration.bootstrap_seed,
        bootstrap_resamples=run.metric_configuration.bootstrap_resamples,
        bootstrap_confidence=run.metric_configuration.bootstrap_confidence,
    )
    by_mode: dict[str, list[BenchmarkSample]] = defaultdict(list)
    by_condition: dict[str, list[BenchmarkSample]] = defaultdict(list)
    by_delivery_speed: dict[str, list[BenchmarkSample]] = defaultdict(list)
    by_challenge: dict[str, list[BenchmarkSample]] = defaultdict(list)
    for row in rows:
        by_mode[row.speech_mode.value].append(row)
        by_condition[row.recording_condition].append(row)
        by_delivery_speed[row.delivery_speed].append(row)
        by_challenge[row.interaction_challenge].append(row)

    confidence_intervals_by_mode: dict[str, Any] = {}
    for mode, mode_rows in sorted(by_mode.items()):
        confidence_intervals_by_mode[mode] = _clustered_confidence_intervals(
            mode_rows, config
        )
    confidence_intervals = {
        "overall": _clustered_confidence_intervals(rows, config),
        "by_speech_mode": confidence_intervals_by_mode,
    }

    return {
        "report_schema_version": "1.0",
        "fixture_status": "unapproved_planning_fixture",
        "run_manifest": run.model_dump(mode="json"),
        "configuration_sha256": run.configuration_sha256,
        "dataset_completeness": completeness,
        "overall": _section(rows, config),
        "by_speech_mode": {
            key: _section(value, config) for key, value in sorted(by_mode.items())
        },
        "by_recording_condition": {
            key: _section(value, config)
            for key, value in sorted(by_condition.items())
        },
        "by_delivery_speed": {
            key: _section(value, config)
            for key, value in sorted(by_delivery_speed.items())
        },
        "by_interaction_challenge": {
            key: _section(value, config)
            for key, value in sorted(by_challenge.items())
        },
        "speaker_clustered_confidence_intervals": confidence_intervals,
        "speaker_clustered_wer_confidence_intervals": {
            mode: values["wer"]
            for mode, values in confidence_intervals_by_mode.items()
        },
        "confidence_interval_cluster": "role-play pair (both speakers sampled together)",
        "quality_threshold_status": run.quality_thresholds.policy_status,
    }


__all__ = ["BenchmarkSample", "score_dataset"]
