import sqlite3
import tempfile
import unittest
from pathlib import Path

from app.call_pipeline.models import CallSession, TranscriptSegment
from app.call_pipeline.persistence import SQLiteCallSessionRepository


def segment(segment_id: str, text: str, start_ms: int) -> TranscriptSegment:
    return TranscriptSegment(
        id=segment_id,
        start_ms=start_ms,
        end_ms=start_ms + 100,
        text=text,
        speaker="caller",
        confidence=0.9,
    )


class CallPersistenceTests(unittest.TestCase):
    def test_upsert_removes_transcript_segments_missing_from_update(self):
        repository = SQLiteCallSessionRepository(":memory:")
        try:
            original = CallSession(
                id="call-1",
                created_at="2026-11-07T10:00:00Z",
                source="recorded_audio",
                status="processing",
                transcript_segments=[
                    segment("segment-1", "first", 0),
                    segment("segment-2", "second", 100),
                ],
            )
            repository.upsert(original)

            updated = original.model_copy(
                update={
                    "status": "completed",
                    "transcript_segments": [
                        segment("segment-3", "replacement", 200)
                    ],
                }
            )
            saved = repository.upsert(updated)

            self.assertEqual(
                [(item.id, item.text) for item in saved.transcript_segments],
                [("segment-3", "replacement")],
            )
            self.assertEqual(repository.get("call-1"), saved)
        finally:
            repository.close()

    def test_upsert_rolls_back_session_and_segments_when_segment_insert_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "call-history.sqlite3"
            repository = SQLiteCallSessionRepository(database_path)
            try:
                original = CallSession(
                    id="call-rollback",
                    created_at="2026-11-07T10:00:00Z",
                    source="recorded_audio",
                    status="processing",
                    summary="Original session",
                    transcript_segments=[
                        segment("segment-1", "first", 0),
                        segment("segment-2", "second", 100),
                    ],
                )
                repository.upsert(original)

                connection = sqlite3.connect(database_path)
                try:
                    connection.execute(
                        """
                        CREATE TRIGGER reject_test_segment
                        BEFORE INSERT ON call_transcript_segments
                        WHEN NEW.id = 'fail'
                        BEGIN
                            SELECT RAISE(ABORT, 'injected insert failure');
                        END;
                        """
                    )
                finally:
                    connection.close()

                update = original.model_copy(
                    update={
                        "status": "completed",
                        "summary": "Must not persist",
                        "transcript_segments": [
                            segment("replacement", "new", 200),
                            segment("fail", "trigger failure", 300),
                        ],
                    }
                )

                with self.assertRaisesRegex(
                    sqlite3.IntegrityError, "injected insert failure"
                ):
                    repository.upsert(update)

                saved = repository.get("call-rollback")
                self.assertEqual(saved.status, "processing")
                self.assertEqual(saved.summary, "Original session")
                self.assertEqual(
                    [(item.id, item.text) for item in saved.transcript_segments],
                    [("segment-1", "first"), ("segment-2", "second")],
                )
            finally:
                repository.close()


if __name__ == "__main__":
    unittest.main()
