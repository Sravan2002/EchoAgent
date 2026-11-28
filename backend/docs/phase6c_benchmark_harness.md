# Phase 6C: Offline STT Benchmark Harness

## Status and boundaries

The harness is an offline, synthetic-only evaluation package under
`backend/benchmark`. It contains no recorder, STT provider adapter, network
client, production API integration, or production database integration. The
existing production `MockTranscriber` is not imported or changed.

The 72 scenario cards and 360 assignment rows are fictional planning fixtures,
not recorded examples or measured outcomes. Scenario cards avoid Telugu
utterance text: two qualified Telugu reviewers must approve Telugu and
code-switch prompt wording before any future use. A 60-speaker design remains
an exploratory proposal and is not authorized by this implementation.

## Dataset and annotation

- `dataset.py` builds the deterministic 72-template / 30-pair / 60-speaker-slot
  / 360-row planning catalog. Speakers/pairs and templates stay in one split.
- `DatasetManifest` binds split row assignments to a SHA-256 catalog digest.
  `validate_manifest_against_catalog` rejects stale or altered catalogs.
- `models.py` provides versioned gold annotations, word timestamps, speaker and
  language labels, overlap groups, non-speech events, adjudication records, and
  a provider-neutral result envelope.
- Every planned item is visibly marked `unapproved_planning_fixture`.

## Run and scoring API

The package exports `build_dataset_manifest`, `RunManifest`,
`BenchmarkSample`, and `score_dataset`. A caller supplies only synthetic
gold/result records; no call or provider is made. The run manifest records
dataset/split and gold versions, provider/model identifiers, audio-preparation
settings, metric configuration, quality thresholds, and a UTC timestamp. Its
configuration fingerprint excludes run ID and timestamp. Identical scoring
inputs and configuration produce deterministic scores and seeded pair-cluster
bootstrap samples.

WER and CER use the versioned normalizer `echo-normalization/1.0.0`: NFC,
Unicode punctuation boundaries, collapsed whitespace, and Latin-script
case-folding only for English-labelled words. Telugu script, `und`-labelled
words, digits, number strings, fillers, and code-switch content are not
transliterated or linguistically rewritten. CER uses UAX #29 extended
grapheme clusters through the optional pinned `regex` dependency.

WER, CER, DER, timing errors, latency percentiles, categorized terminal and
attempt failures, retries, billable failures, and costs are reported with
denominators and speech-mode / recording-condition counts. Attempt outcomes
must be supplied to report attempt-level failures; retry counts without
attempt records are rejected. Word scoring preserves per-speaker streams for
overlapping speech. Seeded confidence intervals default to 10,000 resamples at
95% and resample role-play pairs so paired speakers are retained together.
Empty references, unattributed
reference speaker-time, and missing provider results remain explicit in
reports. Word-record WER keeps one scoring unit per supplied word, including
punctuation-only records (compared by their NFC text); only the plain-text
`word_error_rate` and CER treat punctuation as a boundary and drop it.

`score_dataset` scores the supplied samples; `counts.clips` is the number
supplied, not the manifest size. Every report carries `dataset_completeness`
(`manifest_rows`, `supplied_clips`, `missing_manifest_rows`,
`missing_row_ids`, `complete`), and `require_complete=True` rejects a dataset
with manifest rows that have no sample. A sample whose result is missing counts
as a missing result; a manifest row with no sample at all is reported as
missing. `counts.quality_pass_clips` counts only clips with a successful result,
matching `denominators.quality_pass_clips`; quality-pass claims on failed or
missing results are shown in `counts.quality_pass_claimed_on_invalid_clips`.

The harness does not choose or apply an approved provider-quality threshold.
`QualityThresholds` defaults are empty and marked
`provisional_unapproved`. A caller-supplied quality-pass value must name its
rule; no pass/fail values are inferred by the benchmark.

## Synthetic fixture storage

`privacy.py` is a local JSON fixture store, independent of production SQLite.
It requires an absolute storage root outside the repository and restricts
records to bounded JSON explicitly marked `synthetic=true`. It provides
expiry, deletion, and withdrawal operations with content-free local audit
entries. Proposed retention values (capped at 90 days for fixtures,
7 days for withdrawal deletion, and 30 days for backup expiry) are configurable
but unapproved.

The store is **not** encrypted and does not provide verified access controls,
backup/replica deletion, provider deletion, infrastructure isolation, or legal
compliance. It is suitable only for synthetic fixtures—not participant
recordings, personal information, production records, credentials, or provider
payloads. No participant recording, recruitment, upload, or real provider
evaluation is authorized.

## Validation

From `backend`, install the development-only test requirements (including the
optional grapheme dependency and pytest) and run the complete suite:

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements-test.txt
.\venv\Scripts\python.exe -m pytest -q
```

The benchmark suite uses synthetic data only. It tests catalog integrity and
split leakage, normalization and metrics, result and annotation validation,
privacy-store deletion/expiry, report reproducibility, and missing/failure
results.

## Still requiring owner approval

The proposed pilot, retention schedule, final consent and legal/privacy review,
compensation and data rights, access roles, separate collection environment
and managed-key/backup design, provider and region, provider-processing terms,
and any quality thresholds or cost cap remain unresolved. Approval of this
offline harness does not authorize recording or provider processing.
