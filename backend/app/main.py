import logging

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from openai import RateLimitError
from pydantic import BaseModel, Field

from app.models.message_request import (
    MAX_CHAT_MESSAGE_CHARS,
    MessageRequest,
)
from app.call_pipeline.persistence import SQLiteCallSessionRepository
from app.call_pipeline.processing import (
    CallPipeline,
    CallProcessingConfigurationError,
)
from app.call_pipeline.providers.llm_analyzer import LlmAnalyzer
from app.call_pipeline.providers.whisper_transcriber import WhisperTranscriber
from app.call_pipeline.router import router as call_sessions_router
from app.config import ECHOAGENT_ENABLE_CALL_PROCESSING
from app.request_limits import (
    MAX_REQUEST_BODY_BYTES,
    RequestBodyLimitMiddleware,
)
from app.security.auth import require_bearer_auth
from app.services.chat_service import (
    ask_echo,
    generate_message,
)
from app.tts import TTS_ROUTER


app = FastAPI()
app.add_middleware(
    RequestBodyLimitMiddleware,
    max_body_bytes=MAX_REQUEST_BODY_BYTES,
)
logger = logging.getLogger(__name__)
app.include_router(call_sessions_router)
app.include_router(TTS_ROUTER)


def _configure_call_pipeline_if_enabled() -> None:
    """Optionally wire a real `CallPipeline` into `app.state.call_pipeline`.

    This is OFF by default: unless `ECHOAGENT_ENABLE_CALL_PROCESSING=true` is
    set AND the transcription provider's required configuration is present,
    `app.state.call_pipeline` is left unset exactly as before, so
    `POST /api/call-sessions/{id}/process-audio` keeps returning `503` and
    tests that install their own pipeline via `app.state` overrides are
    unaffected.
    """
    if not ECHOAGENT_ENABLE_CALL_PROCESSING:
        return
    if not WhisperTranscriber.is_configured():
        logger.warning(
            "ECHOAGENT_ENABLE_CALL_PROCESSING is set but no transcription "
            "provider API key is configured; call-audio processing stays "
            "disabled."
        )
        return
    try:
        transcriber = WhisperTranscriber()
        analyzer = LlmAnalyzer()
    except CallProcessingConfigurationError:
        logger.warning(
            "ECHOAGENT_ENABLE_CALL_PROCESSING is set but the call-processing "
            "providers are misconfigured; call-audio processing stays "
            "disabled."
        )
        return

    repository = getattr(app.state, "call_session_repository", None)
    if repository is None:
        repository = SQLiteCallSessionRepository.from_environment()
        app.state.call_session_repository = repository
    app.state.call_pipeline = CallPipeline(repository, transcriber, analyzer)


_configure_call_pipeline_if_enabled()


@app.exception_handler(RequestValidationError)
async def sanitized_validation_error_handler(
    _request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    safe_sources = {"body", "query", "path", "header", "cookie"}
    details = []
    for error in exc.errors():
        location = error.get("loc", ())
        source = (
            location[0]
            if location
            and isinstance(location[0], str)
            and location[0] in safe_sources
            else "request"
        )
        details.append(
            {"loc": [source], "msg": "Invalid request.", "type": "value_error"}
        )
    if not details:
        details.append(
            {"loc": ["request"], "msg": "Invalid request.", "type": "value_error"}
        )
    return JSONResponse(status_code=422, content={"detail": details})


# ==========================================================
# Developer Chat Request
# ==========================================================

class ChatRequest(BaseModel):
    message: str = Field(max_length=MAX_CHAT_MESSAGE_CHARS)


# ==========================================================
# Root
# ==========================================================

@app.get("/")
def root():

    return {
        "message": "EchoAgent Backend Running 🚀"
    }


# ==========================================================
# Developer Chat API
# ==========================================================

@app.post("/chat", dependencies=[Depends(require_bearer_auth)])
def chat(
    request: ChatRequest,
):

    reply = ask_echo(
        request.message
    )

    return {
        "reply": reply
    }


# ==========================================================
# EchoAgent Communication API
# ==========================================================

@app.post("/generate-message", dependencies=[Depends(require_bearer_auth)])
def generate_ai_message(
    request: MessageRequest,
):
    # ======================================================
    # Generate Message
    # ======================================================

    try:
        message = generate_message(
            mode=request.mode,
            audience=request.audience,
            language=request.language,
            contacts=request.contacts,
            memories=request.memories,
            device_context=request.deviceContext,
            broadcast_audience=request.broadcastAudience,
        )
    except RateLimitError as error:
        logger.warning("Message provider rate limit reached.")
        raise HTTPException(
            status_code=503,
            detail=(
                "The AI message provider is temporarily busy. "
                "Wait a minute and try again. If this keeps happening, "
                "configure your own provider API key or choose another model."
            ),
        ) from error


    # ======================================================
    # Response
    # ======================================================

    logger.info("Message generation completed.")

    return {
        "message": message
    }
