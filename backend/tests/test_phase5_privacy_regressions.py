import logging
import os
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app


def test_validation_error_does_not_echo_private_request_or_bearer_token(caplog):
    private_payload = "private-payload-phase5-regression"
    private_transcript = "private-transcript-phase5-regression"
    test_token = "qa-only-token-phase5-regression"
    invalid_mime_type = f"not-an-audio-type-{private_payload}"

    payload = {
        "audio_base64": "dGVzdA==",
        "audio_mime_type": invalid_mime_type,
        "session": {
            "id": "privacy-regression",
            "created_at": "2026-11-08T00:00:00Z",
            "source": "recorded_audio",
            "status": "pending",
            "transcript_segments": [
                {
                    "id": "segment-1",
                    "start_ms": 0,
                    "end_ms": 1000,
                    "text": private_transcript,
                    "speaker": "caller",
                    "confidence": 0.9,
                }
            ],
        },
    }

    with patch.dict(
        os.environ,
        {
            "ECHOAGENT_AUTH_MODE": "legacy-single-user",
            "ECHOAGENT_ENVIRONMENT": "development",
            "ECHOAGENT_CALL_HISTORY_TOKEN": test_token,
        },
    ):
        client = TestClient(app, raise_server_exceptions=False)
        with caplog.at_level(logging.INFO):
            response = client.post(
                "/api/call-sessions/privacy-regression/process-audio",
                json=payload,
                headers={"Authorization": f"Bearer {test_token}"},
            )

    assert response.status_code == 422
    for secret in (private_payload, private_transcript, test_token):
        assert secret not in response.text
        assert secret not in caplog.text
