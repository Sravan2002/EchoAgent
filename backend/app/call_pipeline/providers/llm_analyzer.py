"""Real transcript analysis via the existing OpenAI-compatible chat client.

Reuses the same OPENROUTER_API_KEY / OPENROUTER_BASE_URL / MODEL_NAME chat
client construction pattern as `app.services.chat_service`, prompting the
model to return a strict JSON object that is parsed and validated with
pydantic before being mapped onto the `AnalysisResult` shape. Malformed or
unparsable model output raises `CallProcessingFailedError("analysis_failed")`
(the same safe error code `CallPipeline` already persists for analysis
failures) rather than guessing at a result. Raw transcript content and raw
model output are never included in logs or exception messages.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from dataclasses import dataclass

from openai import OpenAI
from pydantic import BaseModel, ConfigDict, ValidationError

import app.config as app_config
from app.call_pipeline.contracts import AnalysisResult
from app.call_pipeline.models import ModeClassification, TranscriptSegment
from app.call_pipeline.processing import (
    CallProcessingConfigurationError,
    CallProcessingFailedError,
)


logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = (
    "You are a call-analysis assistant. You will receive a phone call "
    "transcript as a JSON array of {\"speaker\": string, \"text\": string} "
    "turns, and optionally extra context. Respond with ONLY a single JSON "
    "object (no prose, no markdown code fences) with exactly these keys: "
    "\"summary\" (a short string summarizing the call), \"intent\" (a short "
    "string naming the caller's primary intent), \"urgency\" (one of "
    "\"low\", \"medium\", \"high\"), and \"extracted_details\" (a JSON "
    "object of structured facts extracted from the call, or an empty object "
    "if there are none)."
)


class _ParsedAnalysis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str | None = None
    intent: str | None = None
    urgency: str | None = None
    extracted_details: dict[str, object] | list[object] | None = None


@dataclass(frozen=True)
class _AnalysisResultData:
    summary: str | None
    intent: str | None
    urgency: str | None
    extracted_details: dict[str, object] | list[object] | None
    mode_classification: ModeClassification | None = None


class LlmAnalyzer:
    """Summarize and classify a transcript using a chat-completions model."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        client: OpenAI | None = None,
    ) -> None:
        resolved_api_key = (
            api_key if api_key is not None else app_config.OPENROUTER_API_KEY
        )
        if not resolved_api_key:
            raise CallProcessingConfigurationError(
                "No chat-completions API key is configured. Set "
                "OPENROUTER_API_KEY so call analysis can reuse the existing "
                "chat provider."
            )
        self._model = model if model is not None else app_config.MODEL_NAME
        resolved_base_url = (
            base_url if base_url is not None else app_config.OPENROUTER_BASE_URL
        )
        self._client = client or OpenAI(
            api_key=resolved_api_key, base_url=resolved_base_url
        )

    @classmethod
    def is_configured(cls) -> bool:
        return bool(app_config.OPENROUTER_API_KEY)

    def analyze(
        self,
        transcript: Sequence[TranscriptSegment],
        context: dict[str, object] | None = None,
    ) -> AnalysisResult:
        turns = [
            {"speaker": segment.speaker, "text": segment.text}
            for segment in transcript
        ]
        user_payload: dict[str, object] = {"transcript": turns}
        if context:
            user_payload["context"] = context

        try:
            response = self._client.chat.completions.create(
                model=self._model,
                max_tokens=600,
                temperature=0.2,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": json.dumps(user_payload, ensure_ascii=False),
                    },
                ],
            )
        except Exception:
            logger.warning("Call analysis request to the chat provider failed.")
            raise CallProcessingFailedError("analysis_failed") from None

        choices = getattr(response, "choices", None) or []
        raw_content = choices[0].message.content if choices else None
        if not raw_content:
            logger.warning("Call analysis provider returned an empty response.")
            raise CallProcessingFailedError("analysis_failed")

        try:
            parsed_json = json.loads(raw_content)
        except json.JSONDecodeError:
            logger.warning("Call analysis provider response was not valid JSON.")
            raise CallProcessingFailedError("analysis_failed") from None

        try:
            parsed = _ParsedAnalysis.model_validate(parsed_json)
        except ValidationError:
            logger.warning(
                "Call analysis provider response failed schema validation."
            )
            raise CallProcessingFailedError("analysis_failed") from None

        return _AnalysisResultData(
            summary=parsed.summary,
            intent=parsed.intent,
            urgency=parsed.urgency,
            extracted_details=parsed.extracted_details,
        )