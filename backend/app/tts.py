"""Server-side text-to-speech: provider seam + gated Cartesia Sonic adapter.

Design mirrors the transcription provider pattern in app/call_pipeline:

- ``SpeechSynthesizer`` is the provider-independent seam.
- ``CartesiaSonicSynthesizer`` is the first (and only) implementation.
- Everything stays OFF until the deployment explicitly sets
  ``ECHOAGENT_ENABLE_TTS=true`` AND ``ECHOAGENT_TTS_API_KEY``. Until then
  ``POST /api/tts/synthesize`` returns 503, honoring the project rule that
  no paid provider goes live before the benchmark decision.

Credentials are read from the environment only; they are never returned to
the mobile app. The client receives a one-shot audio stream it can play.

Requires ``httpx`` in backend/requirements.txt.
"""

from __future__ import annotations

import os
from typing import Protocol

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field

from app.security.auth import require_bearer_auth

TTS_ROUTER = APIRouter(prefix="/api/tts", tags=["text-to-speech"])

# The message languages EchoAgent supports today (MessageRequest languages).
_SUPPORTED_LANGUAGES = frozenset({"english", "telugu", "tinglish", "hindi"})

# Voice IDs are deliberately environment configuration, not hard-coded:
# the owner selects real voice IDs from the Cartesia voice library after
# the TTS benchmark. Each supported language needs one voice ID configured.
_VOICE_ID_ENV = {
    "english": "ECHOAGENT_TTS_VOICE_EN",
    "telugu": "ECHOAGENT_TTS_VOICE_TE",
    # Tinglish output is Latin-script Telugu-English; use the Telugu voice
    # so proper nouns sound right, or override with an English voice.
    "tinglish": "ECHOAGENT_TTS_VOICE_TE",
    "hindi": "ECHOAGENT_TTS_VOICE_HI",
}


class TtsNotConfiguredError(RuntimeError):
    """Raised when TTS is requested but not enabled/configured."""


class SpeechSynthesizer(Protocol):
    """Provider-independent seam for turning message text into audio."""

    def synthesize(self, text: str, language: str) -> bytes: ...


class CartesiaSonicSynthesizer:
    """Cartesia Sonic speech synthesis over the REST API.

    Not enabled by default; constructed only by ``create_synthesizer``
    when the deployment explicitly opts in.
    """

    def __init__(
        self,
        api_key: str,
        model: str | None = None,
        base_url: str | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model or os.environ.get(
            "ECHOAGENT_TTS_MODEL", "sonic-2"
        )
        self._base_url = (
            base_url
            or os.environ.get("CARTESIA_BASE_URL", "https://api.cartesia.com")
        ).rstrip("/")
        self._client = client or httpx.Client(timeout=30.0)

    def synthesize(self, text: str, language: str) -> bytes:
        normalized = language.strip().lower()
        if normalized not in _SUPPORTED_LANGUAGES:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Speech synthesis does not support language "
                    f"'{language}'."
                ),
            )
        voice_id = os.environ.get(_VOICE_ID_ENV[normalized], "").strip()
        if not voice_id:
            raise TtsNotConfiguredError(
                f"No voice ID configured for '{normalized}'. Set "
                f"{_VOICE_ID_ENV[normalized]} to a voice ID from the "
                "Cartesia voice library."
            )
        try:
            response = self._client.post(
                f"{self._base_url}/tts/sonic/v2",
                headers={
                    "X-API-Key": self._api_key,
                    "Cartesia-Version": "2024-06-10",
                },
                json={
                    "model_id": self._model,
                    "transcript": text,
                    "voice": {"mode": "id", "id": voice_id},
                    "output_format": {
                        "container": "mp3",
                        "encoding": "mp3",
                        "sample_rate": 44100,
                    },
                },
            )
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=503,
                detail=(
                    "Speech synthesis is temporarily unavailable. "
                    "Please try again."
                ),
            ) from exc

        if response.status_code in (401, 403):
            raise HTTPException(
                status_code=503,
                detail="Speech synthesis is not configured correctly.",
            )
        if response.status_code == 404:
            raise TtsNotConfiguredError(
                "The configured TTS model or endpoint was not found. "
                "Check ECHOAGENT_TTS_MODEL and CARTESIA_BASE_URL."
            )
        if response.status_code != 200:
            raise HTTPException(
                status_code=503,
                detail=(
                    "Speech synthesis is temporarily unavailable. "
                    "Please try again."
                ),
            )
        return response.content


def create_synthesizer() -> SpeechSynthesizer | None:
    """Return the configured synthesizer, or None when TTS is disabled.

    Disabled is the default. Even when enabled, a missing API key keeps
    TTS off rather than crashing startup.
    """
    if os.environ.get("ECHOAGENT_ENABLE_TTS", "").strip().lower() != "true":
        return None
    api_key = os.environ.get("ECHOAGENT_TTS_API_KEY", "").strip()
    if not api_key:
        return None
    return CartesiaSonicSynthesizer(api_key)


class SynthesizeRequest(BaseModel):
    """A message to speak. Language matches EchoAgent's message languages."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=20_000)
    language: str = Field(min_length=2, max_length=32)


@TTS_ROUTER.post(
    "/synthesize",
    dependencies=[Depends(require_bearer_auth)],
)
def synthesize(request: SynthesizeRequest) -> Response:
    synthesizer = create_synthesizer()
    if synthesizer is None:
        raise HTTPException(
            status_code=503,
            detail=(
                "Speech synthesis is not enabled on this server. The "
                "owner must enable it (ECHOAGENT_ENABLE_TTS) and finish "
                "the voice benchmark first."
            ),
        )
    try:
        audio = synthesizer.synthesize(request.text, request.language)
    except TtsNotConfiguredError:
        # Server-side configuration problem: safe 503, no internals leaked.
        raise HTTPException(
            status_code=503,
            detail="Speech synthesis is not configured on this server.",
        ) from None
    return Response(content=audio, media_type="audio/mpeg")