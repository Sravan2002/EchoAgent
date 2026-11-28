"""Tests for the real LlmAnalyzer provider (mocked chat-completions layer)."""

import json
import unittest
from unittest.mock import MagicMock

from app.call_pipeline.models import TranscriptSegment
from app.call_pipeline.processing import (
    CallProcessingConfigurationError,
    CallProcessingFailedError,
)
from app.call_pipeline.providers.llm_analyzer import LlmAnalyzer


_TRANSCRIPT = (
    TranscriptSegment(
        id="segment-1",
        start_ms=0,
        end_ms=1000,
        text="Hi, I need to reschedule my appointment.",
        speaker="speaker_1",
        confidence=0.95,
    ),
)


def _chat_response(content: str | None):
    message = MagicMock()
    message.content = content
    choice = MagicMock()
    choice.message = message
    response = MagicMock()
    response.choices = [choice]
    return response


def _make_analyzer(create_return=None, create_side_effect=None) -> LlmAnalyzer:
    analyzer = LlmAnalyzer(
        api_key="test-key",
        base_url="https://provider.test/v1",
        model="test-model",
        client=MagicMock(),
    )
    mock_create = analyzer._client.chat.completions.create
    if create_side_effect is not None:
        mock_create.side_effect = create_side_effect
    else:
        mock_create.return_value = create_return
    return analyzer


class LlmAnalyzerConfigurationTests(unittest.TestCase):
    def test_missing_api_key_raises_configuration_error(self):
        # An explicit empty string (not None) forces "no key configured"
        # without falling back to the module-level default, so this does
        # not depend on whether OPENROUTER_API_KEY happens to be set in the
        # environment running the tests.
        with self.assertRaises(CallProcessingConfigurationError):
            LlmAnalyzer(api_key="", base_url="")


class LlmAnalyzerSuccessTests(unittest.TestCase):
    def test_valid_json_maps_to_analysis_result(self):
        payload = {
            "summary": "Caller wants to reschedule an appointment.",
            "intent": "reschedule_appointment",
            "urgency": "low",
            "extracted_details": {"topic": "appointment"},
        }
        response = _chat_response(json.dumps(payload))
        analyzer = _make_analyzer(create_return=response)

        result = analyzer.analyze(_TRANSCRIPT, context=None)

        self.assertEqual(result.summary, payload["summary"])
        self.assertEqual(result.intent, payload["intent"])
        self.assertEqual(result.urgency, payload["urgency"])
        self.assertEqual(result.extracted_details, payload["extracted_details"])
        self.assertIsNone(result.mode_classification)

    def test_context_is_forwarded_to_the_chat_request(self):
        payload = {
            "summary": "s",
            "intent": "i",
            "urgency": "low",
            "extracted_details": {},
        }
        response = _chat_response(json.dumps(payload))
        analyzer = _make_analyzer(create_return=response)

        analyzer.analyze(_TRANSCRIPT, context={"caller_vip": True})

        _, kwargs = analyzer._client.chat.completions.create.call_args
        user_message = kwargs["messages"][-1]["content"]
        sent_payload = json.loads(user_message)
        self.assertEqual(sent_payload["context"], {"caller_vip": True})


class LlmAnalyzerFailureTests(unittest.TestCase):
    def test_empty_response_raises_processing_failed_error(self):
        response = _chat_response("")
        analyzer = _make_analyzer(create_return=response)

        with self.assertRaises(CallProcessingFailedError) as raised:
            analyzer.analyze(_TRANSCRIPT, context=None)
        self.assertEqual(raised.exception.error_code, "analysis_failed")

    def test_malformed_json_raises_processing_failed_error(self):
        response = _chat_response("not valid json {")
        analyzer = _make_analyzer(create_return=response)

        with self.assertRaises(CallProcessingFailedError) as raised:
            analyzer.analyze(_TRANSCRIPT, context=None)
        self.assertEqual(raised.exception.error_code, "analysis_failed")

    def test_json_missing_required_shape_raises_processing_failed_error(self):
        # Extra, unknown keys are rejected by the strict parser model.
        response = _chat_response(json.dumps({"unexpected_key": "value"}))
        analyzer = _make_analyzer(create_return=response)

        with self.assertRaises(CallProcessingFailedError) as raised:
            analyzer.analyze(_TRANSCRIPT, context=None)
        self.assertEqual(raised.exception.error_code, "analysis_failed")

    def test_provider_request_failure_raises_processing_failed_error(self):
        analyzer = _make_analyzer(create_side_effect=RuntimeError("network boom"))

        with self.assertRaises(CallProcessingFailedError) as raised:
            analyzer.analyze(_TRANSCRIPT, context=None)
        self.assertEqual(raised.exception.error_code, "analysis_failed")


if __name__ == "__main__":
    unittest.main()
