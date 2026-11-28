# EchoAgent backend

This directory contains a FastAPI service for generating messages and storing
call-session records. Message generation uses an OpenAI-compatible chat API;
call history uses SQLite. The call-audio pipeline is an integration point,
not a ready-to-use speech-to-text service.

## Get started locally

From `backend` in PowerShell, create a virtual environment and install the
runtime dependencies:

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` locally: set `OPENROUTER_API_KEY`, `OPENROUTER_BASE_URL`, and
`MODEL_NAME` for an OpenAI-compatible provider. The client is constructed
when the app is imported, so a nonempty API key is needed even to start the
server. A placeholder key is sufficient for checking `GET /`, but generating
messages requires working provider credentials and model access. Never commit
`.env` or real credentials.

```powershell
.\venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Visit `http://127.0.0.1:8000/` for the public health response and
`http://127.0.0.1:8000/docs` for the interactive API schema. Private API
routes are disabled by default; see the security section before enabling the
local development profile.

## API at a glance

| Route | Purpose |
| --- | --- |
| `GET /` | Public health response. |
| `POST /chat` | Developer chat: accepts `message` and returns `reply`. |
| `POST /generate-message` | Generates a `message` for Busy, Emergency, Travel, Hospital, or Broadcast mode. |
| `GET /api/call-sessions` | Lists saved call sessions, newest first. |
| `POST /api/call-sessions` | Creates or updates a call session. |
| `GET /api/call-sessions/{session_id}` | Retrieves a session. |
| `DELETE /api/call-sessions/{session_id}` | Deletes a session. |
| `POST /api/call-sessions/{session_id}/process-audio` | Processes supplied audio only when a pipeline is injected. |
| `GET /api/call-sessions/{session_id}/processing-status` | Retrieves a processing job's state. |

All routes in the table except `GET /` require the configured development
bearer token. `/generate-message` supports English, Telugu, Tinglish, and
Hindi, with optional contact memories and device context; Broadcast also
requires `broadcastAudience`. Consult `/docs` for the complete request and
response models.

## Code map

- `app/main.py` wires the API, authentication dependencies, and request limits.
- `app/models/message_request.py`, `app/prompts/`, and
  `app/services/` define message inputs, mode-specific prompts, provider
  calls, and preferred-name personalization.
- `app/security/` implements the current local-only bearer gate;
  `app/request_limits.py` bounds request buffering.
- `app/call_pipeline/` contains call-session models, classification,
  processing contracts, SQLite persistence, and API routes. Its mock
  providers are test fixtures, not production integrations.
- `tests/` covers the API, pipeline, privacy boundaries, and benchmark;
  `benchmark/` is a separate synthetic-only offline scoring harness.
  See [benchmark documentation](docs/phase6c_benchmark_harness.md) and
  [dataset and consent specification](docs/phase6b_benchmark_dataset_consent_spec.md).

## Configuration and security

`.env.example` lists supported settings. `OPENROUTER_API_KEY`,
`OPENROUTER_BASE_URL`, and `MODEL_NAME` configure chat and message generation.
`ECHOAGENT_CALL_HISTORY_DB_PATH` optionally selects the SQLite file; without
it, the default is `backend/call_history.sqlite3`. Relative paths are resolved
from the server's working directory.

For **local single-user development only**, set
`ECHOAGENT_ENVIRONMENT=development`,
`ECHOAGENT_AUTH_MODE=legacy-single-user`, and a secret
`ECHOAGENT_CALL_HISTORY_TOKEN`. Send it as
`Authorization: Bearer <token>` on private requests. An absent/disabled
authentication configuration returns `503`; a missing or invalid token in
the enabled profile returns `401`. This shared token is not multi-user
authentication and must not be embedded in the mobile app or used on a
shared or production server.

The processing fingerprint settings and legacy-key migration are described
below. Audio processing also needs explicitly injected providers; configuring
the fingerprint key alone does not enable it.

## Tests

The complete suite contains both `unittest` cases and pytest-style benchmark
tests, so unittest discovery alone does not run everything. Install the
development-only test requirements (which include the runtime requirements,
the benchmark's `regex` dependency, and `pytest`), then run:

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements-test.txt
.\venv\Scripts\python.exe -m pytest -q
.\venv\Scripts\python.exe -m compileall -q app benchmark tests
```

The suite uses mock providers and synthetic benchmark data; it does not
validate live provider credentials or real speech recognition.

## Integration boundaries

The backend generates message text; it does not itself send SMS or deliver
messages. It does not capture cellular call audio or ship a real transcription
or call-analysis provider. Multi-user authentication and owner-scoped call
history are also unavailable. Do not treat the mock providers or the
single-user development token as production substitutes.

## Call pipeline

The call pipeline processes audio explicitly supplied by a caller and persists
the resulting transcript and analysis. It does not capture cellular SIM audio,
provide a transcription or analysis vendor, or configure a live audio source.
Once authentication is enabled, the default FastAPI app still returns `503`
from the processing route until an application bootstrap injects a
configured `CallPipeline` into `app.state.call_pipeline`.

## Process supplied audio

`POST /api/call-sessions/{session_id}/process-audio` is available only in the
explicit `legacy-single-user` development profile until an OIDC provider and
owner-scoped persistence are implemented. The profile requires
`ECHOAGENT_AUTH_MODE=legacy-single-user`,
`ECHOAGENT_ENVIRONMENT=development`, and a configured
`ECHOAGENT_CALL_HISTORY_TOKEN`; it is rejected outside development. The example
configuration disables private APIs by default. This token is not multi-user
authentication and must never be embedded in the mobile app. The request body
contains Base64 audio (up to 20 MiB after decoding), its declared audio MIME
type, session metadata, and optional analysis context and structured
classification signals:

```json
{
  "audio_base64": "<base64-encoded audio>",
  "audio_mime_type": "audio/example",
  "session": {
    "id": "recorded-call-1",
    "created_at": "2026-11-07T10:00:00Z",
    "source": "recorded_audio",
    "status": "processing"
  },
  "context": {},
  "signals": []
}
```

The path ID must match `session.id`. The configured `Transcriber` and
`Analyzer` implementations are injected into `CallPipeline`; no provider
credentials or concrete adapters are included. Mode classification uses
structured signals and stays `Unknown` when the evidence is insufficient.
The transcriber advertises supported MIME types; a syntactically valid declared
type that it does not support is rejected before transcription. This is a
compatibility change for callers of the new audio-processing endpoint, which
must now include `audio_mime_type`; the existing Milestone 2 session
list/get/upsert/delete APIs are unchanged.

The MIME type is caller-supplied metadata, not proof that the bytes contain the
declared container or codec. Without a provider decoder, malformed encoded
audio cannot be reliably detected here, and audio duration remains
unvalidated until a decoder exists. Base64 syntax and the decoded byte limit
are still validated by the API.

## Provider configuration and mock validation

The `Transcriber`, `Analyzer`, and `Classifier` contracts are injected into
`CallPipeline`; the FastAPI application does not select or instantiate a
provider. API integration tests install an explicitly constructed pipeline in
`app.state.call_pipeline`. Phase 3 mock providers are deterministic test
fixtures only and are not application defaults. They accept only their
documented fixture data and do not infer speech or caller intent from arbitrary
audio bytes.

The mock STT fixture is a valid one-sample WAV file declared as `audio/wav`;
it maps to scripted placeholder segments, not recognized speech. The mock
analyzer accepts only those exact scripted segments. Its tone value is carried
as `extracted_details["tone"]`, since the current analysis and call-session
models do not expose a separate tone field.

When selecting real providers later, keep provider selection in an explicit
application bootstrap/factory that constructs implementations of these
contracts and injects them into `CallPipeline`. Read provider choice and
credentials from deployment configuration, fail startup clearly when required
configuration is absent, and never fall back silently to a mock. The pipeline
and its API should remain independent of provider-specific SDK response types.

## Real call-processing providers (optional, costs money)

`app/call_pipeline/providers/whisper_transcriber.py` (`WhisperTranscriber`)
and `app/call_pipeline/providers/llm_analyzer.py` (`LlmAnalyzer`) are real,
network-calling implementations of the `Transcriber`/`Analyzer` contracts,
distinct from the fixture-only mock providers described above. They are
**off by default**. Set `ECHOAGENT_ENABLE_CALL_PROCESSING=true` to let
`app/main.py` construct and inject a real `CallPipeline` into
`app.state.call_pipeline` at startup; leaving it unset (the default)
preserves today's behavior exactly, including the `503` response from
`process-audio` and any pipeline a test installs directly on `app.state`.

Every call processed this way makes real, billed API requests against your
own provider account. There is no bundled free tier or shared credential.

- **Transcription** (`WhisperTranscriber`) calls an OpenAI-compatible
  `/audio/transcriptions` endpoint (OpenAI's Whisper API, or OpenRouter's
  dedicated speech-to-text API) using the `openai` Python SDK, configured via
  `ECHOAGENT_TRANSCRIBE_API_KEY`, `ECHOAGENT_TRANSCRIBE_BASE_URL`, and
  `ECHOAGENT_TRANSCRIBE_MODEL` (default `whisper-1`). These are deliberately
  separate from `OPENROUTER_API_KEY`/`OPENROUTER_BASE_URL`: **many
  OpenRouter-style compatible proxies only implement chat completions and do
  not proxy audio transcription at all**, so reusing the chat key/URL by
  default would silently point at an endpoint that rejects every request. If
  left unset, they fall back to the `OPENROUTER_*` chat settings, which only
  works if that specific deployment also supports transcription. When the
  configured endpoint responds with a status that indicates transcription is
  unsupported (404/405/501) or is unreachable, `WhisperTranscriber` raises
  `CallProcessingConfigurationError` with an actionable message instead of a
  raw SDK error. It maps the API response onto `TranscriptSegment`s using the
  API's own per-segment timestamps when provided (`response_format:
  "verbose_json"`); when the provider returns no per-segment timing, it
  returns a single full-transcript segment using the API's reported audio
  duration rather than inventing fake timestamps.
- **Analysis** (`LlmAnalyzer`) reuses the existing `OPENROUTER_API_KEY` /
  `OPENROUTER_BASE_URL` / `MODEL_NAME` chat client (the same construction
  pattern as `app/services/chat_service.py`) and prompts it to return a
  single strict JSON object, which is parsed and validated with pydantic
  before being mapped onto the `AnalysisResult` shape
  (`summary`/`intent`/`urgency`/`extracted_details`). Malformed or
  unparsable model output raises `CallProcessingFailedError("analysis_failed")`
  — the same safe error code the pipeline already persists for analysis
  failures — instead of guessing at a result. Raw transcript text and raw
  model responses are never written to logs or exception messages.

## Processing lifecycle and retries

Processing state is stored separately from the legacy call-session shape. A
session moves through `Pending` to `Processing`, then to `Completed` or
`Failed`. The status is available from the authenticated
`GET /api/call-sessions/{session_id}/processing-status` endpoint. A validated
transcript is retained with `transcript_state: partial` while analysis runs; an
analysis failure leaves the session `Failed` with that partial transcript
clearly marked incomplete. Retrying the same session and same input starts a
new attempt; a lease token prevents an expired attempt from overwriting the
retry. A completed identical request replays its saved session. A concurrent
request or a request that reuses the session ID with different processing
input receives `409`.

New request fingerprints use the separate
`ECHOAGENT_PROCESSING_FINGERPRINT_KEY` and
`ECHOAGENT_PROCESSING_FINGERPRINT_KEY_ID` settings; the key must be supplied
through a secret manager, not a checked-in file. Authentication-token rotation
does not change new fingerprints. Existing database jobs are marked with a
legacy key ID and can be retried only while
`ECHOAGENT_LEGACY_PROCESSING_FINGERPRINT_KEY` is separately available. During
the one-time transition, provision the old fingerprint key through that
dedicated setting, rotate the authentication token independently, and retain
the legacy key until all jobs that depend on it have been deliberately
purged. Do not copy secret values into ordinary configuration files.

## Phase 5 security boundary

The current implementation intentionally does **not** enable multi-user
access. OIDC issuer/audience/scopes, a per-user principal and ownership-scoped
repository operations have not been selected or implemented. With the default
`ECHOAGENT_AUTH_MODE=disabled`, private routes fail closed. Only
`/api/call-sessions`, `/chat`, and `/generate-message` are intended to use the
explicit local single-user development profile; `/` remains public. Do not
deploy that profile to a shared or production server.

Retention policy is not yet enforced by application code. A 90-day period from
trusted server receipt time was selected for the future design. Existing
records do not have a trusted receipt timestamp; if they are explicitly mapped
to an owner, the approved policy is to start their retention clock at migration
time. Until then, they remain quarantined; do not infer their owner from the
first user to sign in.

SQLite currently stores transcripts and call-analysis JSON in plaintext.
Encryption implementation is deferred until the deployment OS/runtime,
encrypted-SQLite driver, key custody, backup/recovery, and key-rotation design
are approved. SQLCipher is the first whole-database option to evaluate, subject
to compatible builds, license review, and tested migration/restore procedures.
Do not place encryption or fingerprint keys in SQLite, source code, or ordinary
configuration files.

Application logging must not include request bodies, authorization headers,
audio, transcripts, or provider exception contents. The application cannot
configure proxy/access logs, tracing, crash reporting, host logs, network
egress, or TLS termination; deployments must redact request bodies and
authorization headers, enforce HTTPS, restrict egress, and protect backups.
Server-side hard deletion does not erase backups, exports, or Flutter's local
manual history.

## Request and model limits

The FastAPI application installs `RequestBodyLimitMiddleware` from
`app.request_limits`. Its ASGI interface accepts
`RequestBodyLimitMiddleware(app, max_body_bytes=...)`; the app configures it
with `MAX_REQUEST_BODY_BYTES` (32 MiB). The middleware rejects an oversized
`Content-Length` before reading the body and also counts actual ASGI request
body chunks, returning the same JSON `413` response if they exceed the limit.
This runs before FastAPI/Pydantic request parsing. It applies to all HTTP
request bodies; the 20 MiB decoded-audio validation remains in place. Protected
call-history routes are authenticated before body buffering. At most three
HTTP requests with a body are buffered concurrently per application worker;
excess requests receive a retryable `503`. The slot is held only while the body
is being read and is released before the application runs, so slow provider
calls never consume it. GET/HEAD/OPTIONS requests without a body (no
`Transfer-Encoding` and no non-zero `Content-Length`) bypass buffering and are
never rejected for capacity; any body delivered for them is discarded.

`POST /chat` and `POST /generate-message` also bound prompt size, returning the
sanitized `422` (submitted content is never echoed): chat `message` at most
4,000 characters; `contacts` at most 300 items of 200 characters; `memories` at
most 300 items, each with `contactId` <= 128, `contactName`/`preferredName`
<= 200, `relationship`/`language`/`tone`/`priority` <= 100, and `instructions`
<= 2,000 characters; device context `batteryStatus`/`currentDate`/`currentTime`
<= 100 and `mapsLink` <= 2,048 characters.

`CallSession` construction also enforces at most 10,000 transcript segments,
4 MiB of aggregate transcript UTF-8 text, and 8 MiB of serialized transcript
data; segment timestamps are constrained to non-negative SQLite signed
64-bit integers. `extracted_details` is limited to 1,000 values, 12 nesting
levels, and 256 KiB serialized. Classification evidence is limited to 50 items
of at most 1,000 characters each; existing per-field limits continue to apply
to the other analysis fields. For the process-audio endpoint, nested request
`context` is limited to 10,000 values, 32 nesting levels, and 1 MiB serialized.

Configure any reverse proxy or other ingress layer with a request-body limit
that permits the intended requests (up to the application's 32 MiB limit).
The application middleware enforces the limit at the ASGI boundary; ingress
configuration is separate and may reject requests earlier.
