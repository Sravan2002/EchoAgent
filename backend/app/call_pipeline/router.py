import base64
import binascii
import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.call_pipeline.models import CallSession, StructuredSignal
from app.call_pipeline.persistence import (
    CallProcessingConflictError,
    CallProcessingLeaseLostError,
    SQLiteCallSessionRepository,
)
from app.call_pipeline.processing import (
    CallProcessingConfigurationError,
    CallProcessingFailedError,
    MAX_AUDIO_BYTES,
    MAX_STRUCTURED_SIGNALS,
    UnsupportedAudioFormatError,
)
from app.security.auth import require_bearer_auth


router = APIRouter(prefix="/api/call-sessions", tags=["call-history"])


class ProcessAudioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    audio_base64: str = Field(
        min_length=4,
        max_length=((MAX_AUDIO_BYTES + 2) // 3) * 4,
    )
    audio_mime_type: str = Field(min_length=7, max_length=127)
    session: CallSession
    context: dict[str, object] | None = None
    signals: list[StructuredSignal] = Field(
        default_factory=list,
        max_length=MAX_STRUCTURED_SIGNALS,
    )

    @field_validator("audio_mime_type")
    @classmethod
    def validate_audio_mime_type(cls, value: str) -> str:
        token = r"[A-Za-z0-9!#$%&'*+.^_`|~-]+"
        parameter = rf'\s*;\s*{token}\s*=\s*(?:{token}|"(?:[^"\\\r\n]|\\.)*")'
        if re.fullmatch(rf"\s*{token}/{token}(?:{parameter})*\s*", value) is None:
            raise ValueError("audio_mime_type must be a valid audio MIME type.")
        if value.strip().split("/", maxsplit=1)[0].lower() != "audio":
            raise ValueError("audio_mime_type must identify an audio media type.")
        return value


class ProcessingStatusResponse(BaseModel):
    session_id: str
    state: str
    transcript_state: str
    attempt: int
    error_code: str | None


require_call_history_token = require_bearer_auth


def get_call_session_repository(request: Request) -> SQLiteCallSessionRepository:
    repository = getattr(request.app.state, "call_session_repository", None)
    if repository is None:
        repository = SQLiteCallSessionRepository.from_environment()
        request.app.state.call_session_repository = repository
    return repository


@router.get(
    "",
    response_model=list[CallSession],
    dependencies=[Depends(require_call_history_token)],
)
def list_call_sessions(
    repository: Annotated[
        SQLiteCallSessionRepository, Depends(get_call_session_repository)
    ],
) -> list[CallSession]:
    return repository.list_newest_first()


@router.post(
    "",
    response_model=CallSession,
    dependencies=[Depends(require_call_history_token)],
)
def upsert_call_session(
    session: CallSession,
    repository: Annotated[
        SQLiteCallSessionRepository, Depends(get_call_session_repository)
    ],
) -> CallSession:
    return repository.upsert(session)


@router.get(
    "/{session_id}",
    response_model=CallSession,
    dependencies=[Depends(require_call_history_token)],
)
def get_call_session(
    session_id: str,
    repository: Annotated[
        SQLiteCallSessionRepository, Depends(get_call_session_repository)
    ],
) -> CallSession:
    session = repository.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Call session not found.")
    return session


@router.get(
    "/{session_id}/processing-status",
    response_model=ProcessingStatusResponse,
    dependencies=[Depends(require_call_history_token)],
)
def get_call_processing_status(
    session_id: str,
    repository: Annotated[
        SQLiteCallSessionRepository, Depends(get_call_session_repository)
    ],
) -> ProcessingStatusResponse:
    job = repository.get_processing_status(session_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Processing status not found.")
    return ProcessingStatusResponse.model_validate(job.__dict__)


@router.delete(
    "/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_call_history_token)],
)
def delete_call_session(
    session_id: str,
    repository: Annotated[
        SQLiteCallSessionRepository, Depends(get_call_session_repository)
    ],
) -> None:
    if not repository.delete(session_id):
        raise HTTPException(status_code=404, detail="Call session not found.")


@router.post(
    "/{session_id}/process-audio",
    response_model=CallSession,
    dependencies=[Depends(require_call_history_token)],
)
def process_call_audio(
    session_id: str,
    payload: ProcessAudioRequest,
    request: Request,
) -> CallSession:
    if payload.session.id != session_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Path session ID must match the session metadata.",
        )

    max_encoded_length = ((MAX_AUDIO_BYTES + 2) // 3) * 4
    if len(payload.audio_base64) > max_encoded_length:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Audio must not exceed the maximum allowed size.",
        )

    try:
        audio = base64.b64decode(payload.audio_base64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="audio_base64 must contain valid Base64 data.",
        ) from None

    if not audio:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Audio must not be empty.",
        )
    if len(audio) > MAX_AUDIO_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Audio must not exceed the maximum allowed size.",
        )

    pipeline = getattr(request.app.state, "call_pipeline", None)
    if pipeline is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Call audio processing is unavailable.",
        )

    try:
        processed = pipeline.process_audio(
            payload.session,
            audio,
            payload.audio_mime_type,
            context=payload.context,
            signals=payload.signals,
        )
        if processed.id != session_id:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Call audio processing is unavailable.",
            )
        return processed
    except UnsupportedAudioFormatError:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Audio format is not supported.",
        ) from None
    except CallProcessingConflictError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "This call session is already being processed or is associated "
                "with different processing input."
            ),
        ) from None
    except CallProcessingLeaseLostError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This call processing attempt is no longer active.",
        ) from None
    except (CallProcessingFailedError, CallProcessingConfigurationError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Call audio processing failed. Please retry.",
        ) from None
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Call audio processing failed. Please retry.",
        ) from None
