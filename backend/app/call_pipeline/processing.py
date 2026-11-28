import hashlib
import hmac
import json
import logging
import os
from collections.abc import Iterable, Sequence
from threading import Event, Thread

from app.call_pipeline.classifier import StructuredSignalClassifier
from app.call_pipeline.contracts import Analyzer, Classifier, Transcriber
from app.call_pipeline.models import (
    CallSession,
    ModeClassification,
    StructuredSignal,
    TranscriptSegment,
)
from app.call_pipeline.persistence import (
    CallProcessingLeaseLostError,
    DEFAULT_PROCESSING_LEASE_SECONDS,
    LEGACY_PROCESSING_FINGERPRINT_KEY_ID,
    ProcessingFingerprintKeyUnavailableError,
    SQLiteCallSessionRepository,
)
from app.request_limits import (
    MAX_TRANSCRIPT_SEGMENTS,
    MAX_TRANSCRIPT_SERIALIZED_BYTES,
    MAX_TRANSCRIPT_TEXT_BYTES,
)


MAX_AUDIO_BYTES = 20 * 1024 * 1024
MAX_STRUCTURED_SIGNALS = StructuredSignalClassifier.maximum_signals
DEFAULT_PROCESSING_FINGERPRINT_KEY_ID = "processing-v1"
logger = logging.getLogger(__name__)


class UnsupportedAudioFormatError(ValueError):
    """Raised when the injected transcriber does not advertise an audio format."""


class CallProcessingFailedError(Exception):
    """Raised after a safe failure code has been persisted for a processing attempt."""

    def __init__(self, error_code: str):
        self.error_code = error_code
        super().__init__(error_code)


class CallProcessingConfigurationError(Exception):
    """Raised when a stable key for request fingerprinting is not configured."""


class _TranscriptIterationError(Exception):
    """Marks a failure raised while consuming the transcriber output iterator."""


class _LeaseHeartbeat:
    def __init__(
        self,
        repository: SQLiteCallSessionRepository,
        session_id: str,
        lease_token: str,
    ):
        self._repository = repository
        self._session_id = session_id
        self._lease_token = lease_token
        self._stop_event = Event()
        self._lease_lost = Event()
        self._thread = Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self._thread.join()

    def assert_active(self) -> None:
        if self._lease_lost.is_set():
            raise CallProcessingLeaseLostError("Processing lease is no longer active.")

    def _run(self) -> None:
        interval = DEFAULT_PROCESSING_LEASE_SECONDS / 3
        while not self._stop_event.wait(interval):
            try:
                renewed = self._repository.renew_processing_lease(
                    self._session_id,
                    self._lease_token,
                    DEFAULT_PROCESSING_LEASE_SECONDS,
                )
            except Exception:
                logger.warning("Call-processing lease renewal failed.")
                self._lease_lost.set()
                return
            if not renewed:
                self._lease_lost.set()
                return


class CallPipeline:
    """Run injected transcription and analysis over explicitly supplied audio."""

    def __init__(
        self,
        repository: SQLiteCallSessionRepository,
        transcriber: Transcriber,
        analyzer: Analyzer,
        classifier: Classifier | None = None,
    ):
        self._repository = repository
        self._transcriber = transcriber
        self._analyzer = analyzer
        self._classifier = classifier or StructuredSignalClassifier()

    def process_audio(
        self,
        session: CallSession,
        audio: bytes,
        audio_mime_type: str,
        context: dict[str, object] | None = None,
        signals: Sequence[StructuredSignal] = (),
    ) -> CallSession:
        """Process caller-provided audio; this method does not capture audio."""
        if not audio:
            raise ValueError("audio must not be empty")
        if len(audio) > MAX_AUDIO_BYTES:
            raise ValueError(f"audio must not exceed {MAX_AUDIO_BYTES} bytes")
        if len(signals) > MAX_STRUCTURED_SIGNALS:
            raise ValueError(
                "Too many structured signals: "
                f"maximum is {MAX_STRUCTURED_SIGNALS}; received {len(signals)}."
            )
        supported_formats = {
            supported_format.lower()
            for supported_format in self._transcriber.supported_formats
        }
        if audio_mime_type.lower() not in supported_formats:
            raise UnsupportedAudioFormatError("Audio format is not supported.")

        fingerprints, active_key_id = _request_fingerprints(
            session, audio, audio_mime_type, context, signals
        )
        try:
            claim = self._repository.claim_processing(
                session,
                fingerprints,
                DEFAULT_PROCESSING_LEASE_SECONDS,
                active_key_id=active_key_id,
            )
        except ProcessingFingerprintKeyUnavailableError:
            raise CallProcessingConfigurationError(
                "Call processing fingerprint key is unavailable."
            ) from None
        if claim.state == "Completed":
            if claim.session is None or claim.session.id != session.id:
                raise RuntimeError("Completed call session could not be read.")
            return claim.session
        if claim.lease_token is None:
            raise RuntimeError("Processing lease was not issued.")

        stage = "transcription"
        heartbeat = _LeaseHeartbeat(
            self._repository, session.id, claim.lease_token
        )
        heartbeat.start()
        try:
            stage = "transcription"
            transcriber_output = self._transcriber.transcribe(
                audio, audio_mime_type
            )
            stage = "transcript_validation"
            try:
                transcript = _consume_transcript(transcriber_output)
            except _TranscriptIterationError:
                stage = "transcription"
                raise
            heartbeat.assert_active()
            partial_session = CallSession.model_validate(
                {
                    **session.model_dump(mode="json"),
                    "status": "processing",
                    "transcript_segments": [
                        segment.model_dump(mode="json") for segment in transcript
                    ],
                    "summary": None,
                    "intent": None,
                    "urgency": None,
                    "extracted_details": None,
                    "mode_classification": None,
                }
            )
            self._repository.persist_partial_transcript(
                session.id, claim.lease_token, partial_session.transcript_segments
            )

            stage = "analysis"
            analysis = self._analyzer.analyze(transcript, context)
            heartbeat.assert_active()
            stage = "classification"
            classification: ModeClassification = self._classifier.classify(signals)

            stage = "result_validation"
            heartbeat.assert_active()
            processed_session = CallSession.model_validate(
                {
                    **partial_session.model_dump(mode="json"),
                    "status": "completed",
                    "summary": analysis.summary,
                    "intent": analysis.intent,
                    "urgency": analysis.urgency,
                    "extracted_details": analysis.extracted_details,
                    "mode_classification": classification,
                }
            )
            return self._repository.complete_processing(
                processed_session, claim.lease_token
            )
        except CallProcessingLeaseLostError:
            raise
        except Exception:
            error_code = _safe_error_code(stage)
            self._repository.fail_processing(
                session.id, claim.lease_token, error_code
            )
            raise CallProcessingFailedError(error_code) from None
        finally:
            heartbeat.stop()


def _consume_transcript(
    segments: Iterable[TranscriptSegment],
) -> list[TranscriptSegment]:
    validated: list[TranscriptSegment] = []
    seen_ids: set[str] = set()
    text_bytes = 0
    serialized_bytes = 2
    iterator = iter(segments)
    index = 0
    while True:
        try:
            raw_segment = next(iterator)
        except StopIteration:
            break
        except Exception:
            raise _TranscriptIterationError() from None
        if index >= MAX_TRANSCRIPT_SEGMENTS:
            raise ValueError(
                f"Transcript must not contain more than {MAX_TRANSCRIPT_SEGMENTS} segments."
            )
        index += 1
        segment = TranscriptSegment.model_validate(raw_segment)
        if segment.id in seen_ids:
            raise ValueError("Transcript segment IDs must be unique per session.")
        seen_ids.add(segment.id)

        text_bytes += len(segment.text.encode("utf-8"))
        if text_bytes > MAX_TRANSCRIPT_TEXT_BYTES:
            raise ValueError(
                "Transcript text exceeds the aggregate UTF-8 byte limit."
            )
        serialized_segment = json.dumps(
            segment.model_dump(mode="json"),
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        serialized_bytes += len(serialized_segment)
        if validated:
            serialized_bytes += 1
        if serialized_bytes > MAX_TRANSCRIPT_SERIALIZED_BYTES:
            raise ValueError("Serialized transcript exceeds the byte limit.")
        validated.append(segment)
    return validated


def _request_fingerprints(
    session: CallSession,
    audio: bytes,
    audio_mime_type: str,
    context: dict[str, object] | None,
    signals: Sequence[StructuredSignal],
) -> tuple[dict[str, str], str]:
    active_key = os.environ.get("ECHOAGENT_PROCESSING_FINGERPRINT_KEY")
    if not active_key:
        raise CallProcessingConfigurationError(
            "Call processing fingerprint key is unavailable."
        )
    active_key_id = (
        os.environ.get("ECHOAGENT_PROCESSING_FINGERPRINT_KEY_ID")
        or DEFAULT_PROCESSING_FINGERPRINT_KEY_ID
    )
    if active_key_id == LEGACY_PROCESSING_FINGERPRINT_KEY_ID:
        raise CallProcessingConfigurationError(
            "Call processing fingerprint key ID is invalid."
        )

    previous_key = os.environ.get("ECHOAGENT_PROCESSING_FINGERPRINT_PREVIOUS_KEY")
    previous_key_id = os.environ.get(
        "ECHOAGENT_PROCESSING_FINGERPRINT_PREVIOUS_KEY_ID"
    )
    if bool(previous_key) != bool(previous_key_id):
        raise CallProcessingConfigurationError(
            "Previous call processing fingerprint key configuration is incomplete."
        )
    if previous_key_id and previous_key_id in {
        active_key_id,
        LEGACY_PROCESSING_FINGERPRINT_KEY_ID,
    }:
        raise CallProcessingConfigurationError(
            "Call processing fingerprint key IDs must be unique."
        )

    metadata = {
        "id": session.id,
        "created_at": session.created_at.isoformat(timespec="microseconds"),
        "source": session.source.value,
        "source_external_confirmed": session.source_external_confirmed,
        "caller_name": session.caller_name,
        "phone_number": session.phone_number,
    }
    canonical_input = json.dumps(
        {
            "audio_sha256": hashlib.sha256(audio).hexdigest(),
            "audio_mime_type": audio_mime_type.strip().lower(),
            "context": context,
            "signals": [signal.model_dump(mode="json") for signal in signals],
            "session": metadata,
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")

    fingerprints = {
        active_key_id: _domain_separated_fingerprint(
            active_key, active_key_id, canonical_input
        )
    }
    if previous_key and previous_key_id:
        fingerprints[previous_key_id] = _domain_separated_fingerprint(
            previous_key, previous_key_id, canonical_input
        )

    legacy_key = os.environ.get("ECHOAGENT_LEGACY_PROCESSING_FINGERPRINT_KEY")
    if legacy_key:
        legacy_derived_key = hmac.new(
            legacy_key.encode("utf-8"),
            b"echoagent-call-processing-fingerprint:v1",
            hashlib.sha256,
        ).digest()
        fingerprints[LEGACY_PROCESSING_FINGERPRINT_KEY_ID] = hmac.new(
            legacy_derived_key, canonical_input, hashlib.sha256
        ).hexdigest()
    return fingerprints, active_key_id


def _domain_separated_fingerprint(
    configured_key: str, key_id: str, canonical_input: bytes
) -> str:
    derivation_domain = (
        b"echoagent-processing-fingerprint:v2\x00" + key_id.encode("utf-8")
    )
    key = hmac.new(
        configured_key.encode("utf-8"), derivation_domain, hashlib.sha256
    ).digest()
    return hmac.new(key, canonical_input, hashlib.sha256).hexdigest()


def _safe_error_code(stage: str) -> str:
    return {
        "transcription": "transcription_failed",
        "transcript_validation": "transcript_invalid",
        "analysis": "analysis_failed",
        "classification": "classification_failed",
        "result_validation": "result_invalid",
    }.get(stage, "processing_failed")
