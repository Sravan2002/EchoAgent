import hmac
import os
from typing import Annotated

from fastapi import Header, HTTPException, status


AUTH_MODE_ENV = "ECHOAGENT_AUTH_MODE"
ENVIRONMENT_ENV = "ECHOAGENT_ENVIRONMENT"
LEGACY_TOKEN_ENV = "ECHOAGENT_CALL_HISTORY_TOKEN"
AUTH_MODE_LEGACY_SINGLE_USER = "legacy-single-user"
ENVIRONMENT_DEVELOPMENT = "development"
AUTHENTICATION_UNAVAILABLE_DETAIL = "Authentication is unavailable."
UNAUTHORIZED_DETAIL = "Unauthorized."


def bearer_authorization_status(authorization: str | None) -> int:
    """Return 200 only for the explicitly enabled single-user local-dev token."""
    if (
        os.environ.get(AUTH_MODE_ENV) != AUTH_MODE_LEGACY_SINGLE_USER
        or os.environ.get(ENVIRONMENT_ENV) != ENVIRONMENT_DEVELOPMENT
    ):
        return status.HTTP_503_SERVICE_UNAVAILABLE

    expected = os.environ.get(LEGACY_TOKEN_ENV)
    if not expected:
        return status.HTTP_503_SERVICE_UNAVAILABLE

    scheme, separator, token = (authorization or "").partition(" ")
    if (
        not separator
        or scheme.lower() != "bearer"
        or not token
        or not hmac.compare_digest(token.encode("utf-8"), expected.encode("utf-8"))
    ):
        return status.HTTP_401_UNAUTHORIZED
    return status.HTTP_200_OK


def require_bearer_auth(
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    auth_status = bearer_authorization_status(authorization)
    if auth_status == status.HTTP_503_SERVICE_UNAVAILABLE:
        raise HTTPException(
            status_code=auth_status,
            detail=AUTHENTICATION_UNAVAILABLE_DETAIL,
        )
    if auth_status != status.HTTP_200_OK:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=UNAUTHORIZED_DETAIL,
            headers={"WWW-Authenticate": "Bearer"},
        )
