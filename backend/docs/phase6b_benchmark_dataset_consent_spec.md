# Phase 6B: Consented STT Benchmark Dataset and Consent Specification

**Status:** Finalized design specification for an offline, synthetic-only
benchmark harness. This is not approval to recruit participants, record audio,
or upload data to a provider. No participants have been recruited, no
recordings or uploads have occurred, and no measured benchmark results exist.

This specification defines a synthetic, scripted-speech benchmark for Telugu,
Indian English, and Telugu-English code-switching. It is not a collection of
personal calls and is not evidence of real-world transcription accuracy.
Vendor capabilities, consent, storage, and retention must receive the required
approvals before collection or external processing.

## 1. Scope and safety boundary

- Use only newly authored fictional scenarios and fictional facts. Do not copy,
  pseudonymize, adapt, or derive scripts from user conversations, contacts,
  call history, or any production record.
- Participants may perform fictional role-play using scenario cards. They must
  not disclose personal details. Stop a take if personal information is
  accidentally spoken; quarantine and delete it, and record a replacement take
  only if the participant agrees.
- No recording, provider upload, paid API call, or production-provider
  activation is authorized by this specification.
- Do not use any production database, production credential, mobile history,
  or the existing plaintext SQLite call-history store for benchmark material.
- A benchmark run must not be deployed until a separate environment, access
  controls, encryption/key custody, deletion procedures, and any provider
  terms have been reviewed and approved.
- Benchmark audio and transcripts are not anonymous. Speaker IDs are
  pseudonyms; voice is identifying information.

## 2. Fictional script catalogue

### 2.1 Scenario families

Author 24 original prompt templates for each speech mode below, for 72
templates total. Each template describes a two-person, benign role-play rather
than prescribing every word. The role-play keeps speech natural while limiting
content to fictional facts. Each scenario card identifies its fictional names,
places, dates, number-like strings, required facts, and permitted turn-taking
challenge.

| Speech mode | Fictional scenario families |
|---|---|
| Telugu-only | Plan a pretend community-library event; coordinate an imaginary garden-club meeting; compare a fictional class timetable; find a made-up park entrance; check supplies for a hobby activity; resolve a harmless scheduling mix-up. |
| Indian English | Arrange a fictional neighbourhood activity; confirm a made-up event time; give directions inside an imaginary venue; check a pretend object inventory; reschedule a hobby class; clarify an invented date or numeric code. |
| Telugu-English code-switch | Plan an imaginary event with English time slots; coordinate a pretend route with English landmark names; discuss a fictional class schedule mixing Telugu conversation and English labels; verify a made-up inventory with English item names; correct a fictional date; negotiate a harmless schedule change. |

Across each mode, rotate these content and delivery features so they are not
confounded with language:

- Fictional names and place names; a small set of explicitly synthetic,
  non-routable-looking number strings such as `000-000-0000`; and clearly
  fictional dates. These are test tokens, must never be dialed, and must not
  resemble participant contact data.
- Slow, comfortable, and brisk delivery; pauses, fillers, repetitions,
  self-corrections, and one planned interruption.
- A limited number of two-speaker overlap intervals, with the overlap
  explicitly scripted and annotated.
- Clean close-microphone audio plus balanced, mild room reverberation, modest
  microphone-distance change, and low-level controlled background sound.
  Avoid uncontrolled public or private environments.
- Speakers use their own comfortable Telugu variety and Indian English speech;
  never direct a participant to imitate a person or a stereotyped accent.

Scenario templates and recording condition assignments must be balanced across
the three modes. Do not infer language ability, accent, age, or gender from
audio. Any optional self-description must be minimal, voluntary, and separately
consented.

### 2.2 Minimum feasibility pilot proposal

The proposed floor is **60 consenting speakers**, paired within split into 30
two-person role-play pairs. Each person participates in one split only. Each
pair records four prompts per speech mode (12 clips per pair, approximately
20–45 seconds per clip), rotating prompts and recording conditions within its
split. This yields 360 planned assignments (120 per speech mode and 40 per mode in
each split) and, if recorded at the proposed duration, 2–4.5 hours of source
audio.

The 24 templates per mode are assigned to split-specific pools: 14 train,
5 development, and 5 locked test templates. Pair assignments rotate templates
within each pool so each template is repeated by multiple pairs. No template,
speaker, pair, take, or derivative clip crosses a split. This pilot is for
workflow feasibility and exploratory provider comparison only. Twenty held-out
speakers per mode are not enough to claim narrow uncertainty bounds or
population-level performance. Calculate a confirmatory sample size from
speaker-level pilot variance and desired confidence-interval width before
expansion.

The same speakers participate in all three modes within their assigned split;
language results are therefore repeated measures, not three independent
groups of 20 speakers. The locked test split contains 10 role-play-pair
clusters, which are the independent resampling units for exploratory
comparisons. The 14/5/5 pools target unseen wording, not unseen scenario
families. Because each development/test pool has five templates and the
catalogue has six families, designate the same family as train-only and
distribute the other five families one-per-template in development and test.
Do not claim family-level generalization.

Telugu scenario text must be authored or translated by qualified Telugu
speakers and reviewed by two independent Telugu language reviewers before use.
English and mixed-language prompt cards must also be reviewed for natural,
non-stereotyped Indian English and code-switching. Any sample utterances
created during design are examples only until this review is complete.

## 3. Participant consent draft

**Draft only. Legal, privacy, and project-owner review is required before
recruitment or recording. Replace all bracketed fields.**

### EchoAgent simulated-speech benchmark participation

**Purpose.** We invite you to participate in a research and evaluation
benchmark for speech-to-text systems. You will take part in short, fictional
role-play conversations in Telugu, Indian English, or Telugu-English
code-switching. The benchmark evaluates transcription and, where described,
speaker labels and word timing. It does not evaluate your intelligence,
language worth, health, or identity.

**What participation involves.** If you agree, we will record your voice while
you and another participant act out fictional scenarios. We may create
verbatim transcripts and timing, language, speaker, overlap, and speech-event
annotations. We will not ask for real contact details, real call content, or
private stories. Please do not include personal information. You may skip any
prompt, pause, or stop at any time without penalty.

**No voice cloning.** The recording will not be used to clone, imitate, or
recreate your voice, create a voice model, or train a voice-cloning system.

**Outside-provider processing.** No recording or transcript will be sent to an
outside AI/STT provider unless the project has separately approved that
provider and you give separate, optional consent after being told the
provider's name, data sent, purpose, processing region, retention/deletion
terms, and any relevant risks. Refusing provider processing will not affect
your participation. This document alone does not authorize an upload.

Optional provider permission (complete only after the separate notice):

- [ ] I agree to the provider processing described in that notice.
- [ ] I do not agree.

**Who can access the materials.** Access to identifiable audio, transcripts,
annotations, and the participant-code linkage is limited to [named project
roles] for [specific purpose]. The materials will not be placed in production
call history or made public. Any sharing of audio, transcripts, or
participant-level results requires separate explanation and approval:
[describe whether any sharing is proposed].

**Retention.** The proposed policy is to delete identifiable audio within 30
days after the benchmark run and quality review are complete, and to delete all
linked transcripts and annotations no later than 90 days after recording.
Backups will be access-restricted and expire within 30 days after primary
deletion. Only aggregate benchmark statistics and non-identifying run
metadata may be retained after that, subject to a review that the retained
results cannot reasonably identify a participant. If this schedule changes,
we will explain the change and seek any required renewed consent before
collection.

**Withdrawal and deletion.** You may withdraw at any time by contacting
[project contact] and providing your participant code [how to find it]. We
will stop further use, isolate the participant's materials, and delete active
copies of the audio, transcript, annotations, and linkage record within seven
days after a verified request. If separately approved provider processing
occurred, we will request deletion from that provider and report any limits.
Backups may take up to 30 additional days to expire; they will not be used and
deletion instructions will be reapplied before any restore. We may be unable
to remove data already irreversibly aggregated into non-identifying published
results or lawfully retained records. We will tell you before participation
what results, if any, may be published.

**Risks and safeguards.** A voice recording may identify you. There is a
residual risk of unauthorized access despite access controls and encryption.
Audio and transcripts will be kept in a dedicated, access-restricted benchmark
environment and excluded from ordinary logs and crash reports. [Describe
specific approved storage and security controls before use.]

**Compensation and rights.** [State compensation and whether payment is
affected if you stop early; recommended approach is no penalty for stopping.]
Your permission covers only the benchmark purpose described here and does not
grant permission to clone your voice or use it for unrelated training or
public release. [Legal review: specify any necessary limited-use license and
applicable terms.]

**Questions and choice.** You may ask questions before agreeing. For questions
or withdrawal, contact [name/team and contact details].

Participant name: [name]<br>
Participant code: [code]<br>
Signature or recorded agreement: [method]<br>
Date: [date]<br>
Project contact: [contact details]

## 4. Annotation specification

Keep the verbatim gold annotation separate from prompts, normalized scoring
text, provider outputs, and participant identity. Use UTF-8 JSON with a
versioned schema, for example `echo.gold-transcript/1.0.0`.

### 4.1 Word-level record

Each audible spoken word is represented separately:

```json
{
  "id": "word-0001",
  "start_ms": 1250,
  "end_ms": 1480,
  "speaker_id": "spk-01",
  "text": "fictional",
  "language": "en-IN",
  "overlap_group": null,
  "uncertain": false
}
```

- Store timestamps relative to the beginning of the audio in integer
  milliseconds. Record word onset and offset; do not force non-overlapping
  timing.
- Assign stable, clip-local speaker IDs (`spk-01`, `spk-02`) in order of first
  audible occurrence. Use `null` when the speaker cannot be attributed.
  Speaker IDs are not names or identities.
- Tag each word with `te-IN`, `en-IN`, or `und`. A language span may switch
  within a speaker turn. Mark uncertain word boundaries or language assignment
  for adjudication rather than guessing.
- Preserve every audible repetition, filler, false start, and partial word
  using the adopted marker convention. Do not silently repair grammar or
  replace speech with the scenario prompt.
- Mark unintelligible speech as a timed token such as `[unintelligible]`.
  Never infer the missing words from the script.

### 4.2 Events, overlap, and annotation provenance

- Store non-speech vocal events (for example, laughter, cough, gasp) as
  separate timed events with `event_type`, `speaker_id` if known, and an
  uncertainty marker. Do not insert them into the word sequence unless the
  scoring protocol explicitly says so.
- Represent simultaneous speech with independent word intervals for each
  speaker and an explicit overlap interval/group. Preserve overlap; do not
  serialize it into an artificial turn order.
- Each asset has an opaque asset ID, schema version, duration, split,
  scenario-template version, and recording-condition metadata. Keep the
  participant-code linkage separate and access restricted.
- Retain two independent annotations for every clip. Annotators first work
  independently and are blinded to provider output. A third qualified
  adjudicator reviews every disagreement and any uncertainty flag. Preserve
  pre-adjudication labels and decisions; do not overwrite disagreement
  history.
- Maintain an annotation guide, Telugu variant/loanword lexicon, script
  version, and adjudication log with explicit version numbers. Freeze the gold
  dataset before opening the locked test outputs.

### 4.3 Validation checks

Flag for human review if IDs are duplicated, timestamps are negative or beyond
asset duration, an end precedes a start, speaker references are invalid,
language tags are malformed, words fall outside the audio, or overlap is
present but not marked. Do not automatically rewrite gold annotations to make
them fit a schema. Record check results and resolve them before freezing.

## 5. Transcription and normalization rules

Maintain the canonical verbatim annotation unchanged. Each metric consumes a
separate, versioned normalized view. Publish the exact normalizer and retain
both raw and normalized references and hypotheses.

### 5.1 Canonical writing conventions

- Write Telugu words in Telugu script and Indian English words in Latin
  script. In a code-switched utterance, switch script at lexical boundaries
  and preserve the language actually spoken; do not translate.
- Do not use Romanized Telugu in the canonical gold text. If a display
  transliteration is ever needed, store it as a separate, non-scored layer.
- Preserve Telugu dialect, morphology, honorifics, and meaningful sound
  distinctions. Do not normalize a dialect form into a different word.
- Establish and version a Telugu orthographic and borrowed-word lexicon before
  annotation. Annotators classify a borrowed item using that guide; ambiguous
  items are flagged and adjudicated, not resolved by ad-hoc transliteration.
- Preserve fillers, repetitions, false starts, and audible partial words.
  Punctuation is for readability, not a representation of exact prosody.

### 5.2 Primary WER normalization

1. Apply Unicode NFC.
2. Normalize runs of whitespace to one space and tokenize on whitespace.
3. Remove punctuation used only as punctuation under the versioned
   punctuation table; do not remove Telugu vowel signs, combining marks, or
   other meaningful characters.
4. Case-fold Latin-script English tokens only. Do not case-transform Telugu.
5. Preserve lexical content, word order, code-switch boundaries, fillers,
   repetitions, and false starts.
6. Do not translate, transliterate, stem, remove a speaker's words, or convert
   spoken number words to digits (or digits to number words).

Compute `WER = (substitutions + deletions + insertions) / reference words`.
Report the reference-word denominator. For an empty reference, report the
case separately; do not silently omit it.

### 5.3 Primary CER normalization

Use the same NFC, punctuation, and whitespace policy as WER, then calculate
edit distance over Unicode grapheme clusters (not bytes or code points).
Preserve Telugu combining marks and script differences. Report Telugu,
English, and code-switch subsets separately; optionally report a secondary
code-point CER for comparison, clearly labeled.

### 5.4 Numbers, dates, punctuation, and code-switches

- Transcribe number words as spoken in the language and script used. For a
  clearly spoken digit sequence, use the fixed digit-by-digit convention and
  preserve leading zeros. Never infer or convert a value based on the
  scenario.
- Transcribe dates in the order and form spoken; do not reorder, expand, or
  convert them to a locale-specific format. The scenario card supplies the
  intended fictional value for verification, not permission to override what
  was audible.
- Use a fixed punctuation table consistently in annotation and scoring.
  Report raw-text results as a secondary view if punctuation behavior matters.
- Tag each code-switched word with its spoken-language label. Do not collapse
  Telugu and English words into one language or transliterate Telugu to make
  scoring easier.
- If useful, provide a separate secondary numeric-equivalence score, but never
  substitute it for the primary literal score.

## 6. Dataset splitting and evaluation protocol

### 6.1 Speaker- and template-disjoint splits

For the 60-speaker feasibility pilot, assign 20 speakers (10 role-play pairs)
to each of train, development, and test. Both members of a pair remain in the
same split. All recordings, sessions, takes, and derived clips for a speaker
remain in that split. Template pools are also disjoint (14/5/5 per speech
mode) to measure generalization to unseen scenario wording.

“Train” here means development of annotation materials, scoring tools, and
normalization rules only. It does **not** authorize training, fine-tuning, or
providing audio to an STT provider. Development may be used for configuration
decisions, and the locked test set is evaluated only after the scripts, gold
labels, provider settings, normalization, and thresholds are frozen. Do not
tune to test transcripts or provider outputs.

Stratify assignments across speech mode, recording condition, overlap, and
available self-described language varieties. Collect no demographic attribute
unless it is justified, optional, and separately approved. Small subgroups are
descriptive only; never claim subgroup performance from inadequate coverage.

### 6.2 Metrics and denominators

Report counts, denominators, and results overall and separately for Telugu,
Indian English, and code-switching, plus preregistered condition slices:

- **WER and CER:** report primary normalized scoring, raw-text secondary
  scoring, reference token/grapheme counts, and failed/empty outputs.
- **Diarization error rate (DER):** report missed speech, false alarm, and
  speaker confusion separately; preregister the scoring implementation,
  speaker mapping, collar (proposed: 250 ms), and overlap treatment. Use a
  scoring tool/version fixed before the locked test.
- **Word timing:** report absolute onset/offset boundary error in milliseconds,
  median, p95, and percentage within a preregistered tolerance (proposed:
  500 ms). Missing or unmatched words count as boundary failures, not
  exclusions.
- **Latency:** measure client wall time from request submission through final
  result, including upload and queueing. Report p50/p95 and real-time factor,
  with audio duration, region, network, concurrency, and retries disclosed.
- **Failures:** report attempts failed / eligible submitted attempts and
  unique clips ending in failure / eligible clips. Categorize timeout,
  provider error, invalid response, rate-limit, and other failures. Accuracy
  over all eligible clips treats failed output as empty; also report accuracy
  conditional on successful transcription.
- **Cost:** report total billed provider cost, including billable failures and
  retries, divided by successful audio minutes. Also report total cost per
  eligible submitted audio minute and a separately approved cost cap. Do not
  conceal retries or count duplicate attempts as unique clips.

Fix client hardware, network, provider region, concurrency levels, timeout,
retry policy, and model/configuration before the run. Record provider/model
identifiers, request settings, dataset and gold versions, timestamps, and
non-sensitive run IDs. Do not log request content, audio, transcripts, or
credentials.

### 6.3 Uncertainty and proposed acceptance gates

Use paired, speaker-clustered bootstrap confidence intervals (proposed:
10,000 resamples) for WER/CER, DER, timing, latency, failures, and cost.
Resample speakers or role-play pairs as the independent unit, not individual
words or clips. For provider comparisons use the same test clips and paired
resamples. Report wider uncertainty rather than imply precision the pilot
cannot support.

Acceptance gates have two levels:

1. **Dataset/readiness gates:** 100% of collected clips have valid consent,
   synthetic script provenance, and required access/retention metadata; every
   clip has two independent annotations and all disagreements resolved or
   explicitly marked unresolved; all schema/timing checks pass or have
   documented adjudication; no speaker, pair, template, or derivative clip
   crosses a split; and deletion/access controls are verified before any
   upload.
2. **Provider quality gates:** no product-level accuracy threshold is approved
   by this specification. Candidate pilot-only targets for owner review are
   WER <=20%, CER <=10%, DER <=15%, at least 90% of word boundaries within
   500 ms, p95 real-time factor <=2, and terminal clip failure rate <=5%.
   These figures are proposed screening thresholds, not evidence-based
   requirements or measured results. Require the agreed confidence bound,
   not only a point estimate, to pass. Set a monetary cap before testing.
   The project owner must approve or replace every quality/cost threshold
   before provider evaluation.

Treat results from the 60-speaker pilot as exploratory. A confirmatory sample
size and subgroup minimums require a separate power/precision calculation
after the pilot, before collecting more data or making product claims.

## 7. Privacy, security, retention, and deletion

### 7.1 Storage and access

- Use a dedicated benchmark environment, storage, identity, and credentials,
  separate from production accounts, databases, backups, logs, and network
  permissions. Production credentials must not read benchmark material;
  benchmark credentials must not read production data.
- Do not use production SQLite, even as a benchmark table or attachment store.
  The current production call-history database is plaintext and Phase 5
  application-level encryption, multi-user ownership, and retention are not
  implemented.
- Before collection, require approved encryption in transit and at rest,
  externally managed keys, documented key rotation/recovery, least-privilege
  access, MFA for human users, and attributable access audits. Do not put keys
  in the database, source code, client app, or ordinary configuration.
- Keep participant consent/linkage records separate from audio, prompts,
  transcripts, and annotations. Use random benchmark-only asset IDs; exclude
  participant names from filenames and run logs.
- Logs, traces, crash reports, analytics, CI artifacts, and support tickets may
  contain operational metadata only. Never include scripts paired with
  identity, audio, transcripts, provider payloads, or credentials.
- Provider processing requires a separate approval gate covering the current
  provider terms, training use, retention/deletion behavior, region and
  subprocessors, security commitments, and evidence that deletion requests can
  be fulfilled. If the provider cannot meet the approved retention or region
  policy, do not upload.

### 7.2 Proposed retention schedule

Retention begins at the recording timestamp. Proposed maximums:

- Delete source audio within **30 days after the benchmark run and quality
  review are complete**, and no later than **90 days after recording**.
- Delete linked transcripts, word annotations, scenario-to-asset mapping,
  adjudication notes, temporary exports, and participant linkage no later
  than **90 days after recording**. Retain them only as long as needed for
  evaluation and quality review.
- On withdrawal, stop processing and revoke access immediately; delete active
  copies of the participant's audio and linked records within **7 days**.
  Request and verify provider deletion for any separately approved external
  processing.
- Purge or expire backup copies within **30 days after primary deletion**.
  Restrict backups from ordinary use and reapply deletion records before any
  restore.
- After expiry, retain only aggregate non-identifying metrics, configuration
  versions, and a content-free run manifest. Do not retain per-speaker scores,
  transcripts, or audio without renewed, explicit approval.

Maintain a minimal deletion audit record containing a random request ID,
asset-count/status, action timestamps, and completion outcome—not deleted
content. Before launch, test deletion across primary storage, replicas,
caches, exports, provider storage, and backup restore procedures.

## 8. QA acceptance checklist

Before any recording:

- [ ] Project owner approves the pilot size, speech modes, script templates,
  privacy notice, consent form, compensation, access list, retention, and
  withdrawal procedure.
- [ ] Two qualified Telugu reviewers approve Telugu and code-switch prompts,
  lexicon, and orthographic guidance.
- [ ] Legal/privacy review approves consent, rights/licensing, participant
  withdrawal limitations, and jurisdiction-specific requirements.
- [ ] A separate benchmark environment, encryption/key custody, backup cycle,
  access audit, and deletion verification are in place and tested.
- [ ] No production data paths, production credentials, or plaintext
  production SQLite are reachable by the benchmark.

Before freezing the gold set:

- [ ] Every recording has explicit consent and a synthetic-only provenance
  record.
- [ ] Two blind annotations exist per clip; disagreements have third-person
  adjudication or are explicitly marked unresolved and excluded by a
  preregistered rule.
- [ ] Word timing, speaker IDs, language spans, overlap, and event labels pass
  validation.
- [ ] Normalization version, metric implementation, split manifest, and
  acceptance thresholds are frozen.
- [ ] Speakers, pairs, templates, sessions, and derivatives are disjoint
  across splits.

Before any future provider upload:

- [ ] Provider, model, region, processing terms, retention, deletion, training
  use, and subprocessors are reviewed and approved.
- [ ] Separate, optional participant permission explicitly covers that
  provider processing.
- [ ] Cost cap, retry policy, latency setup, and privacy-safe logging are
  tested using non-sensitive fixtures.
- [ ] No real call, contact, production transcript, credential, or personal
  script content is present.

## 9. Decisions requiring approval

1. Approve or revise the proposed **60-speaker exploratory pilot**, including
   20 speakers per split and the 72-template catalogue.
2. Approve the proposed retention schedule: audio within 30 days after
   evaluation (maximum 90 days from recording), linked transcript/annotations
   within 90 days, withdrawal deletion within 7 days, and backup expiry within
   30 days after primary deletion.
3. Approve participant compensation, limited-use rights language, sharing
   plans, named access roles, and the final consent wording after legal review.
4. Approve or replace the proposed provider screening thresholds and cost cap;
   the example thresholds in this draft are not validated product requirements.
5. Decide whether future use is limited to internal comparison or whether any
   aggregate results may be shared externally.
6. Approve a separate environment and managed key/backup design before any
   data collection. The current Phase 5 production SQLite and development
   authentication profile do not satisfy these requirements.
7. Approve any provider and region only after separate privacy and terms
   review. This specification does not authorize provider processing.

Approval of this specification is not consent to record participants and does
not authorize a provider upload. A separate approval must explicitly authorize
recruitment/recording before those activities begin.

## 10. Finalized offline harness protocol

This section resolves scoring and implementation ambiguities for the
synthetic-only harness. It does not resolve the approvals in Section 9.

### 10.1 Fixture and run boundaries

- The 72-template catalogue and 360-row pilot plan are planning fixtures only.
  Their speaker and pair identifiers identify fictional assignment slots,
  not recruited people. They contain no audio, transcript, participant
  linkage, or provider output.
- Template family assignment is fixed: the same scenario family is
  train-only, and each of the other five families contributes one template to
  development and one to test, per speech mode. The evaluation is about
  generalization to held-out wording within those five families.
- Scenario cards contain fictional instructions and non-routable test tokens,
  not prescribed utterances. Telugu and code-switch prompt text, orthography,
  and loanword guidance remain unavailable for use until reviewed by two
  qualified Telugu reviewers.
- A run manifest records versions, configuration, opaque fixture IDs, and
  operational metadata only. It never contains audio, transcript text,
  credentials, participant identity, provider request/response bodies, or
  free-form provider metadata.
- The harness is offline. A provider adapter, recorder, participant workflow,
  and production API/database integration are out of scope and must fail
  closed if introduced before their separate approvals.

### 10.2 Normalization and transcription scoring

- The normalizer identifier is `echo-normalization/1.0.0`. Apply NFC, then
  replace each punctuation code point (Unicode General Category `P*`) with a
  token boundary, except ASCII apostrophe (`'`) or right single quotation
  mark (`’`) between Latin letters, which is preserved. Collapse Unicode
  whitespace and trim. Do not apply NFKC, transliteration, stemming, or
  script conversion.
- Latin-script tokens tagged `en-IN` are case-folded. Telugu-script tokens,
  tokens tagged `te-IN`, and `und` tokens are not case-transformed. A script
  transition alone does not create a token boundary.
- Gold WER tokens come from the word-level annotation records; a gold word
  must not be split by whitespace normalization. Hypothesis word records are
  normalized independently and each record contributes one token. When only
  text is available, whitespace is the sole token separator after the
  punctuation rule above. Number words, digits, leading zeros, fillers,
  repetitions, and code-switches remain literal.
- CER uses the same normalized text and counts Unicode extended grapheme
  clusters (UAX #29), including spaces. The implementation and Unicode
  segmentation dependency/version are pinned by the benchmark requirements
  file. Code points are not an acceptable substitute.
- Primary aggregation is micro: sum edit counts and divide by summed
  reference-word or reference-grapheme counts. Empty-reference items are
  reported separately and excluded only from the ratio denominator; they are
  never silently dropped from item/failure counts. Language slices use the
  gold language labels, with mixed-language clips reported as
  code-switching; raw-text scores are secondary.
- For overlap, score word streams independently per reference speaker after
  deterministic one-to-one speaker mapping; compare each speaker stream in
  start-time order and sum edit counts across streams. This prevents
  simultaneous speech from being serialized into a fabricated word order.
  Speaker-unattributed words are reported as a separate stream and are not
  assigned to an identified speaker.

### 10.3 Diarization, timing, and operational metrics

- DER uses a configurable collar, provisionally 250 ms, around reference
  speaker boundaries. All simultaneous reference speaker time is scored;
  overlap is not ignored or collapsed. A deterministic one-to-one speaker
  mapping maximizes reference/hypothesis speaker-time intersection. Report
  miss, false alarm, confusion, reference speaker-time, and ignored
  unattributed-reference time separately.
- Word timing aligns normalized words deterministically. Substitutions are
  matched alignment pairs; insertions and deletions are unmatched boundary
  failures. Report absolute onset and offset errors separately and per-word
  success only when both boundaries fall within the configured tolerance,
  provisionally 500 ms. Missing timing is a failure, not an exclusion.
- Latency percentiles use recorded end-to-end durations for eligible
  submitted attempts, including terminal failures when duration is known.
  Report the number of eligible attempts and measured durations.
- Attempt failure rate is failed attempts divided by eligible submitted
  attempts. Terminal clip failure rate is unique clips ending in failure
  divided by eligible clips. Report categories and retries separately.
- Cost includes all billed retries and billable failures. Report cost per
  successful audio minute, per quality-passing audio minute, and per eligible
  submitted audio minute. If a denominator is zero, return a null rate and
  publish the zero denominator; do not report a success-shaped zero cost.
- Confidence intervals use a seeded, paired cluster bootstrap over role-play
  pairs, preserving all modes and provider results within each sampled pair.
  Use 10,000 resamples and a two-sided 95% percentile interval by default;
  report cluster count and seed. The 60-speaker proposal has only 10 test
  pairs and is exploratory; these intervals do not authorize product claims.

### 10.4 Privacy implementation status and unresolved approvals

- Retention durations in Section 7 are proposed defaults, not approved policy
  or a guarantee. A configurable policy may represent the 90-day linked-data
  maximum, 7-day withdrawal target, and 30-day backup-expiry target with an
  explicit unapproved status. Audio expiry is the earlier of 30 days after
  run/quality review and 90 days after recording.
- The offline harness may store only synthetic fixture records. Any local
  fixture store is unencrypted and provides no verified access control,
  backup, replica, crash-report, proxy-log, or restore guarantee. Do not put
  participant data in it. A durable participant-data store remains blocked
  pending approval of a separate encrypted environment and key/backup design.
- Deletion interfaces and content-free audit records can be tested locally,
  but they do not prove deletion from backups, exports, replicas, caches, or a
  provider. No compliance claim is permitted on that basis.
- The consent form, 60-speaker pilot, retention periods, compensation/rights,
  sharing plan, Telugu review, quality thresholds, cost cap, environment/key
  design, and any provider/region remain approval-dependent as listed in
  Section 9. Provider quality thresholds remain provisional and no provider
  evaluation is authorized by this specification.
