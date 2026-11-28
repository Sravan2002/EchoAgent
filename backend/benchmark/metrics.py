"""Deterministic, provider-independent benchmark metrics.

Inputs are plain mappings or objects exposing the documented fields; this module
does not depend on the production transcript models or make provider calls.
Every numeric policy default below is provisional and unapproved.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .normalization import normalize_scoring_text, normalize_scoring_token


# Provisional/unapproved defaults; they are not benchmark policy decisions.
PROVISIONAL_DER_COLLAR_SECONDS_UNAPPROVED = 0.25
PROVISIONAL_WORD_TIMING_TOLERANCE_SECONDS_UNAPPROVED = 0.5
PROVISIONAL_BOOTSTRAP_CONFIDENCE_UNAPPROVED = 0.95
PROVISIONAL_BOOTSTRAP_RESAMPLES_UNAPPROVED = 10_000
PROVISIONAL_BOOTSTRAP_SEED_UNAPPROVED = 0


@dataclass(frozen=True)
class MetricsConfig:
    """Explicit, replaceable benchmark policy configuration.

    All values are provisional/unapproved; defaults are not recommendations or
    finalized acceptance criteria.
    """

    der_collar_seconds: float = PROVISIONAL_DER_COLLAR_SECONDS_UNAPPROVED
    timing_tolerance_seconds: float = (
        PROVISIONAL_WORD_TIMING_TOLERANCE_SECONDS_UNAPPROVED
    )
    bootstrap_seed: int = PROVISIONAL_BOOTSTRAP_SEED_UNAPPROVED
    bootstrap_resamples: int = PROVISIONAL_BOOTSTRAP_RESAMPLES_UNAPPROVED
    bootstrap_confidence: float = PROVISIONAL_BOOTSTRAP_CONFIDENCE_UNAPPROVED

    def __post_init__(self) -> None:
        if (
            isinstance(self.der_collar_seconds, bool)
            or not math.isfinite(self.der_collar_seconds)
            or self.der_collar_seconds < 0
        ):
            raise ValueError("der_collar_seconds must be finite and non-negative")
        if (
            isinstance(self.timing_tolerance_seconds, bool)
            or not math.isfinite(self.timing_tolerance_seconds)
            or self.timing_tolerance_seconds < 0
        ):
            raise ValueError(
                "timing_tolerance_seconds must be finite and non-negative"
            )
        if (
            isinstance(self.bootstrap_resamples, bool)
            or not isinstance(self.bootstrap_resamples, int)
            or self.bootstrap_resamples <= 0
        ):
            raise ValueError("bootstrap_resamples must be a positive integer")
        if (
            isinstance(self.bootstrap_seed, bool)
            or not isinstance(self.bootstrap_seed, int)
            or self.bootstrap_seed < 0
        ):
            raise ValueError("bootstrap_seed must be a non-negative integer")
        if (
            not math.isfinite(self.bootstrap_confidence)
            or not 0 < self.bootstrap_confidence < 1
        ):
            raise ValueError("bootstrap_confidence must be between zero and one")


DEFAULT_METRICS_CONFIG = MetricsConfig()


@dataclass(frozen=True)
class ErrorRate:
    errors: int
    reference_units: int
    hypothesis_units: int
    substitutions: int
    deletions: int
    insertions: int
    rate: float | None


@dataclass(frozen=True)
class DiarizationErrorRate:
    missed_speaker_seconds: float
    false_alarm_speaker_seconds: float
    speaker_confusion_seconds: float
    reference_speaker_seconds: float
    scoring_seconds: float
    rate: float | None
    speaker_mapping: Mapping[Any, Any]


@dataclass(frozen=True)
class WordTimingErrors:
    matched_words: int
    timing_evaluable_words: int
    timing_failure_words: int
    reference_words: int
    hypothesis_words: int
    within_tolerance_words: int
    timing_tolerance_seconds: float
    within_tolerance_rate: float | None
    start_mae_seconds: float | None
    end_mae_seconds: float | None
    start_median_absolute_seconds: float | None
    end_median_absolute_seconds: float | None
    start_p95_absolute_seconds: float | None
    end_p95_absolute_seconds: float | None
    midpoint_mae_seconds: float | None
    duration_mae_seconds: float | None
    start_bias_seconds: float | None
    end_bias_seconds: float | None
    start_absolute_errors_seconds: tuple[float, ...]
    end_absolute_errors_seconds: tuple[float, ...]


@dataclass(frozen=True)
class OperationalSummary:
    records: int
    successful_records: int
    failed_records: int
    categorized_failures: Mapping[str, int]
    categorized_failure_rates: Mapping[str, float]
    failure_rate: float | None
    retries: int
    billable_failures: int
    billable_failure_cost: float
    total_cost: float
    latency_observations: int
    latency_p50_ms: float | None
    latency_p95_ms: float | None
    valid_audio_seconds: float
    quality_pass_audio_seconds: float
    submitted_audio_seconds: float
    cost_per_submitted_minute: float | None
    cost_per_valid_minute: float | None
    cost_per_quality_pass_minute: float | None


@dataclass(frozen=True)
class DenominatorReport:
    clips: int
    valid_clips: int
    quality_pass_clips: int
    reference_words: int
    reference_graphemes: int
    reference_duration_seconds: float
    reference_speaker_seconds: float


@dataclass(frozen=True)
class BootstrapConfidenceInterval:
    estimate: float | None
    lower: float | None
    upper: float | None
    confidence_level: float
    clusters: int
    cluster_field: str
    resamples: int
    valid_resamples: int


def normalize_nfc(text: str) -> str:
    """Return Unicode NFC text without changing case, spacing, or language."""
    if not isinstance(text, str):
        raise TypeError("text must be str")
    import unicodedata

    return unicodedata.normalize("NFC", text)


def grapheme_clusters(text: str, *, normalize: bool = True) -> list[str]:
    """Split text into UAX #29 extended grapheme clusters using ``regex`` ``\\X``.

    There is deliberately no partial-grapheme or code-point fallback. Install
    the pinned benchmark dependency before using CER or denominator reporting.
    """
    try:
        import regex
    except ImportError as error:
        raise ImportError(
            "UAX #29 grapheme scoring requires the benchmark 'regex' dependency"
        ) from error
    value = normalize_nfc(text) if normalize else text
    if not isinstance(value, str):
        raise TypeError("text must be str")
    return regex.findall(r"\X", value)


def _edit_alignment(
    reference: Sequence[str], hypothesis: Sequence[str]
) -> tuple[list[tuple[str, int | None, int | None]], int, int, int]:
    """Return deterministic Levenshtein operations, preferring exact matches."""
    rows = len(reference) + 1
    columns = len(hypothesis) + 1
    costs = [[0] * columns for _ in range(rows)]
    for i in range(rows):
        costs[i][0] = i
    for j in range(columns):
        costs[0][j] = j
    for i in range(1, rows):
        for j in range(1, columns):
            substitution_cost = 0 if reference[i - 1] == hypothesis[j - 1] else 1
            costs[i][j] = min(
                costs[i - 1][j] + 1,
                costs[i][j - 1] + 1,
                costs[i - 1][j - 1] + substitution_cost,
            )

    operations: list[tuple[str, int | None, int | None]] = []
    i, j = len(reference), len(hypothesis)
    substitutions = deletions = insertions = 0
    while i or j:
        if (
            i
            and j
            and reference[i - 1] == hypothesis[j - 1]
            and costs[i][j] == costs[i - 1][j - 1]
        ):
            operations.append(("match", i - 1, j - 1))
            i -= 1
            j -= 1
        elif i and j and costs[i][j] == costs[i - 1][j - 1] + 1:
            operations.append(("substitution", i - 1, j - 1))
            substitutions += 1
            i -= 1
            j -= 1
        elif i and costs[i][j] == costs[i - 1][j] + 1:
            operations.append(("deletion", i - 1, None))
            deletions += 1
            i -= 1
        else:
            operations.append(("insertion", None, j - 1))
            insertions += 1
            j -= 1
    operations.reverse()
    return operations, substitutions, deletions, insertions


def _error_rate(reference: Sequence[str], hypothesis: Sequence[str]) -> ErrorRate:
    _, substitutions, deletions, insertions = _edit_alignment(reference, hypothesis)
    errors = substitutions + deletions + insertions
    denominator = len(reference)
    return ErrorRate(
        errors=errors,
        reference_units=denominator,
        hypothesis_units=len(hypothesis),
        substitutions=substitutions,
        deletions=deletions,
        insertions=insertions,
        rate=errors / denominator if denominator else None,
    )


def word_error_rate(
    reference: str,
    hypothesis: str,
) -> ErrorRate:
    """Compute whitespace-token WER after NFC normalization.

    WER is ``None`` for an empty reference; it is not reported as zero.
    """
    reference_text = normalize_scoring_text(reference)
    hypothesis_text = normalize_scoring_text(hypothesis)
    reference_tokens = reference_text.split()
    hypothesis_tokens = hypothesis_text.split()
    return _error_rate(reference_tokens, hypothesis_tokens)


def _scoring_unit(token: str, language: str | None) -> str:
    """Normalize one supplied word record without ever dropping it.

    Punctuation-only (or otherwise normalization-empty) records keep their
    NFC-normalized, whitespace-stripped text so each supplied item remains one
    comparable scoring unit.
    """
    normalized = normalize_scoring_token(token, language)
    return normalized or "".join(normalize_nfc(token).split())


def word_error_rate_tokens(
    reference: Sequence[str],
    hypothesis: Sequence[str],
    *,
    reference_languages: Sequence[str] | None = None,
    hypothesis_languages: Sequence[str] | None = None,
) -> ErrorRate:
    """Score annotation/result word records as one WER unit per supplied item.

    Items are never dropped: a punctuation-only token (e.g. ``"!"``) is a unit
    compared by its NFC text, so a missing or wrong one counts as an error.
    """
    for token in (*reference, *hypothesis):
        if not isinstance(token, str):
            raise TypeError("word tokens must be strings")
    if reference_languages is not None and len(reference_languages) != len(reference):
        raise ValueError("reference_languages must match the reference token count")
    if hypothesis_languages is not None and len(hypothesis_languages) != len(hypothesis):
        raise ValueError("hypothesis_languages must match the hypothesis token count")
    reference_tokens = [
        _scoring_unit(
            token,
            reference_languages[index] if reference_languages is not None else None,
        )
        for index, token in enumerate(reference)
    ]
    hypothesis_tokens = [
        _scoring_unit(
            token,
            hypothesis_languages[index] if hypothesis_languages is not None else None,
        )
        for index, token in enumerate(hypothesis)
    ]
    return _error_rate(reference_tokens, hypothesis_tokens)


def character_error_rate_tokens(
    reference: Sequence[str],
    hypothesis: Sequence[str],
    *,
    reference_languages: Sequence[str] | None = None,
    hypothesis_languages: Sequence[str] | None = None,
) -> ErrorRate:
    """Score graphemes from word records with language-aware normalization."""
    for token in (*reference, *hypothesis):
        if not isinstance(token, str):
            raise TypeError("word tokens must be strings")
    if reference_languages is not None and len(reference_languages) != len(reference):
        raise ValueError("reference_languages must match the reference token count")
    if hypothesis_languages is not None and len(hypothesis_languages) != len(hypothesis):
        raise ValueError("hypothesis_languages must match the hypothesis token count")
    normalized_reference = " ".join(
        normalized
        for index, token in enumerate(reference)
        if (
            normalized := normalize_scoring_token(
                token,
                reference_languages[index] if reference_languages is not None else None,
            )
        )
    )
    normalized_hypothesis = " ".join(
        normalized
        for index, token in enumerate(hypothesis)
        if (
            normalized := normalize_scoring_token(
                token,
                hypothesis_languages[index] if hypothesis_languages is not None else None,
            )
        )
    )
    return _error_rate(
        grapheme_clusters(normalized_reference, normalize=False),
        grapheme_clusters(normalized_hypothesis, normalize=False),
    )


def character_error_rate(
    reference: str,
    hypothesis: str,
) -> ErrorRate:
    """Compute CER over UAX #29 extended grapheme clusters via ``regex``."""
    normalized_reference = normalize_scoring_text(reference)
    normalized_hypothesis = normalize_scoring_text(hypothesis)
    return _error_rate(
        grapheme_clusters(normalized_reference, normalize=False),
        grapheme_clusters(normalized_hypothesis, normalize=False),
    )


def _field(record: Any, name: str, default: Any = ...) -> Any:
    if isinstance(record, Mapping):
        if name in record:
            return record[name]
    elif hasattr(record, name):
        return getattr(record, name)
    if default is not ...:
        return default
    raise ValueError(f"record is missing required field {name!r}")


def _validated_interval(record: Any, *, speaker_field: str = "speaker") -> tuple[float, float, Any]:
    start = float(_field(record, "start"))
    end = float(_field(record, "end"))
    speaker = _field(record, speaker_field, _field(record, "speaker_id", None))
    if not math.isfinite(start) or not math.isfinite(end) or end < start:
        raise ValueError("interval start/end must be finite and end >= start")
    if speaker is None:
        raise ValueError("interval requires a speaker or speaker_id")
    return start, end, speaker


def _maximum_weight_mapping(
    reference_speakers: Sequence[Any],
    hypothesis_speakers: Sequence[Any],
    overlap: Mapping[tuple[Any, Any], float],
) -> dict[Any, Any]:
    """Maximum-weight one-to-one speaker assignment using the Hungarian method."""
    if not reference_speakers or not hypothesis_speakers:
        return {}
    size = max(len(reference_speakers), len(hypothesis_speakers))
    weights = [
        [
            overlap.get((reference_speakers[i], hypothesis_speakers[j]), 0.0)
            if i < len(reference_speakers) and j < len(hypothesis_speakers)
            else 0.0
            for j in range(size)
        ]
        for i in range(size)
    ]
    max_weight = max(max(row) for row in weights)
    costs = [[max_weight - value for value in row] for row in weights]
    u = [0.0] * (size + 1)
    v = [0.0] * (size + 1)
    p = [0] * (size + 1)
    way = [0] * (size + 1)
    for i in range(1, size + 1):
        p[0] = i
        j0 = 0
        min_values = [math.inf] * (size + 1)
        used = [False] * (size + 1)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta = math.inf
            j1 = 0
            for j in range(1, size + 1):
                if not used[j]:
                    current = costs[i0 - 1][j - 1] - u[i0] - v[j]
                    if current < min_values[j]:
                        min_values[j] = current
                        way[j] = j0
                    if min_values[j] < delta:
                        delta = min_values[j]
                        j1 = j
            for j in range(size + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    min_values[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break
    result: dict[Any, Any] = {}
    for j in range(1, size + 1):
        i = p[j] - 1
        h = j - 1
        if i < len(reference_speakers) and h < len(hypothesis_speakers):
            result[reference_speakers[i]] = hypothesis_speakers[h]
    return result


def diarization_error_rate(
    reference: Iterable[Any],
    hypothesis: Iterable[Any],
    *,
    config: MetricsConfig = DEFAULT_METRICS_CONFIG,
) -> DiarizationErrorRate:
    """Compute time-based DER with optimal global speaker mapping.

    Each interval exposes ``start``, ``end``, and ``speaker`` or ``speaker_id``.
    The denominator is reference speaker-time. Overlap is scored in speaker-time;
    a reference-boundary collar is excluded. The default 250 ms collar is
    provisional/unapproved and can be overridden (including with zero).
    """
    collar_seconds = config.der_collar_seconds
    ref = [_validated_interval(item) for item in reference]
    hyp = [_validated_interval(item) for item in hypothesis]
    ref = [item for item in ref if item[1] > item[0]]
    hyp = [item for item in hyp if item[1] > item[0]]
    all_intervals = ref + hyp
    if not all_intervals:
        return DiarizationErrorRate(0, 0, 0, 0, 0, None, {})

    timeline_start = min(item[0] for item in all_intervals)
    timeline_end = max(item[1] for item in all_intervals)
    ref_speakers = list(dict.fromkeys(item[2] for item in ref))
    hyp_speakers = list(dict.fromkeys(item[2] for item in hyp))
    ref_boundaries = [point for start, end, _ in ref for point in (start, end)]
    points = {timeline_start, timeline_end}
    for start, end, _ in all_intervals:
        points.add(start)
        points.add(end)
    if collar_seconds:
        for boundary in ref_boundaries:
            points.add(max(timeline_start, boundary - collar_seconds))
            points.add(min(timeline_end, boundary + collar_seconds))
    ordered_points = sorted(points)

    scored: list[tuple[float, float, set[Any], set[Any]]] = []
    overlaps: dict[tuple[Any, Any], float] = {}
    scoring_seconds = 0.0
    for left, right in zip(ordered_points, ordered_points[1:]):
        if right <= left:
            continue
        midpoint = (left + right) / 2
        if collar_seconds and any(
            abs(midpoint - boundary) < collar_seconds for boundary in ref_boundaries
        ):
            continue
        duration = right - left
        active_ref = {
            speaker for start, end, speaker in ref if start <= midpoint < end
        }
        active_hyp = {
            speaker for start, end, speaker in hyp if start <= midpoint < end
        }
        if not active_ref and not active_hyp:
            continue
        scored.append((duration, midpoint, active_ref, active_hyp))
        scoring_seconds += duration
        for ref_speaker in active_ref:
            for hyp_speaker in active_hyp:
                pair = (ref_speaker, hyp_speaker)
                overlaps[pair] = overlaps.get(pair, 0.0) + duration

    mapping = _maximum_weight_mapping(ref_speakers, hyp_speakers, overlaps)
    missed = false_alarm = confusion = denominator = 0.0
    for duration, _, active_ref, active_hyp in scored:
        ref_count, hyp_count = len(active_ref), len(active_hyp)
        denominator += ref_count * duration
        missed += max(ref_count - hyp_count, 0) * duration
        false_alarm += max(hyp_count - ref_count, 0) * duration
        correct = sum(
            1
            for speaker in active_ref
            if speaker in mapping and mapping[speaker] in active_hyp
        )
        confusion += (min(ref_count, hyp_count) - correct) * duration
    errors = missed + false_alarm + confusion
    return DiarizationErrorRate(
        missed_speaker_seconds=missed,
        false_alarm_speaker_seconds=false_alarm,
        speaker_confusion_seconds=confusion,
        reference_speaker_seconds=denominator,
        scoring_seconds=scoring_seconds,
        rate=errors / denominator if denominator else None,
        speaker_mapping=mapping,
    )


def _validated_word(word: Any, *, normalize: bool) -> tuple[str, float, float]:
    text = _field(word, "text")
    if not isinstance(text, str):
        raise ValueError("word text must be str")
    start, end = float(_field(word, "start")), float(_field(word, "end"))
    if not math.isfinite(start) or not math.isfinite(end) or end < start:
        raise ValueError("word start/end must be finite and end >= start")
    language = _field(word, "language", None)
    return (
        _scoring_unit(text, language) if normalize else text,
        start,
        end,
    )


def word_timing_errors(
    reference: Iterable[Any],
    hypothesis: Iterable[Any],
    *,
    config: MetricsConfig = DEFAULT_METRICS_CONFIG,
) -> WordTimingErrors:
    """Compare aligned word boundaries and count unmatched words as failures.

    Words expose ``text``, ``start``, and ``end``. Substitution alignments are
    measured as boundary pairs; insertions and deletions remain timing failures
    and stay in the within-tolerance denominator.
    """
    ref_words = [
        _validated_word(word, normalize=True) for word in reference
    ]
    hyp_words = [
        _validated_word(word, normalize=True) for word in hypothesis
    ]
    operations, _, _, _ = _edit_alignment(
        [word[0] for word in ref_words], [word[0] for word in hyp_words]
    )
    start_errors: list[float] = []
    end_errors: list[float] = []
    midpoint_errors: list[float] = []
    duration_errors: list[float] = []
    start_deltas: list[float] = []
    end_deltas: list[float] = []
    within_tolerance = aligned_words = timing_failures = 0
    for operation, ref_index, hyp_index in operations:
        if operation not in {"match", "substitution"}:
            timing_failures += 1
            continue
        assert ref_index is not None and hyp_index is not None
        aligned_words += 1
        _, ref_start, ref_end = ref_words[ref_index]
        _, hyp_start, hyp_end = hyp_words[hyp_index]
        start_delta, end_delta = hyp_start - ref_start, hyp_end - ref_end
        start_deltas.append(start_delta)
        end_deltas.append(end_delta)
        start_errors.append(abs(start_delta))
        end_errors.append(abs(end_delta))
        if (
            abs(start_delta) <= config.timing_tolerance_seconds
            and abs(end_delta) <= config.timing_tolerance_seconds
        ):
            within_tolerance += 1
        else:
            timing_failures += 1
        midpoint_errors.append(
            abs((hyp_start + hyp_end) / 2 - (ref_start + ref_end) / 2)
        )
        duration_errors.append(abs((hyp_end - hyp_start) - (ref_end - ref_start)))

    timing_evaluable = len(operations)
    mean = lambda values: sum(values) / len(values) if values else None
    return WordTimingErrors(
        matched_words=aligned_words,
        timing_evaluable_words=timing_evaluable,
        timing_failure_words=timing_failures,
        reference_words=len(ref_words),
        hypothesis_words=len(hyp_words),
        within_tolerance_words=within_tolerance,
        timing_tolerance_seconds=config.timing_tolerance_seconds,
        within_tolerance_rate=(
            within_tolerance / timing_evaluable if timing_evaluable else None
        ),
        start_mae_seconds=mean(start_errors),
        end_mae_seconds=mean(end_errors),
        start_median_absolute_seconds=_quantile(start_errors, 0.50),
        end_median_absolute_seconds=_quantile(end_errors, 0.50),
        start_p95_absolute_seconds=_quantile(start_errors, 0.95),
        end_p95_absolute_seconds=_quantile(end_errors, 0.95),
        midpoint_mae_seconds=mean(midpoint_errors),
        duration_mae_seconds=mean(duration_errors),
        start_bias_seconds=mean(start_deltas),
        end_bias_seconds=mean(end_deltas),
        start_absolute_errors_seconds=tuple(start_errors),
        end_absolute_errors_seconds=tuple(end_errors),
    )


def _quantile(values: Sequence[float], probability: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction


def operational_summary(records: Iterable[Any]) -> OperationalSummary:
    """Aggregate generic per-item records into operational and cost metrics.

    Fields: ``success`` (defaults true), optional ``failed`` override,
    ``failure_category``, ``retry_count``, ``billable``, ``cost``, latency in
    ``latency_ms`` or ``latency_seconds``, ``audio_duration_seconds``, and
    ``quality_pass``. Cost is total recorded cost divided by successful valid
    audio minutes, and by the subset of those minutes that passed quality.
    p50 and p95 use linear interpolation over sorted item latencies; failure
    categories count failed records only.
    """
    rows = list(records)
    successes = failures = retries = billable_failures = 0
    total_cost = billable_failure_cost = valid_seconds = quality_seconds = 0.0
    submitted_seconds = 0.0
    failure_counts: dict[str, int] = {}
    latencies: list[float] = []
    for row in rows:
        failed = bool(_field(row, "failed", not bool(_field(row, "success", True))))
        success = not failed
        if success:
            successes += 1
        else:
            failures += 1
            category = str(_field(row, "failure_category", "uncategorized"))
            failure_counts[category] = failure_counts.get(category, 0) + 1

        retry_count = _field(row, "retry_count", 0)
        if isinstance(retry_count, bool) or int(retry_count) != retry_count or retry_count < 0:
            raise ValueError("retry_count must be a non-negative integer")
        retries += int(retry_count)
        cost = float(_field(row, "cost", 0.0))
        if not math.isfinite(cost) or cost < 0:
            raise ValueError("cost must be finite and non-negative")
        total_cost += cost
        billable = bool(_field(row, "billable", False))
        if failed and billable:
            billable_failures += 1
            billable_failure_cost += cost

        duration = float(_field(row, "audio_duration_seconds", 0.0))
        if not math.isfinite(duration) or duration < 0:
            raise ValueError("audio_duration_seconds must be finite and non-negative")
        submitted_seconds += duration
        valid = bool(_field(row, "valid", success)) and success
        if valid:
            valid_seconds += duration
            if bool(_field(row, "quality_pass", False)):
                quality_seconds += duration

        latency_ms = _field(row, "latency_ms", None)
        if latency_ms is None:
            latency_seconds = _field(row, "latency_seconds", None)
            latency_ms = None if latency_seconds is None else float(latency_seconds) * 1_000
        if latency_ms is not None:
            latency = float(latency_ms)
            if not math.isfinite(latency) or latency < 0:
                raise ValueError("latency must be finite and non-negative")
            latencies.append(latency)

    valid_minutes = valid_seconds / 60
    quality_minutes = quality_seconds / 60
    return OperationalSummary(
        records=len(rows),
        successful_records=successes,
        failed_records=failures,
        categorized_failures=dict(sorted(failure_counts.items())),
        categorized_failure_rates={
            category: count / len(rows)
            for category, count in sorted(failure_counts.items())
        } if rows else {},
        failure_rate=failures / len(rows) if rows else None,
        retries=retries,
        billable_failures=billable_failures,
        billable_failure_cost=billable_failure_cost,
        total_cost=total_cost,
        latency_observations=len(latencies),
        latency_p50_ms=_quantile(latencies, 0.50),
        latency_p95_ms=_quantile(latencies, 0.95),
        valid_audio_seconds=valid_seconds,
        quality_pass_audio_seconds=quality_seconds,
        submitted_audio_seconds=submitted_seconds,
        cost_per_submitted_minute=(
            total_cost / (submitted_seconds / 60) if submitted_seconds else None
        ),
        cost_per_valid_minute=total_cost / valid_minutes if valid_minutes else None,
        cost_per_quality_pass_minute=(
            total_cost / quality_minutes if quality_minutes else None
        ),
    )


def denominator_report(
    records: Iterable[Any],
    *,
    reference_text_field: str = "reference_text",
    duration_field: str = "audio_duration_seconds",
    speaker_time_field: str = "reference_speaker_seconds",
) -> DenominatorReport:
    """Report clip, word, grapheme, duration, and speaker-time denominators.

    Each record may expose ``valid`` and ``quality_pass``; absent ``valid``
    defaults true. Text denominators count whitespace-separated NFC words and
    UAX #29 extended grapheme clusters via the benchmark ``regex`` dependency,
    not language-specific tokenizer units.
    """
    rows = list(records)
    valid_clips = quality_pass_clips = word_count = grapheme_count = 0
    duration_total = speaker_time_total = 0.0
    for row in rows:
        valid = bool(_field(row, "valid", True))
        if valid:
            valid_clips += 1
            if bool(_field(row, "quality_pass", False)):
                quality_pass_clips += 1
        text = _field(row, reference_text_field, "")
        if text is not None:
            normalized = normalize_scoring_text(text)
            word_count += len(normalized.split())
            grapheme_count += len(grapheme_clusters(normalized))
        duration = float(_field(row, duration_field, 0.0))
        speaker_seconds = float(_field(row, speaker_time_field, 0.0))
        if (
            not math.isfinite(duration)
            or duration < 0
            or not math.isfinite(speaker_seconds)
            or speaker_seconds < 0
        ):
            raise ValueError("duration denominators must be finite and non-negative")
        duration_total += duration
        speaker_time_total += speaker_seconds
    return DenominatorReport(
        clips=len(rows),
        valid_clips=valid_clips,
        quality_pass_clips=quality_pass_clips,
        reference_words=word_count,
        reference_graphemes=grapheme_count,
        reference_duration_seconds=duration_total,
        reference_speaker_seconds=speaker_time_total,
    )


def speaker_cluster_bootstrap_ci(
    records: Iterable[Any],
    statistic: Callable[[Sequence[Any]], float | None],
    *,
    cluster_field: str = "speaker_id",
    config: MetricsConfig = DEFAULT_METRICS_CONFIG,
) -> BootstrapConfidenceInterval:
    """Compute a deterministic percentile CI by resampling speaker clusters.

    Set ``cluster_field="pair_id"`` for the paired role-play pilot so both
    participants' records are sampled together. ``statistic`` receives the
    flattened rows, with every sampled cluster retained (including duplicates).
    Percentiles use linear interpolation. Confidence, replicate-count, and seed
    defaults are provisional/unapproved.
    """
    confidence_level = config.bootstrap_confidence
    n_resamples = config.bootstrap_resamples
    rows = list(records)
    clusters: dict[Any, list[Any]] = {}
    for row in rows:
        speaker = _field(row, cluster_field)
        try:
            clusters.setdefault(speaker, []).append(row)
        except TypeError as error:
            raise ValueError("speaker cluster identifiers must be hashable") from error
    keys = list(clusters)
    point = statistic(rows) if rows else None
    if point is not None and not math.isfinite(float(point)):
        raise ValueError("statistic must return a finite number or None")
    if not keys:
        return BootstrapConfidenceInterval(
            None, None, None, confidence_level, 0, cluster_field, n_resamples, 0
        )

    rng = random.Random(config.bootstrap_seed)
    estimates: list[float] = []
    for _ in range(int(n_resamples)):
        sample: list[Any] = []
        for _ in keys:
            sample.extend(clusters[rng.choice(keys)])
        value = statistic(sample)
        if value is not None:
            numeric_value = float(value)
            if not math.isfinite(numeric_value):
                raise ValueError("statistic must return a finite number or None")
            estimates.append(numeric_value)
    tail = (1 - confidence_level) / 2
    return BootstrapConfidenceInterval(
        estimate=None if point is None else float(point),
        lower=_quantile(estimates, tail),
        upper=_quantile(estimates, 1 - tail),
        confidence_level=confidence_level,
        clusters=len(keys),
        cluster_field=cluster_field,
        resamples=n_resamples,
        valid_resamples=len(estimates),
    )
