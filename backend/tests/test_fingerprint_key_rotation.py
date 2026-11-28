import hashlib
import hmac
import json
import os
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from app.call_pipeline.models import CallSession, TranscriptSegment
from app.call_pipeline.persistence import (
    CallProcessingConflictError,
    LEGACY_PROCESSING_FINGERPRINT_KEY_ID,
    ProcessingFingerprintKeyUnavailableError,
    SQLiteCallSessionRepository,
)
from app.call_pipeline.processing import (
    CallProcessingConfigurationError,
    CallPipeline,
    _request_fingerprints,
)


class FingerprintTranscriber:
    supported_formats = frozenset({"audio/test"})

    def __init__(self):
        self.calls = 0

    def transcribe(self, audio: bytes, _audio_mime_type: str):
        self.calls += 1
        return [
            TranscriptSegment(
                id="segment-1",
                start_ms=0,
                end_ms=1000,
                text=audio.decode("utf-8"),
                speaker="caller",
                confidence=1,
            )
        ]


class FingerprintAnalyzer:
    def __init__(self):
        self.calls = 0

    def analyze(self, transcript, _context=None):
        self.calls += 1
        return SimpleNamespace(
            summary=transcript[0].text,
            intent="test",
            urgency="low",
            extracted_details=None,
            mode_classification=None,
        )


class FingerprintKeyRotationTests(unittest.TestCase):
    def setUp(self):
        self.repository = SQLiteCallSessionRepository(":memory:")
        self.transcriber = FingerprintTranscriber()
        self.analyzer = FingerprintAnalyzer()
        self.pipeline = CallPipeline(
            self.repository, self.transcriber, self.analyzer
        )

    def tearDown(self):
        self.repository.close()

    @staticmethod
    def session(session_id="fingerprint-call"):
        return CallSession(
            id=session_id,
            created_at=datetime(2026, 11, 7, tzinfo=timezone.utc),
            source="recorded_audio",
            status="pending",
        )

    def process(self, session=None, audio=b"caller audio"):
        return self.pipeline.process_audio(
            session or self.session(), audio, "audio/test"
        )

    def test_new_and_legacy_fingerprints_use_separate_schemes_and_ids(self):
        session = self.session()
        environment = {
            "ECHOAGENT_PROCESSING_FINGERPRINT_KEY": "current-secret",
            "ECHOAGENT_PROCESSING_FINGERPRINT_KEY_ID": "current-1",
            "ECHOAGENT_LEGACY_PROCESSING_FINGERPRINT_KEY": "retained-legacy-secret",
        }
        with patch.dict(os.environ, environment, clear=True):
            fingerprints, active_key_id = _request_fingerprints(
                session, b"caller audio", "audio/test", None, ()
            )

        canonical_input = _canonical_input(session, b"caller audio")
        legacy_derived_key = hmac.new(
            b"retained-legacy-secret",
            b"echoagent-call-processing-fingerprint:v1",
            hashlib.sha256,
        ).digest()
        expected_legacy = hmac.new(
            legacy_derived_key, canonical_input, hashlib.sha256
        ).hexdigest()
        current_derived_key = hmac.new(
            b"current-secret",
            b"echoagent-processing-fingerprint:v2\x00current-1",
            hashlib.sha256,
        ).digest()
        expected_current = hmac.new(
            current_derived_key, canonical_input, hashlib.sha256
        ).hexdigest()

        self.assertEqual(active_key_id, "current-1")
        self.assertEqual(fingerprints[LEGACY_PROCESSING_FINGERPRINT_KEY_ID], expected_legacy)
        self.assertEqual(fingerprints["current-1"], expected_current)
        self.assertNotEqual(expected_legacy, expected_current)

        claim = self.repository.claim_processing(
            session, fingerprints, active_key_id=active_key_id
        )
        with self.repository._connection() as connection:
            row = connection.execute(
                """
                SELECT fingerprint, fingerprint_key_id
                FROM call_processing_jobs WHERE session_id = ?
                """,
                (session.id,),
            ).fetchone()
        self.assertEqual(row["fingerprint"], expected_current)
        self.assertEqual(row["fingerprint_key_id"], "current-1")
        self.repository.fail_processing(session.id, claim.lease_token, "processing_failed")

        legacy_session = self.session("legacy-call")
        with patch.dict(os.environ, environment, clear=True):
            legacy_fingerprints, _ = _request_fingerprints(
                legacy_session, b"caller audio", "audio/test", None, ()
            )
        legacy_claim = self.repository.claim_processing(
            legacy_session,
            legacy_fingerprints[LEGACY_PROCESSING_FINGERPRINT_KEY_ID],
        )
        self.assertEqual(
            self.repository.get_processing_status(legacy_session.id).state,
            "Processing",
        )
        self.repository.fail_processing(
            legacy_session.id, legacy_claim.lease_token, "processing_failed"
        )

    def test_authentication_token_rotation_does_not_change_fingerprints(self):
        fingerprint_environment = {
            "ECHOAGENT_PROCESSING_FINGERPRINT_KEY": "stable-processing-secret",
            "ECHOAGENT_PROCESSING_FINGERPRINT_KEY_ID": "stable-1",
        }
        with patch.dict(
            os.environ,
            {**fingerprint_environment, "ECHOAGENT_CALL_HISTORY_TOKEN": "token-a"},
            clear=True,
        ):
            first = self.process()
        with patch.dict(
            os.environ,
            {**fingerprint_environment, "ECHOAGENT_CALL_HISTORY_TOKEN": "token-b"},
            clear=True,
        ):
            replay = self.process()

        self.assertEqual(first, replay)
        self.assertEqual(self.transcriber.calls, 1)
        self.assertEqual(self.analyzer.calls, 1)

    def test_authentication_token_is_not_a_fingerprint_key_fallback(self):
        with patch.dict(
            os.environ,
            {"ECHOAGENT_CALL_HISTORY_TOKEN": "authentication-only-secret"},
            clear=True,
        ):
            with self.assertRaises(CallProcessingConfigurationError):
                self.process()

        self.assertEqual(self.transcriber.calls, 0)
        self.assertEqual(self.analyzer.calls, 0)

    def test_current_key_rotation_replays_with_configured_previous_key(self):
        first_environment = {
            "ECHOAGENT_PROCESSING_FINGERPRINT_KEY": "old-current-secret",
            "ECHOAGENT_PROCESSING_FINGERPRINT_KEY_ID": "key-old",
        }
        with patch.dict(os.environ, first_environment, clear=True):
            first = self.process()

        rotated_environment = {
            "ECHOAGENT_PROCESSING_FINGERPRINT_KEY": "new-current-secret",
            "ECHOAGENT_PROCESSING_FINGERPRINT_KEY_ID": "key-new",
            "ECHOAGENT_PROCESSING_FINGERPRINT_PREVIOUS_KEY": "old-current-secret",
            "ECHOAGENT_PROCESSING_FINGERPRINT_PREVIOUS_KEY_ID": "key-old",
        }
        with patch.dict(os.environ, rotated_environment, clear=True):
            replay = self.process()

        self.assertEqual(first, replay)
        self.assertEqual(self.transcriber.calls, 1)
        self.assertEqual(self.analyzer.calls, 1)
        with self.repository._connection() as connection:
            row = connection.execute(
                "SELECT fingerprint_key_id FROM call_processing_jobs WHERE session_id = ?",
                ("fingerprint-call",),
            ).fetchone()
        self.assertEqual(row["fingerprint_key_id"], "key-old")

    def test_explicit_legacy_key_replays_only_legacy_id_rows(self):
        session = self.session("legacy-replay")
        transition_environment = {
            "ECHOAGENT_PROCESSING_FINGERPRINT_KEY": "current-secret",
            "ECHOAGENT_PROCESSING_FINGERPRINT_KEY_ID": "current-1",
            "ECHOAGENT_LEGACY_PROCESSING_FINGERPRINT_KEY": "retained-legacy-secret",
        }
        with patch.dict(os.environ, transition_environment, clear=True):
            fingerprints, _ = _request_fingerprints(
                session, b"caller audio", "audio/test", None, ()
            )
        legacy_claim = self.repository.claim_processing(
            session,
            fingerprints[LEGACY_PROCESSING_FINGERPRINT_KEY_ID],
        )
        completed_session = CallSession.model_validate(
            {
                **session.model_dump(mode="json"),
                "status": "completed",
                "summary": "legacy result",
            }
        )
        saved = self.repository.complete_processing(
            completed_session, legacy_claim.lease_token
        )

        with patch.dict(os.environ, transition_environment, clear=True):
            replay = self.process(session)

        self.assertEqual(replay, saved)
        self.assertEqual(self.transcriber.calls, 0)
        self.assertEqual(self.analyzer.calls, 0)
        with self.repository._connection() as connection:
            row = connection.execute(
                "SELECT fingerprint_key_id FROM call_processing_jobs WHERE session_id = ?",
                (session.id,),
            ).fetchone()
        self.assertEqual(
            row["fingerprint_key_id"], LEGACY_PROCESSING_FINGERPRINT_KEY_ID
        )

    def test_different_payload_conflicts_even_when_previous_key_is_available(self):
        with patch.dict(
            os.environ,
            {
                "ECHOAGENT_PROCESSING_FINGERPRINT_KEY": "secret-a",
                "ECHOAGENT_PROCESSING_FINGERPRINT_KEY_ID": "key-a",
                "ECHOAGENT_PROCESSING_FINGERPRINT_PREVIOUS_KEY": "secret-b",
                "ECHOAGENT_PROCESSING_FINGERPRINT_PREVIOUS_KEY_ID": "key-b",
            },
            clear=True,
        ):
            self.process(audio=b"original")
            with self.assertRaises(CallProcessingConflictError):
                self.process(audio=b"modified")

        self.assertEqual(self.transcriber.calls, 1)
        self.assertEqual(self.analyzer.calls, 1)

    def test_missing_or_unknown_legacy_key_id_fails_closed(self):
        legacy_session = self.session("legacy-row")
        legacy_claim = self.repository.claim_processing(
            legacy_session, "legacy-digest"
        )
        self.repository.fail_processing(
            legacy_session.id, legacy_claim.lease_token, "processing_failed"
        )
        fingerprints = {"active-1": "active-digest"}
        with self.assertRaises(ProcessingFingerprintKeyUnavailableError):
            self.repository.claim_processing(
                legacy_session, fingerprints, active_key_id="active-1"
            )

        with self.repository._connection() as connection:
            connection.execute(
                """
                UPDATE call_processing_jobs SET fingerprint_key_id = ?
                WHERE session_id = ?
                """,
                ("unknown-key-id", legacy_session.id),
            )
        with self.assertRaises(ProcessingFingerprintKeyUnavailableError):
            self.repository.claim_processing(
                legacy_session,
                {
                    "active-1": "active-digest",
                    LEGACY_PROCESSING_FINGERPRINT_KEY_ID: "legacy-digest",
                },
                active_key_id="active-1",
            )

    def test_legacy_job_without_legacy_secret_fails_before_processing(self):
        session = self.session("legacy-without-key")
        claim = self.repository.claim_processing(session, "persisted-legacy-digest")
        self.repository.fail_processing(
            session.id, claim.lease_token, "processing_failed"
        )
        with patch.dict(
            os.environ,
            {
                "ECHOAGENT_PROCESSING_FINGERPRINT_KEY": "active-secret",
                "ECHOAGENT_PROCESSING_FINGERPRINT_KEY_ID": "active-1",
            },
            clear=True,
        ):
            with self.assertRaises(CallProcessingConfigurationError):
                self.process(session)

        self.assertEqual(self.transcriber.calls, 0)
        self.assertEqual(self.analyzer.calls, 0)

    def test_additive_migration_marks_existing_jobs_as_legacy(self):
        session = self.session("pre-migration")
        self.repository.upsert(session)
        with self.repository._connection() as connection:
            connection.execute(
                "ALTER TABLE call_processing_jobs DROP COLUMN fingerprint_key_id"
            )
            connection.execute(
                """
                INSERT INTO call_processing_jobs
                    (session_id, fingerprint, state, attempt, lease_token,
                     lease_expires_at, transcript_state, error_code, updated_at)
                VALUES (?, ?, 'Failed', 1, NULL, NULL, 'failed', NULL, ?)
                """,
                (session.id, "old-digest", "2026-11-07T00:00:00+00:00"),
            )

        self.repository._initialize()
        with self.repository._connection() as connection:
            row = connection.execute(
                """
                SELECT fingerprint, fingerprint_key_id
                FROM call_processing_jobs WHERE session_id = ?
                """,
                (session.id,),
            ).fetchone()

        self.assertEqual(row["fingerprint"], "old-digest")
        self.assertEqual(
            row["fingerprint_key_id"], LEGACY_PROCESSING_FINGERPRINT_KEY_ID
        )


def _canonical_input(session: CallSession, audio: bytes) -> bytes:
    metadata = {
        "id": session.id,
        "created_at": session.created_at.isoformat(timespec="microseconds"),
        "source": session.source.value,
        "source_external_confirmed": session.source_external_confirmed,
        "caller_name": session.caller_name,
        "phone_number": session.phone_number,
    }
    return json.dumps(
        {
            "audio_sha256": hashlib.sha256(audio).hexdigest(),
            "audio_mime_type": "audio/test",
            "context": None,
            "signals": [],
            "session": metadata,
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
