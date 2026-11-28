import json
import os
import sqlite3
import uuid
from collections import defaultdict
from collections.abc import Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from time import time
from typing import Iterator

from app.call_pipeline.models import CallSession, TranscriptSegment


DEFAULT_DATABASE_PATH = Path(__file__).resolve().parents[2] / "call_history.sqlite3"
DEFAULT_PROCESSING_LEASE_SECONDS = 300
LEGACY_PROCESSING_FINGERPRINT_KEY_ID = "legacy"
SAFE_PROCESSING_ERROR_CODES = frozenset(
    {
        "transcription_failed",
        "transcript_invalid",
        "analysis_failed",
        "classification_failed",
        "result_invalid",
        "processing_failed",
    }
)


class CallProcessingConflictError(Exception):
    """Raised when a session key is already active or belongs to other input."""


class CallProcessingLeaseLostError(Exception):
    """Raised when a worker no longer owns the processing lease."""


class ProcessingFingerprintKeyUnavailableError(Exception):
    """Raised when the key for a persisted processing fingerprint is unavailable."""


@dataclass(frozen=True)
class ProcessingClaim:
    state: str
    lease_token: str | None
    session: CallSession | None = None


@dataclass(frozen=True)
class ProcessingJobStatus:
    session_id: str
    state: str
    transcript_state: str
    attempt: int
    error_code: str | None


class SQLiteCallSessionRepository:
    """Small SQLite repository with a path injectable for tests and deployments."""

    def __init__(self, database_path: str | Path):
        self._memory_uri = None
        self._keeper_connection = None
        if str(database_path) == ":memory:":
            self._memory_uri = (
                f"file:echoagent_call_history_{uuid.uuid4().hex}"
                "?mode=memory&cache=shared"
            )
            self.database_path = self._memory_uri
            self._keeper_connection = self._connect()
        else:
            self.database_path = str(database_path)
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @classmethod
    def from_environment(cls) -> "SQLiteCallSessionRepository":
        path = os.environ.get("ECHOAGENT_CALL_HISTORY_DB_PATH")
        return cls(path or DEFAULT_DATABASE_PATH)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.database_path,
            timeout=10,
            uri=self._memory_uri is not None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def close(self) -> None:
        """Release the anchor connection keeping an in-memory database alive."""
        if self._keeper_connection is not None:
            self._keeper_connection.close()
            self._keeper_connection = None

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = self._connect()
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connection() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS call_sessions (
                    id TEXT PRIMARY KEY NOT NULL,
                    created_at TEXT NOT NULL,
                    source TEXT NOT NULL CHECK (
                        source IN ('recorded_audio', 'in_app_microphone', 'bluetooth_hfp')
                    ),
                    status TEXT NOT NULL,
                    payload TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS call_sessions_created_at_idx
                    ON call_sessions(created_at DESC, id);
                CREATE TABLE IF NOT EXISTS call_transcript_segments (
                    session_id TEXT NOT NULL REFERENCES call_sessions(id) ON DELETE CASCADE,
                    id TEXT NOT NULL,
                    start_ms INTEGER NOT NULL CHECK (start_ms >= 0),
                    payload TEXT NOT NULL,
                    PRIMARY KEY (session_id, id)
                );
                CREATE INDEX IF NOT EXISTS call_transcript_order_idx
                    ON call_transcript_segments(session_id, start_ms, id);
                CREATE TABLE IF NOT EXISTS call_processing_jobs (
                    session_id TEXT PRIMARY KEY NOT NULL
                        REFERENCES call_sessions(id) ON DELETE CASCADE,
                    fingerprint TEXT NOT NULL,
                    fingerprint_key_id TEXT NOT NULL DEFAULT 'legacy',
                    state TEXT NOT NULL CHECK (
                        state IN ('Pending', 'Processing', 'Completed', 'Failed')
                    ),
                    attempt INTEGER NOT NULL CHECK (attempt >= 0),
                    lease_token TEXT,
                    lease_expires_at REAL,
                    transcript_state TEXT NOT NULL CHECK (
                        transcript_state IN ('pending', 'partial', 'completed', 'failed')
                    ),
                    error_code TEXT,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS call_processing_jobs_lease_idx
                    ON call_processing_jobs(state, lease_expires_at);
                """
            )
            columns = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(call_processing_jobs)"
                ).fetchall()
            }
            if "fingerprint_key_id" not in columns:
                connection.execute(
                    """
                    ALTER TABLE call_processing_jobs
                    ADD COLUMN fingerprint_key_id TEXT NOT NULL DEFAULT 'legacy'
                    """
                )

    @staticmethod
    def _write_session(connection: sqlite3.Connection, session: CallSession) -> None:
        session_payload = session.model_dump(mode="json", exclude={"transcript_segments"})
        connection.execute(
            """
            INSERT INTO call_sessions (id, created_at, source, status, payload)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                created_at = excluded.created_at,
                source = excluded.source,
                status = excluded.status,
                payload = excluded.payload
            """,
            (
                session.id,
                session.created_at.astimezone(timezone.utc).isoformat(
                    timespec="microseconds"
                ),
                session.source.value,
                session.status,
                json.dumps(session_payload, ensure_ascii=False),
            ),
        )
        connection.execute(
            "DELETE FROM call_transcript_segments WHERE session_id = ?",
            (session.id,),
        )
        for segment in session.transcript_segments:
            segment_payload = segment.model_dump(mode="json")
            connection.execute(
                """
                INSERT INTO call_transcript_segments
                    (session_id, id, start_ms, payload)
                VALUES (?, ?, ?, ?)
                """,
                (
                    session.id,
                    segment.id,
                    segment.start_ms,
                    json.dumps(segment_payload, ensure_ascii=False),
                ),
            )

    @staticmethod
    def _read_session(
        connection: sqlite3.Connection, session_id: str
    ) -> CallSession | None:
        row = connection.execute(
            "SELECT payload FROM call_sessions WHERE id = ?", (session_id,)
        ).fetchone()
        if row is None:
            return None
        segments = connection.execute(
            """
            SELECT payload FROM call_transcript_segments
            WHERE session_id = ? ORDER BY start_ms, id
            """,
            (session_id,),
        ).fetchall()
        payload = json.loads(row["payload"])
        payload["transcript_segments"] = [
            json.loads(segment["payload"]) for segment in segments
        ]
        return CallSession.model_validate(payload)

    def upsert(self, session: CallSession) -> CallSession:
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            completed_job = connection.execute(
                """
                SELECT 1
                FROM call_processing_jobs
                WHERE session_id = ? AND state = 'Completed'
                """,
                (session.id,),
            ).fetchone()
            if completed_job is None:
                self._write_session(connection, session)
            saved = self._read_session(connection, session.id)
            if saved is None:
                raise RuntimeError("Persisted call session could not be read.")
            return saved

    def get(self, session_id: str) -> CallSession | None:
        with self._connection() as connection:
            return self._read_session(connection, session_id)

    def claim_processing(
        self,
        session: CallSession,
        fingerprints: str | Mapping[str, str],
        lease_seconds: float = DEFAULT_PROCESSING_LEASE_SECONDS,
        *,
        active_key_id: str | None = None,
    ) -> ProcessingClaim:
        if lease_seconds <= 0:
            raise ValueError("lease_seconds must be positive")
        if isinstance(fingerprints, str):
            fingerprints = {LEGACY_PROCESSING_FINGERPRINT_KEY_ID: fingerprints}
            active_key_id = LEGACY_PROCESSING_FINGERPRINT_KEY_ID
        if (
            not fingerprints
            or any(not key_id or not digest for key_id, digest in fingerprints.items())
        ):
            raise ValueError("fingerprints must map non-empty key IDs to digests")
        if active_key_id is None or active_key_id not in fingerprints:
            raise ValueError("active_key_id must identify a supplied fingerprint")
        now = time()
        token = uuid.uuid4().hex
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM call_processing_jobs WHERE session_id = ?",
                (session.id,),
            ).fetchone()
            if row is not None:
                stored_key_id = row["fingerprint_key_id"]
                candidate = fingerprints.get(stored_key_id)
                if candidate is None:
                    raise ProcessingFingerprintKeyUnavailableError(
                        "A processing fingerprint key is unavailable."
                    )
                if row["fingerprint"] != candidate:
                    raise CallProcessingConflictError(
                        "Session ID is already associated with different input."
                    )
            if row is not None and row["state"] == "Completed":
                return ProcessingClaim(
                    state="Completed",
                    lease_token=None,
                    session=self._read_session(connection, session.id),
                )
            if (
                row is not None
                and row["state"] == "Processing"
                and row["lease_expires_at"] is not None
                and row["lease_expires_at"] > now
            ):
                raise CallProcessingConflictError(
                    "Session ID is already being processed."
                )

            processing_session = CallSession.model_validate(
                {
                    **session.model_dump(mode="json"),
                    "status": "processing",
                    "transcript_segments": [],
                    "summary": None,
                    "intent": None,
                    "urgency": None,
                    "extracted_details": None,
                    "mode_classification": None,
                }
            )
            self._write_session(connection, processing_session)

            if row is None:
                connection.execute(
                    """
                    INSERT INTO call_processing_jobs
                        (session_id, fingerprint, fingerprint_key_id, state,
                         attempt, lease_token, lease_expires_at, transcript_state,
                         error_code, updated_at)
                    VALUES (?, ?, ?, 'Pending', 0, NULL, NULL, 'pending', NULL, ?)
                    """,
                    (
                        session.id,
                        fingerprints[active_key_id],
                        active_key_id,
                        _utc_now(),
                    ),
                )
                attempt = 1
            else:
                attempt = row["attempt"] + 1
            connection.execute(
                """
                UPDATE call_processing_jobs
                SET state = 'Processing', attempt = ?,
                    lease_token = ?, lease_expires_at = ?,
                    transcript_state = 'pending', error_code = NULL, updated_at = ?
                WHERE session_id = ?
                """,
                (
                    attempt,
                    token,
                    now + lease_seconds,
                    _utc_now(),
                    session.id,
                ),
            )
        return ProcessingClaim(state="Processing", lease_token=token)

    def renew_processing_lease(
        self,
        session_id: str,
        lease_token: str,
        lease_seconds: float = DEFAULT_PROCESSING_LEASE_SECONDS,
    ) -> bool:
        if lease_seconds <= 0:
            raise ValueError("lease_seconds must be positive")
        now = time()
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.execute(
                """
                UPDATE call_processing_jobs
                SET lease_expires_at = ?, updated_at = ?
                WHERE session_id = ? AND state = 'Processing'
                    AND lease_token = ? AND lease_expires_at > ?
                """,
                (
                    now + lease_seconds,
                    _utc_now(),
                    session_id,
                    lease_token,
                    now,
                ),
            )
            return cursor.rowcount == 1

    @staticmethod
    def _require_active_claim(
        connection: sqlite3.Connection, session_id: str, lease_token: str
    ) -> sqlite3.Row:
        row = connection.execute(
            "SELECT * FROM call_processing_jobs WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        if (
            row is None
            or row["state"] != "Processing"
            or row["lease_token"] != lease_token
            or row["lease_expires_at"] is None
            or row["lease_expires_at"] <= time()
        ):
            raise CallProcessingLeaseLostError("Processing lease is no longer active.")
        return row

    def persist_partial_transcript(
        self,
        session_id: str,
        lease_token: str,
        segments: list[TranscriptSegment],
    ) -> None:
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._require_active_claim(connection, session_id, lease_token)
            current = self._read_session(connection, session_id)
            if current is None:
                raise CallProcessingLeaseLostError(
                    "Processing session is no longer available."
                )
            updated = CallSession.model_validate(
                {
                    **current.model_dump(mode="json"),
                    "status": "processing",
                    "transcript_segments": [
                        segment.model_dump(mode="json") for segment in segments
                    ],
                }
            )
            self._write_session(connection, updated)
            connection.execute(
                """
                UPDATE call_processing_jobs
                SET transcript_state = 'partial', updated_at = ?
                WHERE session_id = ? AND lease_token = ? AND state = 'Processing'
                """,
                (_utc_now(), session_id, lease_token),
            )

    def complete_processing(
        self, session: CallSession, lease_token: str
    ) -> CallSession:
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._require_active_claim(connection, session.id, lease_token)
            self._write_session(connection, session)
            connection.execute(
                """
                UPDATE call_processing_jobs
                SET state = 'Completed', transcript_state = 'completed',
                    lease_token = NULL, lease_expires_at = NULL,
                    error_code = NULL, updated_at = ?
                WHERE session_id = ? AND lease_token = ? AND state = 'Processing'
                """,
                (_utc_now(), session.id, lease_token),
            )
            saved = self._read_session(connection, session.id)
            if saved is None:
                raise RuntimeError("Persisted call session could not be read.")
            return saved

    def fail_processing(
        self, session_id: str, lease_token: str, error_code: str
    ) -> None:
        if error_code not in SAFE_PROCESSING_ERROR_CODES:
            raise ValueError("error_code must be an approved safe code")
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._require_active_claim(connection, session_id, lease_token)
            current = self._read_session(connection, session_id)
            if current is None:
                raise CallProcessingLeaseLostError(
                    "Processing session is no longer available."
                )
            failed_session = CallSession.model_validate(
                {**current.model_dump(mode="json"), "status": "failed"}
            )
            self._write_session(connection, failed_session)
            connection.execute(
                """
                UPDATE call_processing_jobs
                SET state = 'Failed',
                    transcript_state = CASE
                        WHEN transcript_state = 'partial' THEN 'partial'
                        ELSE 'failed'
                    END,
                    lease_token = NULL, lease_expires_at = NULL,
                    error_code = ?, updated_at = ?
                WHERE session_id = ? AND lease_token = ? AND state = 'Processing'
                """,
                (error_code, _utc_now(), session_id, lease_token),
            )

    def get_processing_status(self, session_id: str) -> ProcessingJobStatus | None:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT session_id, state, transcript_state, attempt, error_code
                FROM call_processing_jobs WHERE session_id = ?
                """,
                (session_id,),
            ).fetchone()
        if row is None:
            return None
        return ProcessingJobStatus(
            session_id=row["session_id"],
            state=row["state"],
            transcript_state=row["transcript_state"],
            attempt=row["attempt"],
            error_code=row["error_code"],
        )

    def list_newest_first(self) -> list[CallSession]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT id, payload FROM call_sessions
                ORDER BY created_at DESC, id
                """
            ).fetchall()
            segments = connection.execute(
                """
                SELECT session_id, payload FROM call_transcript_segments
                ORDER BY session_id, start_ms, id
                """
            ).fetchall()
        grouped: dict[str, list[dict[str, object]]] = defaultdict(list)
        for segment in segments:
            grouped[segment["session_id"]].append(json.loads(segment["payload"]))
        sessions = []
        for row in rows:
            payload = json.loads(row["payload"])
            payload["transcript_segments"] = grouped[row["id"]]
            sessions.append(CallSession.model_validate(payload))
        return sessions

    def delete(self, session_id: str) -> bool:
        with self._connection() as connection:
            cursor = connection.execute(
                "DELETE FROM call_sessions WHERE id = ?", (session_id,)
            )
            return cursor.rowcount > 0


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")
