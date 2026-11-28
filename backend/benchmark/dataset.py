"""Deterministic synthetic planning catalogue; contains no media or utterances."""

from __future__ import annotations

import hashlib
import json
from typing import Literal

from pydantic import Field, model_validator

from .models import (
    FIXTURE_STATUS,
    DatasetSplit,
    Identifier,
    SpeechMode,
    StrictModel,
)

CATALOG_VERSION = "1.0"
DATASET_VERSION = "0.1.0"
TEMPLATES_PER_MODE = 24
TEMPLATE_SPLIT_COUNTS = {
    DatasetSplit.TRAIN: 14,
    DatasetSplit.DEVELOPMENT: 5,
    DatasetSplit.TEST: 5,
}
PAIRS_PER_SPLIT = {
    DatasetSplit.TRAIN: 14,
    DatasetSplit.DEVELOPMENT: 8,
    DatasetSplit.TEST: 8,
}
ROWS_PER_PAIR_AND_MODE = 4
SPEECH_MODES = (
    SpeechMode.TELUGU,
    SpeechMode.ENGLISH,
    SpeechMode.CODE_SWITCH,
)
SPLITS = (
    DatasetSplit.TRAIN,
    DatasetSplit.DEVELOPMENT,
    DatasetSplit.TEST,
)

TRAIN_ONLY_FAMILY = "community_event"
SCENARIO_FAMILIES = {
    "community_event": "Plan a pretend community-library event.",
    "hobby_meeting": "Coordinate an imaginary garden-club meeting.",
    "class_timetable": "Compare a fictional class timetable.",
    "venue_directions": "Find a made-up park or venue entrance.",
    "hobby_supplies": "Check supplies for a harmless hobby activity.",
    "schedule_mixup": "Resolve a fictional scheduling mix-up.",
}
DELIVERY_SPEEDS = ("slow", "comfortable", "brisk")
RECORDING_CONDITIONS = (
    "clean_close_microphone",
    "mild_room_reverberation",
    "modest_microphone_distance_change",
    "low_level_controlled_background_sound",
)
INTERACTION_CHALLENGES = ("none", "disfluency", "interruption", "overlap")


class PlanningTemplate(StrictModel):
    fixture_status: Literal["unapproved_planning_fixture"] = FIXTURE_STATUS
    template_id: Identifier
    speech_mode: SpeechMode
    split: DatasetSplit
    ordinal: int = Field(strict=True, ge=1, le=TEMPLATES_PER_MODE)
    scenario_family: Identifier
    scenario_card: str = Field(strict=True, min_length=1, max_length=1_000)


class PlannedSpeakerPair(StrictModel):
    fixture_status: Literal["unapproved_planning_fixture"] = FIXTURE_STATUS
    pair_id: Identifier
    split: DatasetSplit
    speaker_slot_ids: tuple[Identifier, Identifier]

    @model_validator(mode="after")
    def validate_slots(self) -> PlannedSpeakerPair:
        if self.speaker_slot_ids[0] == self.speaker_slot_ids[1]:
            raise ValueError("a planned pair must contain two distinct speaker slots")
        return self


class PlannedSpeakerSlot(StrictModel):
    fixture_status: Literal["unapproved_planning_fixture"] = FIXTURE_STATUS
    speaker_slot_id: Identifier
    pair_id: Identifier
    split: DatasetSplit


class PlannedRow(StrictModel):
    fixture_status: Literal["unapproved_planning_fixture"] = FIXTURE_STATUS
    row_id: Identifier
    template_id: Identifier
    pair_id: Identifier
    split: DatasetSplit
    speech_mode: SpeechMode
    prompt_slot: int = Field(strict=True, ge=1, le=ROWS_PER_PAIR_AND_MODE)
    delivery_speed: Literal["slow", "comfortable", "brisk"]
    recording_condition: Literal[
        "clean_close_microphone",
        "mild_room_reverberation",
        "modest_microphone_distance_change",
        "low_level_controlled_background_sound",
    ]
    interaction_challenge: Literal["none", "disfluency", "interruption", "overlap"]


class DatasetManifestRow(StrictModel):
    row_id: Identifier
    pair_id: Identifier
    template_id: Identifier
    speech_mode: SpeechMode
    delivery_speed: Literal["slow", "comfortable", "brisk"]
    recording_condition: Literal[
        "clean_close_microphone",
        "mild_room_reverberation",
        "modest_microphone_distance_change",
        "low_level_controlled_background_sound",
    ]
    interaction_challenge: Literal["none", "disfluency", "interruption", "overlap"]


class DatasetManifest(StrictModel):
    fixture_status: Literal["unapproved_planning_fixture"] = FIXTURE_STATUS
    dataset_id: Identifier
    dataset_version: Literal["0.1.0"] = DATASET_VERSION
    catalog_version: Literal["1.0"] = CATALOG_VERSION
    catalog_sha256: str = Field(strict=True, pattern=r"^[a-f0-9]{64}$")
    split: DatasetSplit
    gold_annotation_version: Literal["1.0"] = "1.0"
    row_ids: tuple[Identifier, ...]
    pair_ids: tuple[Identifier, ...]
    speaker_slot_ids: tuple[Identifier, ...]
    template_ids: tuple[Identifier, ...]
    rows: tuple[DatasetManifestRow, ...]

    @model_validator(mode="after")
    def validate_manifest_ids(self) -> DatasetManifest:
        for field_name in ("row_ids", "pair_ids", "speaker_slot_ids", "template_ids"):
            values = getattr(self, field_name)
            if not values or len(set(values)) != len(values):
                raise ValueError(f"{field_name} must be non-empty and unique")
        row_ids = [row.row_id for row in self.rows]
        if not row_ids or len(set(row_ids)) != len(row_ids):
            raise ValueError("manifest rows must be non-empty and unique")
        if not set(row_ids).issubset(self.row_ids):
            raise ValueError("manifest row records must be listed in row_ids")
        if len(row_ids) != len(self.row_ids):
            raise ValueError("manifest must describe every listed row")
        if any(
            row.pair_id not in self.pair_ids or row.template_id not in self.template_ids
            for row in self.rows
        ):
            raise ValueError("manifest rows must reference listed pairs and templates")
        return self


class PlanningCatalog(StrictModel):
    catalog_version: Literal["1.0"] = CATALOG_VERSION
    fixture_status: Literal["unapproved_planning_fixture"] = FIXTURE_STATUS
    templates: tuple[PlanningTemplate, ...] = Field(min_length=72, max_length=72)
    speaker_pairs: tuple[PlannedSpeakerPair, ...] = Field(min_length=30, max_length=30)
    speaker_slots: tuple[PlannedSpeakerSlot, ...] = Field(min_length=60, max_length=60)
    rows: tuple[PlannedRow, ...] = Field(min_length=360, max_length=360)

    @model_validator(mode="after")
    def validate_plan_and_split_isolation(self) -> PlanningCatalog:
        templates = {template.template_id: template for template in self.templates}
        pairs = {pair.pair_id: pair for pair in self.speaker_pairs}
        slots = {slot.speaker_slot_id: slot for slot in self.speaker_slots}
        if len(templates) != len(self.templates):
            raise ValueError("template identifiers must be unique")
        if len(pairs) != len(self.speaker_pairs):
            raise ValueError("pair identifiers must be unique")
        if len(slots) != len(self.speaker_slots):
            raise ValueError("speaker slot identifiers must be unique")

        for mode in SPEECH_MODES:
            mode_templates = [template for template in self.templates if template.speech_mode == mode]
            if len(mode_templates) != TEMPLATES_PER_MODE:
                raise ValueError(f"{mode.value} requires exactly 24 templates")
            if {template.ordinal for template in mode_templates} != set(range(1, 25)):
                raise ValueError(f"{mode.value} template ordinals must cover 1 through 24")
            for split, expected_count in TEMPLATE_SPLIT_COUNTS.items():
                count = sum(
                    template.speech_mode == mode and template.split == split
                    for template in self.templates
                )
                if count != expected_count:
                    raise ValueError(f"{mode.value} {split.value} pool must have {expected_count} templates")
            mode_templates_by_split = {
                split: [
                    template
                    for template in mode_templates
                    if template.split == split
                ]
                for split in SPLITS
            }
            if any(
                template.scenario_family != TRAIN_ONLY_FAMILY
                for template in mode_templates_by_split[DatasetSplit.TRAIN]
            ):
                raise ValueError("the train template pool must use the train-only family")
            for split in (DatasetSplit.DEVELOPMENT, DatasetSplit.TEST):
                if {
                    template.scenario_family
                    for template in mode_templates_by_split[split]
                } != set(SCENARIO_FAMILIES) - {TRAIN_ONLY_FAMILY}:
                    raise ValueError(
                        f"{split.value} must contain one template from each held-out family"
                    )

        for split, expected_count in PAIRS_PER_SPLIT.items():
            if sum(pair.split == split for pair in self.speaker_pairs) != expected_count:
                raise ValueError(f"{split.value} must have {expected_count} speaker pairs")

        for pair in self.speaker_pairs:
            for slot_id in pair.speaker_slot_ids:
                slot = slots.get(slot_id)
                if slot is None or slot.pair_id != pair.pair_id or slot.split != pair.split:
                    raise ValueError("speaker-pair slots must exist and share the pair's split")
        if any(slot.pair_id not in pairs or pairs[slot.pair_id].split != slot.split for slot in self.speaker_slots):
            raise ValueError("speaker slots must reference an existing same-split pair")
        if sum(len(pair.speaker_slot_ids) for pair in self.speaker_pairs) != len(self.speaker_slots):
            raise ValueError("each speaker slot must belong to exactly one pair")

        row_ids: set[str] = set()
        template_splits: dict[str, set[DatasetSplit]] = {}
        pair_splits: dict[str, set[DatasetSplit]] = {}
        template_row_counts = {template_id: 0 for template_id in templates}
        pair_mode_counts: dict[tuple[str, SpeechMode], int] = {}
        pair_mode_slots: dict[tuple[str, SpeechMode], set[int]] = {}
        mode_counts = {mode: 0 for mode in SPEECH_MODES}
        for row in self.rows:
            if row.row_id in row_ids:
                raise ValueError("planned row identifiers must be unique")
            row_ids.add(row.row_id)
            template = templates.get(row.template_id)
            pair = pairs.get(row.pair_id)
            if template is None or pair is None:
                raise ValueError("planned rows must reference existing templates and pairs")
            if template.speech_mode != row.speech_mode:
                raise ValueError("planned row mode must match its template")
            if template.split != row.split or pair.split != row.split:
                raise ValueError("planned row, template, and pair must use the same split")
            template_splits.setdefault(row.template_id, set()).add(row.split)
            pair_splits.setdefault(row.pair_id, set()).add(row.split)
            template_row_counts[row.template_id] += 1
            pair_mode_key = (row.pair_id, row.speech_mode)
            pair_mode_counts[pair_mode_key] = pair_mode_counts.get(pair_mode_key, 0) + 1
            pair_mode_slots.setdefault(pair_mode_key, set()).add(row.prompt_slot)
            mode_counts[row.speech_mode] += 1

        if any(len(split_set) != 1 for split_set in template_splits.values()):
            raise ValueError("templates must not cross dataset splits")
        if any(len(split_set) != 1 for split_set in pair_splits.values()):
            raise ValueError("speaker pairs must not cross dataset splits")
        if any(count == 0 for count in template_row_counts.values()):
            raise ValueError("every planned template must appear in at least one row")
        if any(count != 120 for count in mode_counts.values()):
            raise ValueError("the plan must contain exactly 120 rows per speech mode")
        for mode in SPEECH_MODES:
            mode_rows = [row for row in self.rows if row.speech_mode == mode]
            for field_name, expected_values in (
                ("delivery_speed", DELIVERY_SPEEDS),
                ("recording_condition", RECORDING_CONDITIONS),
                ("interaction_challenge", INTERACTION_CHALLENGES),
            ):
                if {getattr(row, field_name) for row in mode_rows} != set(expected_values):
                    raise ValueError(
                        f"{mode.value} must cover every {field_name} category"
                    )
        for pair in self.speaker_pairs:
            for mode in SPEECH_MODES:
                if pair_mode_counts.get((pair.pair_id, mode), 0) != ROWS_PER_PAIR_AND_MODE:
                    raise ValueError("each pair must have four planned rows per speech mode")
                if pair_mode_slots.get((pair.pair_id, mode)) != {1, 2, 3, 4}:
                    raise ValueError("each pair's planned prompt slots must be unique and complete")
        return self


def build_planning_catalog() -> PlanningCatalog:
    """Build the same 72-template, 30-pair, 360-row planning fixture on every call."""
    templates: list[PlanningTemplate] = []
    template_ids_by_pool: dict[tuple[SpeechMode, DatasetSplit], list[str]] = {}
    for mode in SPEECH_MODES:
        ordinal = 1
        for split in SPLITS:
            count = TEMPLATE_SPLIT_COUNTS[split]
            pool_ids: list[str] = []
            for _ in range(count):
                template_id = f"template-{mode.value}-{ordinal:02d}"
                family = (
                    TRAIN_ONLY_FAMILY
                    if split == DatasetSplit.TRAIN
                    else tuple(
                        family
                        for family in SCENARIO_FAMILIES
                        if family != TRAIN_ONLY_FAMILY
                    )[(ordinal - 15) % 5]
                )
                mode_label = {
                    SpeechMode.TELUGU: "Telugu-only role-play",
                    SpeechMode.ENGLISH: "Indian English role-play",
                    SpeechMode.CODE_SWITCH: "Telugu-English code-switch role-play",
                }[mode]
                scenario_card = (
                    f"{mode_label}: {SCENARIO_FAMILIES[family]} "
                    "Use fictional people Mira and Kiran, the fictional date "
                    "2099-01-02, and the non-routable test string 000-000-0000 "
                    "only when naturally relevant. Keep all details invented; "
                    "do not use personal stories or real contact information. "
                    "Use each speaker's comfortable language variety; do not "
                    "imitate a named person or stereotyped accent."
                )
                templates.append(
                    PlanningTemplate(
                        template_id=template_id,
                        speech_mode=mode,
                        split=split,
                        ordinal=ordinal,
                        scenario_family=family,
                        scenario_card=scenario_card,
                    )
                )
                pool_ids.append(template_id)
                ordinal += 1
            template_ids_by_pool[(mode, split)] = pool_ids

    pairs: list[PlannedSpeakerPair] = []
    slots: list[PlannedSpeakerSlot] = []
    pair_ids_by_split: dict[DatasetSplit, list[str]] = {}
    for split in SPLITS:
        pair_ids: list[str] = []
        for ordinal in range(1, PAIRS_PER_SPLIT[split] + 1):
            pair_id = f"pair-{split.value}-{ordinal:02d}"
            slot_ids = (
                f"speaker-slot-{split.value}-{ordinal:02d}-a",
                f"speaker-slot-{split.value}-{ordinal:02d}-b",
            )
            pairs.append(
                PlannedSpeakerPair(
                    pair_id=pair_id,
                    split=split,
                    speaker_slot_ids=slot_ids,
                )
            )
            slots.extend(
                PlannedSpeakerSlot(speaker_slot_id=slot_id, pair_id=pair_id, split=split)
                for slot_id in slot_ids
            )
            pair_ids.append(pair_id)
        pair_ids_by_split[split] = pair_ids

    rows: list[PlannedRow] = []
    row_ordinal = 1
    challenges = INTERACTION_CHALLENGES
    conditions = RECORDING_CONDITIONS
    for split in SPLITS:
        for pair_index, pair_id in enumerate(pair_ids_by_split[split]):
            for mode in SPEECH_MODES:
                pool = template_ids_by_pool[(mode, split)]
                for prompt_index in range(ROWS_PER_PAIR_AND_MODE):
                    template_index = (pair_index * ROWS_PER_PAIR_AND_MODE + prompt_index) % len(pool)
                    rows.append(
                        PlannedRow(
                            row_id=f"planned-row-{row_ordinal:03d}",
                            template_id=pool[template_index],
                            pair_id=pair_id,
                            split=split,
                            speech_mode=mode,
                            prompt_slot=prompt_index + 1,
                            delivery_speed=DELIVERY_SPEEDS[
                                (pair_index + prompt_index) % len(DELIVERY_SPEEDS)
                            ],
                            recording_condition=conditions[prompt_index],
                            interaction_challenge=challenges[prompt_index],
                        )
                    )
                    row_ordinal += 1

    return PlanningCatalog(
        templates=tuple(templates),
        speaker_pairs=tuple(pairs),
        speaker_slots=tuple(slots),
        rows=tuple(rows),
    )


def build_dataset_manifest(
    catalog: PlanningCatalog,
    split: DatasetSplit,
    *,
    dataset_id: str | None = None,
) -> DatasetManifest:
    """Create a split manifest and bind it to the exact planning catalogue."""
    catalog_payload = json.dumps(
        catalog.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    catalog_hash = hashlib.sha256(catalog_payload).hexdigest()
    rows = [row for row in catalog.rows if row.split == split]
    pair_ids = sorted({row.pair_id for row in rows})
    template_ids = sorted({row.template_id for row in rows})
    slot_ids = sorted(
        slot.speaker_slot_id
        for slot in catalog.speaker_slots
        if slot.pair_id in pair_ids
    )
    manifest_rows = tuple(
        DatasetManifestRow(
            row_id=row.row_id,
            pair_id=row.pair_id,
            template_id=row.template_id,
            speech_mode=row.speech_mode,
            delivery_speed=row.delivery_speed,
            recording_condition=row.recording_condition,
            interaction_challenge=row.interaction_challenge,
        )
        for row in sorted(rows, key=lambda value: value.row_id)
    )
    return DatasetManifest(
        dataset_id=dataset_id or f"echoagent-synthetic-{split.value}",
        catalog_sha256=catalog_hash,
        split=split,
        row_ids=tuple(sorted(row.row_id for row in rows)),
        pair_ids=tuple(pair_ids),
        speaker_slot_ids=tuple(slot_ids),
        template_ids=tuple(template_ids),
        rows=manifest_rows,
    )


def validate_manifest_against_catalog(
    manifest: DatasetManifest, catalog: PlanningCatalog
) -> None:
    """Raise when a manifest is stale, mismatched, or contains leaked split IDs."""
    expected = build_dataset_manifest(
        catalog, manifest.split, dataset_id=manifest.dataset_id
    )
    if manifest != expected:
        raise ValueError("dataset manifest does not match the catalog and split")


DEFAULT_PLANNING_CATALOG = build_planning_catalog()

__all__ = [
    "CATALOG_VERSION",
    "DATASET_VERSION",
    "DEFAULT_PLANNING_CATALOG",
    "DatasetManifest",
    "DatasetManifestRow",
    "PlanningCatalog",
    "build_dataset_manifest",
    "build_planning_catalog",
    "validate_manifest_against_catalog",
]
