"""Real speech-to-text transcription via an OpenAI-compatible API.

This targets the OpenAI `audio.transcriptions` API surface, which is also
implemented by OpenRouter's dedicated speech-to-text endpoint. It is
deliberately defensive: many OpenRouter-*style* compatible proxies only
implement chat completions and either 404 or reject requests to
`/audio/transcriptions`. When that happens, this raises
`CallProcessingConfigurationError` with an actionable message instead of a
raw SDK error, so operators can tell "wrong endpoint" apart from "transient
provider failure".
"""

from __future__ import annotations

import logging
import math
from collections.abc import Sequence

import openai
from openai import OpenAI

import app.config as app_config
from app.call_pipeline.models import TranscriptSegment
from app.call_pipeline.processing import CallProcessingConfigurationError


logger = logging.getLogger(__name__)

# MIME types the OpenAI-compatible transcription API accepts, mapped to a
# file extension used only to name the in-memory upload (the API infers the
# container from the extension/content-type, not from file contents here).
_SUPPORTED_MIME_TO_EXTENSION = {
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/wave": "wav",
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/mp4": "mp4",
    "audio/m4a": "mp4",
    "audio/x-m4a": "mp4",
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/flac": "flac",
}

_UNSUPPORTED_ENDPOINT_STATUS_CODES = frozenset({404, 405, 501})


class WhisperTranscriber:
    """Transcribe audio with an OpenAI-compatible `/audio/transcriptions` endpoint."""

    supported_formats = frozenset(_SUPPORTED_MIME_TO_EXTENSION)

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        client: OpenAI | None = None,
    ) -> None:
        resolved_api_key = (
            api_key
            if api_key is not None
            else app_config.ECHOAGENT_TRANSCRIBE_API_KEY
        )
        if not resolved_api_key:
            raise CallProcessingConfigurationError(
                "No transcription API key is configured. Set "
                "ECHOAGENT_TRANSCRIBE_API_KEY (or OPENROUTER_API_KEY as a "
                "fallback) to a key for an OpenAI-compatible transcription "
                "endpoint. Note that many OpenRouter-style proxies do not "
                "support audio transcription; point this at an endpoint "
                "that does."
            )
        self._model = (
            model if model is not None else app_config.ECHOAGENT_TRANSCRIBE_MODEL
        )
        resolved_base_url = (
            base_url
            if base_url is not None
            else app_config.ECHOAGENT_TRANSCRIBE_BASE_URL
        )
        self._client = client or OpenAI(
            api_key=resolved_api_key, base_url=resolved_base_url
        )

    @classmethod
    def is_configured(cls) -> bool:
        """Whether enough environment configuration exists to construct this."""
        return bool(app_config.ECHOAGENT_TRANSCRIBE_API_KEY)

    def transcribe(
        self, audio: bytes, audio_mime_type: str
    ) -> Sequence[TranscriptSegment]:
        normalized_mime = audio_mime_type.strip().split(";", maxsplit=1)[0].lower()
        extension = _SUPPORTED_MIME_TO_EXTENSION.get(normalized_mime, "wav")
        upload = (f"audio.{extension}", audio, normalized_mime)

        try:
            response = self._client.audio.transcriptions.create(
                model=self._model,
                file=upload,
                response_format="verbose_json",
            )
        except openai.APIStatusError as exc:
            if exc.status_code in _UNSUPPORTED_ENDPOINT_STATUS_CODES:
                raise CallProcessingConfigurationError(
                    "The configured transcription endpoint returned HTTP "
                    f"{exc.status_code} for /audio/transcriptions, which "
                    "usually means it does not support audio transcription "
                    "(many OpenRouter-style proxies only implement chat "
                    "completions). Point ECHOAGENT_TRANSCRIBE_BASE_URL and "
                    "ECHOAGENT_TRANSCRIBE_API_KEY at an OpenAI-compatible "
                    "transcription endpoint."
                ) from exc
            logger.warning(
                "Transcription provider request failed with HTTP status %s.",
                exc.status_code,
            )
            raise
        except openai.APIConnectionError as exc:
            logger.warning("Could not reach the configured transcription endpoint.")
            raise CallProcessingConfigurationError(
                "Could not reach the configured transcription endpoint. "
                "Check ECHOAGENT_TRANSCRIBE_BASE_URL."
            ) from exc

        return _segments_from_response(response)


def _confidence_from_avg_logprob(avg_logprob: float | None) -> float:
    if avg_logprob is None:
        return 1.0
    try:
        return max(0.0, min(1.0, math.exp(avg_logprob)))
    except OverflowError:
        return 1.0


def _field(source: object, name: str, default: object = None) -> object:
    """Read an attribute from an SDK model or a plain dict response payload."""
    if isinstance(source, dict):
        return source.get(name, default)
    return getattr(source, name, default)


def _segments_from_response(response: object) -> list[TranscriptSegment]:
    raw_segments = _field(response, "segments")
    if raw_segments:
        segments: list[TranscriptSegment] = []
        for index, raw_segment in enumerate(raw_segments):
            start = _field(raw_segment, "start", 0) or 0
            end = _field(raw_segment, "end", 0) or 0
            text = _field(raw_segment, "text", "") or ""
            avg_logprob = _field(raw_segment, "avg_logprob")
            start_ms = max(0, round(float(start) * 1000))
            end_ms = max(start_ms, round(float(end) * 1000))
            segments.append(
                TranscriptSegment(
                    id=f"segment-{index + 1}",
                    start_ms=start_ms,
                    end_ms=end_ms,
                    text=str(text),
                    speaker="speaker_1",
                    confidence=_confidence_from_avg_logprob(avg_logprob),
                )
            )
        return segments

    # No per-segment timing was returned; produce a single full-transcript
    # segment rather than inventing fake per-segment timestamps. Use the
    # real reported audio duration for end_ms when available.
    text = str(_field(response, "text", "") or "")
    duration = _field(response, "duration")
    end_ms = max(0, round(float(duration) * 1000)) if duration else 0
    return [
        TranscriptSegment(
            id="segment-1",
            start_ms=0,
            end_ms=end_ms,
            text=text,
            speaker="speaker_1",
            confidence=1.0,
        )
    ]