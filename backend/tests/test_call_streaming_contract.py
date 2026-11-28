"""Unit contract tests only: these do not capture or simulate live SIM audio."""

import unittest
from collections.abc import Sequence

from pydantic import ValidationError

from app.call_pipeline.contracts import (
    AudioChunk,
    AudioSessionOrchestrator,
    AudioSessionStart,
)
from app.call_pipeline.models import CallSource, TranscriptSegment
from app.call_pipeline.persistence import SQLiteCallSessionRepository
from app.call_pipeline.models import CallSession


class ContractTestOrchestrator:
    """Injected protocol test double; it does not read hardware or transcribe audio."""

    def __init__(self):
        self.calls: list[tuple[object, ...]] = []
        self.partial_segments = [
            TranscriptSegment(
                id="partial-1",
                start_ms=0,
                end_ms=250,
                text="unit-test partial",
                speaker="caller",
                confidence=0.5,
            )
        ]

    def start(self, session: AudioSessionStart) -> None:
        self.calls.append(("start", session))

    def receive_chunk(
        self, session_id: str, chunk: AudioChunk
    ) -> Sequence[TranscriptSegment]:
        self.calls.append(("receive_chunk", session_id, chunk.sequence_number))
        return self.partial_segments

    def persist_partial_transcript(
        self,
        session_id: str,
        segments: Sequence[TranscriptSegment],
    ) -> None:
        self.calls.append(
            ("persist_partial_transcript", session_id, tuple(s.id for s in segments))
        )

    def interrupt(self, session_id: str, reason: str) -> None:
        self.calls.append(("interrupt", session_id, reason))

    def stop(self, session_id: str) -> None:
        self.calls.append(("stop", session_id))


class CallStreamingContractTests(unittest.TestCase):
    def test_injected_unit_double_obeys_explicit_source_session_lifecycle(self):
        """Unit protocol test only; not a live SIM audio test or source adapter."""
        orchestrator = ContractTestOrchestrator()
        self.assertIsInstance(orchestrator, AudioSessionOrchestrator)

        start = AudioSessionStart(
            session_id="contract-call",
            source=CallSource.IN_APP_MICROPHONE,
        )
        orchestrator.start(start)

        # This fixed byte string is contract input only and is not captured audio.
        partials = orchestrator.receive_chunk(
            start.session_id,
            AudioChunk(sequence_number=0, audio=b"unit-contract-payload"),
        )
        orchestrator.persist_partial_transcript(start.session_id, partials)
        orchestrator.interrupt(start.session_id, "unit test interruption")
        orchestrator.stop(start.session_id)

        self.assertEqual(
            [call[0] for call in orchestrator.calls],
            [
                "start",
                "receive_chunk",
                "persist_partial_transcript",
                "interrupt",
                "stop",
            ],
        )
        self.assertEqual(orchestrator.calls[1], ("receive_chunk", "contract-call", 0))
        self.assertEqual(
            orchestrator.calls[2],
            ("persist_partial_transcript", "contract-call", ("partial-1",)),
        )

    def test_hfp_source_requires_explicit_external_confirmation(self):
        with self.assertRaises(ValidationError):
            AudioSessionStart(
                session_id="contract-call",
                source=CallSource.BLUETOOTH_HFP,
            )

        session = AudioSessionStart(
            session_id="contract-call",
            source=CallSource.BLUETOOTH_HFP,
            external_audio_confirmed=True,
        )
        self.assertTrue(session.external_audio_confirmed)

    def test_memory_database_remains_available_across_repository_connections(self):
        repository = SQLiteCallSessionRepository(":memory:")
        try:
            session = CallSession(
                id="memory-call",
                created_at="2026-11-07T10:00:00Z",
                source=CallSource.RECORDED_AUDIO,
                status="partial",
            )
            repository.upsert(session)

            self.assertEqual(repository.get("memory-call").id, "memory-call")
            self.assertEqual(
                [item.id for item in repository.list_newest_first()],
                ["memory-call"],
            )
            self.assertTrue(repository.delete("memory-call"))
            self.assertIsNone(repository.get("memory-call"))
        finally:
            repository.close()


if __name__ == "__main__":
    unittest.main()
