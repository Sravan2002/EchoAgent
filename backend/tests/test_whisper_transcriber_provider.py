"""Tests for the real WhisperTranscriber provider (mocked HTTP layer)."""

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
from openai import APIConnectionError, NotFoundError

from app.call_pipeline.models import TranscriptSegment
from app.call_pipeline.processing import CallProcessingConfigurationError
from app.call_pipeline.providers.whisper_transcriber import WhisperTranscriber


def _make_transcriber(create_return=None, create_side_effect=None) -> WhisperTranscriber:
    transcriber = WhisperTranscriber(
        api_key="test-key",
        base_url="https://provider.test/v1",
        model="whisper-1",
        client=MagicMock(),
    )
    mock_create = transcriber._client.audio.transcriptions.create
    if create_side_effect is not None:
        mock_create.side_effect = create_side_effect
    else:
        mock_create.return_value = create_return
    return transcriber


class WhisperTranscriberConfigurationTests(unittest.TestCase):
    def test_missing_api_key_raises_configuration_error(self):
        # An explicit empty string (not None) forces "no key configured"
        # without falling back to the module-level default, so this does
        # not depend on whether OPENROUTER_API_KEY happens to be set in the
        # environment running the tests.
        with self.assertRaises(CallProcessingConfigurationError):
            WhisperTranscriber(api_key="", base_url="")

    def test_supported_formats_are_audio_mime_types(self):
        self.assertIn("audio/wav", WhisperTranscriber.supported_formats)
        self.assertIn("audio/mp3", WhisperTranscriber.supported_formats)
        self.assertIn("audio/m4a", WhisperTranscriber.supported_formats)


class WhisperTranscriberSuccessTests(unittest.TestCase):
    def test_segments_with_timing_map_to_transcript_segments(self):
        response = SimpleNamespace(
            text="hello there",
            segments=[
                SimpleNamespace(start=0.0, end=1.5, text="hello", avg_logprob=-0.1),
                SimpleNamespace(start=1.5, end=3.0, text="there", avg_logprob=-0.2),
            ],
        )
        transcriber = _make_transcriber(create_return=response)

        segments = transcriber.transcribe(b"fake-audio-bytes", "audio/wav")

        self.assertEqual(len(segments), 2)
        for segment in segments:
            self.assertIsInstance(segment, TranscriptSegment)
        self.assertEqual(segments[0].id, "segment-1")
        self.assertEqual(segments[0].start_ms, 0)
        self.assertEqual(segments[0].end_ms, 1500)
        self.assertEqual(segments[0].text, "hello")
        self.assertEqual(segments[0].speaker, "speaker_1")
        self.assertGreater(segments[0].confidence, 0.0)
        self.assertLessEqual(segments[0].confidence, 1.0)
        self.assertEqual(segments[1].start_ms, 1500)
        self.assertEqual(segments[1].end_ms, 3000)

    def test_no_segments_produces_single_full_transcript_segment(self):
        response = SimpleNamespace(text="full transcript text", duration=4.2)
        transcriber = _make_transcriber(create_return=response)

        segments = transcriber.transcribe(b"fake-audio-bytes", "audio/mpeg")

        self.assertEqual(len(segments), 1)
        segment = segments[0]
        self.assertEqual(segment.id, "segment-1")
        self.assertEqual(segment.start_ms, 0)
        self.assertEqual(segment.end_ms, 4200)
        self.assertEqual(segment.text, "full transcript text")
        self.assertEqual(segment.speaker, "speaker_1")
        self.assertEqual(segment.confidence, 1.0)

    def test_no_segments_and_no_duration_uses_zero_timing_not_fake_values(self):
        response = SimpleNamespace(text="short")
        transcriber = _make_transcriber(create_return=response)

        segments = transcriber.transcribe(b"fake-audio-bytes", "audio/wav")

        self.assertEqual(len(segments), 1)
        self.assertEqual(segments[0].start_ms, 0)
        self.assertEqual(segments[0].end_ms, 0)


class WhisperTranscriberFailureTests(unittest.TestCase):
    def test_endpoint_not_supporting_transcription_raises_configuration_error(self):
        request = httpx.Request("POST", "https://provider.test/v1/audio/transcriptions")
        response = httpx.Response(404, request=request, json={"error": "not found"})
        not_found = NotFoundError("not found", response=response, body=None)
        transcriber = _make_transcriber(create_side_effect=not_found)

        with self.assertRaises(CallProcessingConfigurationError) as raised:
            transcriber.transcribe(b"fake-audio-bytes", "audio/wav")

        message = str(raised.exception)
        self.assertIn("404", message)
        self.assertIn("transcription", message.lower())

    def test_connection_error_raises_configuration_error(self):
        request = httpx.Request("POST", "https://provider.test/v1/audio/transcriptions")
        connection_error = APIConnectionError(request=request)
        transcriber = _make_transcriber(create_side_effect=connection_error)

        with self.assertRaises(CallProcessingConfigurationError):
            transcriber.transcribe(b"fake-audio-bytes", "audio/wav")

    def test_unrelated_server_error_propagates_without_misclassification(self):
        from openai import InternalServerError

        request = httpx.Request("POST", "https://provider.test/v1/audio/transcriptions")
        response = httpx.Response(500, request=request, json={"error": "boom"})
        error = InternalServerError("boom", response=response, body=None)
        transcriber = _make_transcriber(create_side_effect=error)

        with self.assertRaises(InternalServerError):
            transcriber.transcribe(b"fake-audio-bytes", "audio/wav")


if __name__ == "__main__":
    unittest.main()
