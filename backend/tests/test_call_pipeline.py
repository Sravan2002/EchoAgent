import unittest

from pydantic import ValidationError

from app.call_pipeline.classifier import StructuredSignalClassifier
from app.call_pipeline.models import (
    CallMode,
    CallSession,
    SignalCategory,
    StructuredSignal,
)


class CallPipelineTests(unittest.TestCase):
    def test_call_session_rejects_reversed_segment_times_and_duplicate_ids(self):
        base = {
            "id": "call-1",
            "created_at": "2026-11-07T10:00:00Z",
            "source": "in_app_microphone",
            "status": "completed",
            "transcript_segments": [
                {
                    "id": "same",
                    "start_ms": 2,
                    "end_ms": 1,
                    "text": "",
                    "speaker": "caller",
                    "confidence": 0.5,
                }
            ],
        }
        with self.assertRaises(ValidationError):
            CallSession.model_validate(base)

        segment = {
            "id": "same",
            "start_ms": 0,
            "end_ms": 1,
            "text": "",
            "speaker": "caller",
            "confidence": 0.5,
        }
        base["transcript_segments"] = [segment, segment]
        with self.assertRaises(ValidationError):
            CallSession.model_validate(base)

    def test_transcript_timestamps_fit_sqlite_signed_integer_range(self):
        with self.assertRaises(ValidationError):
            CallSession.model_validate(
                {
                    "id": "call-large-time",
                    "created_at": "2026-11-07T10:00:00Z",
                    "source": "recorded_audio",
                    "status": "completed",
                    "transcript_segments": [
                        {
                            "id": "segment-1",
                            "start_ms": 0,
                            "end_ms": 9_223_372_036_854_775_808,
                            "text": "test",
                            "speaker": "caller",
                            "confidence": 0.9,
                        }
                    ],
                }
            )

    def test_classifier_uses_independent_structured_context_and_explains_result(self):
        classifier = StructuredSignalClassifier()
        result = classifier.classify(
            [
                StructuredSignal(
                    category=SignalCategory.CALLER_CONTEXT,
                    mode=CallMode.HOSPITAL,
                    weight=0.8,
                    context="known hospital contact",
                    evidence="caller category indicates medical care",
                ),
                StructuredSignal(
                    category=SignalCategory.CALENDAR_CONTEXT,
                    mode=CallMode.HOSPITAL,
                    weight=0.7,
                    context="medical appointment scheduled",
                    evidence="calendar entry overlaps call",
                ),
            ]
        )
        self.assertEqual(result.mode, CallMode.HOSPITAL)
        self.assertGreater(result.confidence, 0)
        self.assertEqual(len(result.evidence), 2)
        self.assertIn("2 independent context categories", result.rationale)

    def test_classifier_returns_unknown_when_context_is_insufficient_or_conflicting(self):
        classifier = StructuredSignalClassifier()
        one_signal = classifier.classify(
            [
                StructuredSignal(
                    category=SignalCategory.CONVERSATION_CONTEXT,
                    mode=CallMode.EMERGENCY,
                    weight=1,
                    context="single structured signal",
                    evidence="one observation",
                )
            ]
        )
        self.assertEqual(one_signal.mode, CallMode.UNKNOWN)

        conflicting = classifier.classify(
            [
                StructuredSignal(
                    category=SignalCategory.CALLER_CONTEXT,
                    mode=CallMode.BUSY,
                    weight=1,
                    context="caller context",
                    evidence="signal A",
                ),
                StructuredSignal(
                    category=SignalCategory.CALENDAR_CONTEXT,
                    mode=CallMode.TRAVEL,
                    weight=1,
                    context="calendar context",
                    evidence="signal B",
                ),
            ]
        )
        self.assertEqual(conflicting.mode, CallMode.UNKNOWN)
        self.assertEqual(conflicting.confidence, 0)

    def test_repeated_signals_in_a_category_do_not_inflate_support_or_confidence(self):
        classifier = StructuredSignalClassifier()
        caller_signal = StructuredSignal(
            category=SignalCategory.CALLER_CONTEXT,
            mode=CallMode.HOSPITAL,
            weight=0.8,
            context="known hospital contact",
            evidence="caller category indicates medical care",
        )
        calendar_signal = StructuredSignal(
            category=SignalCategory.CALENDAR_CONTEXT,
            mode=CallMode.HOSPITAL,
            weight=0.7,
            context="medical appointment scheduled",
            evidence="calendar entry overlaps call",
        )

        baseline = classifier.classify([caller_signal, calendar_signal])
        repeated = classifier.classify(
            [caller_signal] * 20 + [calendar_signal]
        )

        self.assertEqual(repeated.mode, baseline.mode)
        self.assertEqual(repeated.confidence, baseline.confidence)
        self.assertEqual(repeated.rationale, baseline.rationale)
        self.assertEqual(repeated.evidence, baseline.evidence)

    def test_repeated_signals_do_not_replace_independent_categories(self):
        signal = StructuredSignal(
            category=SignalCategory.CALLER_CONTEXT,
            mode=CallMode.EMERGENCY,
            weight=1,
            context="caller context",
            evidence="caller indicates emergency",
        )

        result = StructuredSignalClassifier().classify([signal] * 20)

        self.assertEqual(result.mode, CallMode.UNKNOWN)

    def test_classifier_returns_unknown_for_conflicting_modes_in_one_category(self):
        conflicting = StructuredSignalClassifier().classify(
            [
                StructuredSignal(
                    category=SignalCategory.CALLER_CONTEXT,
                    mode=CallMode.BUSY,
                    weight=1,
                    context="caller context",
                    evidence="signal A",
                ),
                StructuredSignal(
                    category=SignalCategory.CALLER_CONTEXT,
                    mode=CallMode.TRAVEL,
                    weight=1,
                    context="caller context",
                    evidence="signal B",
                ),
                StructuredSignal(
                    category=SignalCategory.CALENDAR_CONTEXT,
                    mode=CallMode.BUSY,
                    weight=1,
                    context="calendar context",
                    evidence="signal C",
                ),
            ]
        )

        self.assertEqual(conflicting.mode, CallMode.UNKNOWN)
        self.assertEqual(conflicting.confidence, 0)
        self.assertIn("Conflicting modes", conflicting.rationale)

    def test_classifier_returns_unknown_for_weak_weighted_evidence(self):
        weak = StructuredSignalClassifier().classify(
            [
                StructuredSignal(
                    category=SignalCategory.CALLER_CONTEXT,
                    mode=CallMode.HOSPITAL,
                    weight=0.2,
                    context="caller context",
                    evidence="weak caller signal",
                ),
                StructuredSignal(
                    category=SignalCategory.CALENDAR_CONTEXT,
                    mode=CallMode.HOSPITAL,
                    weight=0.2,
                    context="calendar context",
                    evidence="weak calendar signal",
                ),
            ]
        )

        self.assertEqual(weak.mode, CallMode.UNKNOWN)
        self.assertEqual(weak.confidence, 0)

    def test_classifier_rejects_signal_count_above_hard_limit(self):
        signal = StructuredSignal(
            category=SignalCategory.CALLER_CONTEXT,
            mode=CallMode.HOSPITAL,
            weight=1,
            context="caller context",
            evidence="caller signal",
        )

        with self.assertRaisesRegex(
            ValueError,
            "Too many structured signals: maximum is 100; received 101\\.",
        ):
            StructuredSignalClassifier().classify([signal] * 101)


if __name__ == "__main__":
    unittest.main()
