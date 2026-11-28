from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from benchmark.dataset import (
    DEFAULT_PLANNING_CATALOG,
    DatasetManifest,
    build_dataset_manifest,
    validate_manifest_against_catalog,
)
from benchmark.manifest import (
    AudioPreparationConfig,
    MetricConfiguration,
    RunManifest,
)
from benchmark.metrics import (
    MetricsConfig,
    character_error_rate,
    character_error_rate_tokens,
    diarization_error_rate,
    operational_summary,
    speaker_cluster_bootstrap_ci,
    word_error_rate,
    word_error_rate_tokens,
    word_timing_errors,
)
from benchmark.models import (
    Adjudication,
    Annotation,
    DatasetSplit,
    FailureCode,
    FailureDetails,
    GoldAnnotationRecord,
    LanguageLabel,
    OverlapGroup,
    ProviderAttempt,
    ProviderMetadata,
    ResultEnvelope,
    SpeechMode,
    WordAnnotation,
    WordResult,
)
from benchmark.normalization import (
    NORMALIZATION_VERSION,
    normalize_code_switch_text,
    normalize_english_text,
    normalize_telugu_text,
)
from benchmark.privacy import (
    InvalidFixtureError,
    PrivacyStore,
    RetentionPolicy,
    UnsafeRootError,
)
from benchmark.report import BenchmarkSample, score_dataset


def _result(
    run_id: str,
    clip_id: str,
    *,
    text: str = "hello",
    attempts: tuple[ProviderAttempt, ...] = (),
) -> ResultEnvelope:
    return ResultEnvelope(
        run_id=run_id,
        clip_id=clip_id,
        clip_duration_seconds=2.0,
        provider="synthetic",
        model="fixture-model",
        status="succeeded",
        latency_ms=325 if attempts else 125,
        retry_count=len(attempts) - 1 if attempts else 0,
        attempts=attempts,
        cost_usd=sum(
            (attempt.cost_usd or Decimal("0") for attempt in attempts),
            Decimal("0"),
        ),
        speaker_ids=("hyp-speaker",),
        words=(
            WordResult(
                word_id="hyp-word-1",
                start_seconds=0.25,
                end_seconds=0.75,
                text=text,
                speaker_id="hyp-speaker",
                language=LanguageLabel.ENGLISH_INDIA,
            ),
        ),
    )


def _gold_word(text: str = "hello") -> WordAnnotation:
    return WordAnnotation(
        word_id="gold-word-1",
        start_seconds=0.25,
        end_seconds=0.75,
        text=text,
        speaker_id="gold-speaker",
        language=LanguageLabel.ENGLISH_INDIA,
    )


def _run_manifest(dataset: DatasetManifest, run_id: str = "run-fixture") -> RunManifest:
    return RunManifest.create(
        run_id=run_id,
        dataset=dataset,
        provider_adapter_id="offline-no-adapter",
        provider_id="synthetic",
        model_id="fixture-model",
        model_version="v1",
        audio_preparation=AudioPreparationConfig(
            sample_rate_hz=16_000,
            channels=1,
            encoding="pcm_s16le",
            trim_silence=False,
            loudness_normalization="none",
            configuration_version="audio-prep-v1",
        ),
        metric_configuration=MetricConfiguration.from_metrics_config(
            MetricsConfig(bootstrap_resamples=25)
        ),
        run_timestamp_utc=datetime(2025, 1, 1, tzinfo=timezone.utc),
    )


def test_planning_catalog_is_speaker_and_template_disjoint() -> None:
    catalog = DEFAULT_PLANNING_CATALOG
    assert len(catalog.templates) == 72
    assert len(catalog.speaker_pairs) == 30
    assert len(catalog.speaker_slots) == 60
    assert len(catalog.rows) == 360
    for mode in SpeechMode:
        rows = [row for row in catalog.rows if row.speech_mode == mode]
        assert len(rows) == 120
        assert {row.delivery_speed for row in rows} == {"slow", "comfortable", "brisk"}
        assert len({row.recording_condition for row in rows}) == 4
        assert len({row.interaction_challenge for row in rows}) == 4

    manifests = {
        split: build_dataset_manifest(catalog, split)
        for split in DatasetSplit
    }
    assert [len(manifests[split].rows) for split in DatasetSplit] == [168, 96, 96]
    assert not (
        set(manifests[DatasetSplit.TRAIN].speaker_slot_ids)
        & set(manifests[DatasetSplit.TEST].speaker_slot_ids)
    )
    assert not (
        set(manifests[DatasetSplit.DEVELOPMENT].template_ids)
        & set(manifests[DatasetSplit.TEST].template_ids)
    )
    for manifest in manifests.values():
        validate_manifest_against_catalog(manifest, catalog)


def test_manifest_detects_catalog_version_conflict_and_split_leakage() -> None:
    catalog = DEFAULT_PLANNING_CATALOG
    manifest = build_dataset_manifest(catalog, DatasetSplit.TEST)
    tampered = manifest.model_copy(update={"catalog_sha256": "0" * 64})
    with pytest.raises(ValueError, match="does not match"):
        validate_manifest_against_catalog(tampered, catalog)

    data = catalog.model_dump(mode="python")
    test_row = next(row for row in data["rows"] if row["split"] == DatasetSplit.TEST)
    test_row["template_id"] = next(
        template["template_id"]
        for template in data["templates"]
        if template["split"] == DatasetSplit.TRAIN
    )
    with pytest.raises(ValidationError, match="same split"):
        type(catalog).model_validate(data)


def test_normalization_preserves_telugu_and_literal_numbers() -> None:
    assert normalize_telugu_text("  కీ! ABC ") == "కీ ABC"
    assert normalize_english_text("  DON'T—Call, 000-000-0000 ") == (
        "don't call 000 000 0000"
    )
    assert normalize_code_switch_text("హాయ్, HELLO!") == "హాయ్ hello"
    assert NORMALIZATION_VERSION == "echo-normalization/1.0.0"
    assert word_error_rate("Hello, WORLD!", "hello world").rate == 0
    assert word_error_rate("2099-01-02", "2099 01 02").rate == 0
    assert word_error_rate_tokens(["కీ"], ["కి"]).reference_units == 1
    assert word_error_rate_tokens(
        ["HELLO", "HELLO"],
        ["hello", "hello"],
        reference_languages=["en-IN", "und"],
        hypothesis_languages=["en-IN", "und"],
    ).errors == 1
    assert character_error_rate_tokens(
        ["HELLO"], ["hello"], reference_languages=["und"], hypothesis_languages=["und"]
    ).errors == 5


def test_cer_uses_extended_graphemes_and_reports_empty_reference() -> None:
    score = character_error_rate("కీ", "కి")
    assert score.reference_units == 1
    assert score.errors == 1
    assert score.rate == 1
    assert character_error_rate("", "").rate is None


def test_annotation_schema_accepts_overlap_and_rejects_bad_intervals() -> None:
    first = WordAnnotation(
        word_id="w-a",
        start_seconds=0.5,
        end_seconds=1.5,
        text="hi",
        speaker_id="speaker-a",
        language=LanguageLabel.ENGLISH_INDIA,
    )
    second = WordAnnotation(
        word_id="w-b",
        start_seconds=1.0,
        end_seconds=2.0,
        text="hello",
        speaker_id="speaker-b",
        language=LanguageLabel.ENGLISH_INDIA,
    )
    Annotation(
        annotation_id="ann-a",
        annotator_id="annotator-a",
        speakers=("speaker-a", "speaker-b"),
        words=(first, second),
        events=(),
        overlap_groups=(
            OverlapGroup(
                overlap_group_id="overlap-a",
                start_seconds=1.0,
                end_seconds=1.5,
                member_ids=("w-a", "w-b"),
            ),
        ),
    )
    empty_annotation = Annotation(
        annotation_id="ann-empty",
        annotator_id="annotator-empty",
        speakers=(),
        words=(),
        events=(),
        overlap_groups=(),
    )
    assert empty_annotation.words == ()
    with pytest.raises(ValidationError, match="greater than"):
        WordAnnotation(
            word_id="w-bad",
            start_seconds=1.0,
            end_seconds=1.0,
            text="bad",
            speaker_id="speaker-a",
            language=LanguageLabel.ENGLISH_INDIA,
        )

    unintelligible = WordAnnotation(
        word_id="w-unclear",
        start_seconds=0.1,
        end_seconds=0.2,
        text="[unintelligible]",
        speaker_id=None,
        language=LanguageLabel.UNDETERMINED,
        kind="unintelligible",
    )
    assert unintelligible.kind == "unintelligible"


def test_gold_requires_two_annotators_and_independent_adjudication() -> None:
    first = Annotation(
        annotation_id="ann-one",
        annotator_id="annotator-one",
        speakers=(),
        words=(),
        events=(),
        overlap_groups=(),
    )
    second = Annotation(
        annotation_id="ann-two",
        annotator_id="annotator-two",
        speakers=(),
        words=(),
        events=(),
        overlap_groups=(),
    )
    resolved = Annotation(
        annotation_id="ann-resolved",
        annotator_id="adjudicator",
        speakers=(),
        words=(),
        events=(),
        overlap_groups=(),
    )
    record = GoldAnnotationRecord(
        record_id="record-one",
        clip_id="clip-one",
        clip_duration_seconds=1.0,
        independent_annotations=(first, second),
        adjudication=Adjudication(
            adjudicator_id="adjudicator",
            source_annotation_ids=("ann-one", "ann-two"),
            resolved_annotation=resolved,
        ),
    )
    assert record.schema_version == "1.0"
    with pytest.raises(ValidationError, match="different annotators"):
        GoldAnnotationRecord(
            record_id="record-two",
            clip_id="clip-two",
            clip_duration_seconds=1.0,
            independent_annotations=(
                first,
                second.model_copy(update={"annotator_id": "annotator-one"}),
            ),
            adjudication=Adjudication(
                adjudicator_id="adjudicator",
                source_annotation_ids=("ann-one", "ann-two"),
                resolved_annotation=resolved,
            ),
        )


def test_result_envelope_bounds_provider_metadata_and_failure_fields() -> None:
    with pytest.raises(ValidationError):
        ProviderMetadata(raw_response="sensitive raw data")
    with pytest.raises(ValidationError):
        ResultEnvelope(
            run_id="run-a",
            clip_id="clip-a",
            clip_duration_seconds=1.0,
            provider="offline",
            model="fixture",
            status="failed",
            latency_ms=10,
            speaker_ids=(),
            words=(),
        )
    failed = ResultEnvelope(
        run_id="run-a",
        clip_id="clip-a",
        clip_duration_seconds=1.0,
        provider="offline",
        model="fixture",
        status="failed",
        latency_ms=10,
        speaker_ids=(),
        words=(),
        failure=FailureDetails(code=FailureCode.TIMEOUT, retryable=True),
        provider_metadata=ProviderMetadata(provider_status="timeout"),
    )
    assert failed.failure and failed.failure.code == FailureCode.TIMEOUT

    retry_failure = FailureDetails(code=FailureCode.TIMEOUT, retryable=True)
    retried = _result(
        "run-a",
        "clip-retried",
        attempts=(
            ProviderAttempt(
                attempt_number=1,
                status="failed",
                latency_ms=100,
                cost_usd=Decimal("0.1"),
                billable=True,
                failure=retry_failure,
            ),
            ProviderAttempt(
                attempt_number=2,
                status="succeeded",
                latency_ms=200,
                cost_usd=Decimal("0.2"),
            ),
        ),
    )
    assert retried.retry_count == 1


def test_wer_der_timing_and_operational_edge_cases() -> None:
    wer = word_error_rate_tokens(["one", "two"], ["one", "three", "four"])
    assert (wer.substitutions, wer.deletions, wer.insertions) == (1, 0, 1)
    assert word_error_rate("", "anything").rate is None

    config = MetricsConfig(der_collar_seconds=0, timing_tolerance_seconds=0.5)
    der = diarization_error_rate(
        [{"start": 0.0, "end": 1.0, "speaker": "gold"}],
        [{"start": 0.0, "end": 1.0, "speaker": "hyp"}],
        config=config,
    )
    assert der.rate == 0
    assert der.speaker_mapping == {"gold": "hyp"}

    timing = word_timing_errors(
        [{"text": "hello", "start": 0.2, "end": 0.8}],
        [{"text": "hello", "start": 0.3, "end": 0.9}],
        config=config,
    )
    assert timing.matched_words == 1
    assert timing.start_mae_seconds == pytest.approx(0.1)
    assert timing.start_p95_absolute_seconds == pytest.approx(0.1)
    assert timing.within_tolerance_rate == 1

    summary = operational_summary(
        [
            {
                "success": True,
                "retry_count": 1,
                "cost": 0.2,
                "audio_duration_seconds": 60,
                "latency_ms": 100,
                "quality_pass": True,
            },
            {
                "success": False,
                "failure_category": "timeout",
                "retry_count": 2,
                "cost": 0.1,
                "billable": True,
                "audio_duration_seconds": 30,
                "latency_ms": 250,
            },
        ]
    )
    assert summary.failure_rate == 0.5
    assert summary.categorized_failure_rates == {"timeout": 0.5}
    assert summary.retries == 3
    assert summary.billable_failures == 1
    assert summary.latency_observations == 2
    assert summary.cost_per_valid_minute == pytest.approx(0.3)
    assert summary.cost_per_quality_pass_minute == pytest.approx(0.3)
    assert summary.cost_per_submitted_minute == pytest.approx(0.2)

    unmatched = word_timing_errors(
        [{"text": "first", "start": 0.0, "end": 0.2}, {"text": "second", "start": 0.3, "end": 0.5}],
        [{"text": "different", "start": 0.0, "end": 0.2}],
        config=config,
    )
    assert unmatched.timing_evaluable_words == 2
    assert unmatched.timing_failure_words == 1
    assert unmatched.within_tolerance_rate == 0.5


def test_speaker_cluster_bootstrap_is_deterministic_and_clustered() -> None:
    rows = [
        {"pair_id": "pair-a", "value": 0.0},
        {"pair_id": "pair-a", "value": 1.0},
        {"pair_id": "pair-b", "value": 1.0},
    ]
    config = MetricsConfig(bootstrap_seed=7, bootstrap_resamples=50)

    def mean(sample: list[dict[str, float | str]]) -> float:
        return sum(float(row["value"]) for row in sample) / len(sample)

    first = speaker_cluster_bootstrap_ci(
        rows, mean, cluster_field="pair_id", config=config
    )
    second = speaker_cluster_bootstrap_ci(
        rows, mean, cluster_field="pair_id", config=config
    )
    assert first == second
    assert first.clusters == 2
    assert first.valid_resamples == 50


def test_privacy_store_retention_withdrawal_and_isolation(tmp_path) -> None:
    with pytest.raises(ValueError, match="90-day"):
        RetentionPolicy(fixture_retention_days=91)
    store = PrivacyStore(tmp_path / "synthetic-store")
    expires = datetime.now(timezone.utc) + timedelta(minutes=5)
    metadata = store.store_fixture(
        "fixture-1",
        {
            "synthetic": True,
            "speaker_id": "speaker-a",
            "text": "fictional only",
            "audio_duration_seconds": 2.0,
        },
        expires_at=expires,
    )
    assert metadata.policy_status == "proposed_unapproved"
    assert store.load_fixture("fixture-1").fixture["synthetic"] is True
    result = store.withdraw_fixture("fixture-1")
    assert result.deleted
    assert not (store.fixtures_path / "fixture-1.json").exists()
    audit = store.audit_path.read_text(encoding="utf-8")
    assert "fixture-1" not in audit
    assert "fictional only" not in audit

    expiring_store = PrivacyStore(
        tmp_path / "expiry-store",
        RetentionPolicy(fixture_retention_days=1),
    )
    past = datetime.now(timezone.utc) + timedelta(seconds=1)
    expiring_store.store_fixture(
        "fixture-2",
        {"synthetic": True, "template_id": "template-a"},
        expires_at=past,
    )
    assert expiring_store.expire_fixtures(as_of=past + timedelta(seconds=1)).deleted_count == 1

    with pytest.raises(InvalidFixtureError):
        store.store_fixture("fixture-3", {"synthetic": True, "participant_email": "x"})
    with pytest.raises(InvalidFixtureError):
        store.store_fixture("fixture-4", {"synthetic": True, "raw_response": "x"})
    with pytest.raises(UnsafeRootError):
        PrivacyStore(str(Path(__file__).resolve().parents[2]))


def test_report_is_content_minimized_reproducible_and_checks_split_assignments() -> None:
    catalog = DEFAULT_PLANNING_CATALOG
    dataset = build_dataset_manifest(catalog, DatasetSplit.TEST)
    run = _run_manifest(dataset)
    assert run.configuration_sha256 == _run_manifest(dataset, "run-other").configuration_sha256
    selected_rows = []
    seen_pairs = set()
    for row in dataset.rows:
        if row.speech_mode == SpeechMode.ENGLISH and row.pair_id not in seen_pairs:
            selected_rows.append(row)
            seen_pairs.add(row.pair_id)
        if len(selected_rows) == 2:
            break
    samples = [
        BenchmarkSample(
            clip_id=f"clip-{index}",
            row_id=row.row_id,
            pair_id=row.pair_id,
            split=DatasetSplit.TEST,
            speech_mode=row.speech_mode,
            recording_condition=row.recording_condition,
            delivery_speed=row.delivery_speed,
            interaction_challenge=row.interaction_challenge,
            reference_text="hello",
            reference_words=(_gold_word(),),
            audio_duration_seconds=2.0,
            result=(
                _result(
                    run.run_id,
                    f"clip-{index}",
                    attempts=(
                        ProviderAttempt(
                            attempt_number=1,
                            status="failed",
                            latency_ms=100,
                            cost_usd=Decimal("0.1"),
                            billable=True,
                            failure=FailureDetails(
                                code=FailureCode.TIMEOUT, retryable=True
                            ),
                        ),
                        ProviderAttempt(
                            attempt_number=2,
                            status="succeeded",
                            latency_ms=200,
                            cost_usd=Decimal("0.2"),
                        ),
                    ),
                )
                if index == 0
                else None
            ),
            quality_pass=True if index == 0 else None,
            quality_rule_id="explicit-unapproved-fixture-rule" if index == 0 else None,
        )
        for index, row in enumerate(selected_rows)
    ]
    first = score_dataset(samples, dataset, run)
    second = score_dataset(list(reversed(samples)), dataset, run)
    assert first == second
    assert first["overall"]["counts"]["clips"] == 2
    assert first["overall"]["counts"]["missing_results"] == 1
    assert first["overall"]["wer"]["reference_units"] == 2
    assert first["overall"]["wer"]["errors"] == 1
    assert first["overall"]["operations"]["failure_rate"] == 0.5
    assert first["overall"]["operations"]["eligible_attempts"] == 3
    assert first["overall"]["operations"]["attempt_failure_rate"] == pytest.approx(2 / 3)
    assert first["overall"]["operations"]["attempt_billable_failures"] == 1
    assert first["overall"]["operations"]["attempt_latency_p50_ms"] == 150
    assert first["overall"]["operations"]["attempt_failure_categories"] == {
        "missing_result": 1,
        "timeout": 1,
    }
    assert first["overall"]["operations"]["clips_without_provider_result"] == 1
    assert first["overall"]["operations"]["cost_per_eligible_submitted_minute"] == pytest.approx(4.5)
    assert first["speaker_clustered_wer_confidence_intervals"]["en-IN"]["clusters"] == 2
    assert set(first["speaker_clustered_confidence_intervals"]["overall"]) == {
        "wer",
        "cer",
        "der",
        "word_timing_within_tolerance",
    }
    assert first["by_recording_condition"]
    assert first["by_delivery_speed"]
    assert first["by_interaction_challenge"]
    serialized = json.dumps(first, ensure_ascii=False)
    assert "hello" not in serialized
    assert "fictional" not in serialized

    other_split_row = build_dataset_manifest(catalog, DatasetSplit.TRAIN).rows[0]
    leaking = samples[0].model_copy(update={"row_id": other_split_row.row_id})
    with pytest.raises(ValueError, match="not present"):
        score_dataset([leaking], dataset, run)

    expected_condition = next(
        row.recording_condition
        for row in dataset.rows
        if row.row_id == samples[0].row_id
    )
    wrong_condition = (
        "mild_room_reverberation"
        if expected_condition != "mild_room_reverberation"
        else "clean_close_microphone"
    )
    wrong_subgroup = samples[0].model_copy(
        update={"recording_condition": wrong_condition}
    )
    with pytest.raises(ValueError, match="subgroup metadata"):
        score_dataset([wrong_subgroup], dataset, run)
    duplicate_row = samples[1].model_copy(update={"row_id": samples[0].row_id})
    with pytest.raises(ValueError, match="planned row identifiers"):
        score_dataset([samples[0], duplicate_row], dataset, run)
    assert samples[0].result is not None
    mismatched_provider = samples[0].model_copy(
        update={
            "result": samples[0].result.model_copy(
                update={"provider": "other-provider"}
            )
        }
    )
    with pytest.raises(ValueError, match="provider/model identifiers"):
        score_dataset([mismatched_provider], dataset, run)


def test_unattributed_reference_speech_is_reported_as_ignored_der_time() -> None:
    dataset = build_dataset_manifest(DEFAULT_PLANNING_CATALOG, DatasetSplit.TEST)
    run = _run_manifest(dataset)
    row = next(
        row
        for row in dataset.rows
        if row.speech_mode == SpeechMode.ENGLISH
    )
    word = _gold_word().model_copy(update={"speaker_id": None})
    sample = BenchmarkSample(
        clip_id="clip-unattributed",
        row_id=row.row_id,
        pair_id=row.pair_id,
        split=DatasetSplit.TEST,
        speech_mode=row.speech_mode,
        recording_condition=row.recording_condition,
        delivery_speed=row.delivery_speed,
        interaction_challenge=row.interaction_challenge,
        reference_text=word.text,
        reference_words=(word,),
        audio_duration_seconds=2.0,
    )
    report = score_dataset([sample], dataset, run)
    assert report["overall"]["der"]["unattributed_reference_words"] == 1
    assert report["overall"]["der"][
        "ignored_unattributed_reference_speaker_seconds"
    ] == pytest.approx(0.5)


def test_punctuation_only_word_records_remain_wer_units() -> None:
    same = word_error_rate_tokens(["!"], ["!"])
    assert (same.reference_units, same.hypothesis_units, same.errors) == (1, 1, 0)
    assert same.rate == 0
    deleted = word_error_rate_tokens(["hi", "!"], ["hi"])
    assert (deleted.reference_units, deleted.deletions, deleted.rate) == (2, 1, 0.5)
    inserted = word_error_rate_tokens(["hi"], ["hi", "?"])
    assert (inserted.insertions, inserted.rate) == (1, 1.0)
    assert word_error_rate_tokens(["!"], ["?"]).substitutions == 1
    assert word_error_rate_tokens(["హాయ్,"], ["హాయ్"]).errors == 0


def _single_english_sample(dataset, run, *, result, quality_pass, clip_id="clip-q"):
    row = next(r for r in dataset.rows if r.speech_mode == SpeechMode.ENGLISH)
    return BenchmarkSample(
        clip_id=clip_id,
        row_id=row.row_id,
        pair_id=row.pair_id,
        split=DatasetSplit.TEST,
        speech_mode=row.speech_mode,
        recording_condition=row.recording_condition,
        delivery_speed=row.delivery_speed,
        interaction_challenge=row.interaction_challenge,
        reference_text="hello",
        reference_words=(_gold_word(),),
        audio_duration_seconds=2.0,
        result=result,
        quality_pass=quality_pass,
        quality_rule_id="explicit-unapproved-fixture-rule" if quality_pass is not None else None,
    )


def test_quality_pass_counts_require_successful_result_like_denominators() -> None:
    dataset = build_dataset_manifest(DEFAULT_PLANNING_CATALOG, DatasetSplit.TEST)
    run = _run_manifest(dataset)
    missing = _single_english_sample(dataset, run, result=None, quality_pass=True)
    overall = score_dataset([missing], dataset, run)["overall"]
    assert overall["counts"]["quality_pass_clips"] == 0
    assert overall["counts"]["quality_pass_claimed_on_invalid_clips"] == 1
    assert overall["denominators"]["quality_pass_clips"] == 0
    assert overall["operations"]["quality_pass_audio_seconds"] == 0

    failed_result = _result(run.run_id, "clip-q").model_copy(
        update={
            "status": "failed",
            "words": (),
            "speaker_ids": (),
            "failure": FailureDetails(code=FailureCode.TIMEOUT, retryable=True),
        }
    )
    failed = _single_english_sample(dataset, run, result=failed_result, quality_pass=True)
    overall = score_dataset([failed], dataset, run)["overall"]
    assert overall["counts"]["quality_pass_clips"] == 0
    assert overall["counts"]["quality_pass_clips"] == overall["denominators"]["quality_pass_clips"]

    ok = _single_english_sample(
        dataset, run, result=_result(run.run_id, "clip-q"), quality_pass=True
    )
    overall = score_dataset([ok], dataset, run)["overall"]
    assert overall["counts"]["quality_pass_clips"] == 1
    assert overall["counts"]["quality_pass_claimed_on_invalid_clips"] == 0
    assert overall["denominators"]["quality_pass_clips"] == 1


def test_dataset_completeness_is_explicit_and_can_be_required() -> None:
    dataset = build_dataset_manifest(DEFAULT_PLANNING_CATALOG, DatasetSplit.TEST)
    run = _run_manifest(dataset)
    sample = _single_english_sample(dataset, run, result=None, quality_pass=None)
    report = score_dataset([sample], dataset, run)
    completeness = report["dataset_completeness"]
    assert completeness["complete"] is False
    assert completeness["manifest_rows"] == len(dataset.rows)
    assert completeness["supplied_clips"] == 1
    assert completeness["missing_manifest_rows"] == len(dataset.rows) - 1
    assert sample.row_id not in completeness["missing_row_ids"]
    assert len(completeness["missing_row_ids"]) == len(dataset.rows) - 1
    with pytest.raises(ValueError, match="dataset is incomplete"):
        score_dataset([sample], dataset, run, require_complete=True)

    row_ids = {r.row_id: r for r in dataset.rows}
    full = [
        sample.model_copy(
            update={
                "clip_id": f"clip-{index}",
                "row_id": row.row_id,
                "pair_id": row.pair_id,
                "speech_mode": row.speech_mode,
                "recording_condition": row.recording_condition,
                "delivery_speed": row.delivery_speed,
                "interaction_challenge": row.interaction_challenge,
                "reference_words": (_gold_word().model_copy(
                    update={"language": LanguageLabel.UNDETERMINED}
                ),),
            }
        )
        for index, row in enumerate(row_ids.values())
    ]
    complete = score_dataset(full, dataset, run, require_complete=True)
    assert complete["dataset_completeness"]["complete"] is True
    assert complete["dataset_completeness"]["missing_row_ids"] == []
