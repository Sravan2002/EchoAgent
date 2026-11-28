import json
import math
import threading

from app.security.auth import (
    AUTHENTICATION_UNAVAILABLE_DETAIL,
    bearer_authorization_status,
)
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send


MAX_REQUEST_BODY_BYTES = 32 * 1024 * 1024
MAX_REQUEST_CONTEXT_ITEMS = 10_000
MAX_REQUEST_CONTEXT_DEPTH = 32
MAX_REQUEST_CONTEXT_BYTES = 1024 * 1024
MAX_TRANSCRIPT_SEGMENTS = 10_000
MAX_TRANSCRIPT_TEXT_BYTES = 4 * 1024 * 1024
MAX_TRANSCRIPT_SERIALIZED_BYTES = 8 * 1024 * 1024
MAX_EXTRACTED_DETAILS_ITEMS = 1_000
MAX_EXTRACTED_DETAILS_DEPTH = 12
MAX_EXTRACTED_DETAILS_BYTES = 256 * 1024
MAX_BUFFERED_REQUESTS = 3


def validate_json_value_limits(
    value: object,
    *,
    max_items: int,
    max_depth: int,
    max_serialized_bytes: int,
    label: str,
) -> None:
    stack: list[tuple[int, object, int]] = [(0, value, 1)]
    item_count = 0
    raw_string_bytes = 0

    while stack:
        frame_type, current, depth = stack.pop()
        if frame_type == 1:
            try:
                child = next(current)
            except StopIteration:
                continue
            stack.append((1, current, depth))
            stack.append((0, child, depth))
            continue
        if frame_type == 2:
            try:
                key, child = next(current)
            except StopIteration:
                continue
            if not isinstance(key, str):
                raise ValueError(f"{label} object keys must be strings.")
            raw_string_bytes += _utf8_length(key, label)
            if raw_string_bytes > max_serialized_bytes:
                raise ValueError(
                    f"{label} must not exceed {max_serialized_bytes} serialized bytes."
                )
            stack.append((2, current, depth))
            stack.append((0, child, depth))
            continue

        item_count += 1
        if item_count > max_items:
            raise ValueError(f"{label} must not contain more than {max_items} items.")
        if depth > max_depth:
            raise ValueError(f"{label} must not be nested more than {max_depth} levels.")

        if isinstance(current, dict):
            stack.append((2, iter(current.items()), depth + 1))
        elif isinstance(current, list):
            stack.append((1, iter(current), depth + 1))
        elif isinstance(current, str):
            raw_string_bytes += _utf8_length(current, label)
        elif current is None or isinstance(current, (bool, int)):
            pass
        elif isinstance(current, float) and math.isfinite(current):
            pass
        else:
            raise ValueError(f"{label} must contain only JSON-compatible values.")

        if raw_string_bytes > max_serialized_bytes:
            raise ValueError(
                f"{label} must not exceed {max_serialized_bytes} serialized bytes."
            )

    try:
        serialized_bytes = len(
            json.dumps(
                value,
                ensure_ascii=False,
                separators=(",", ":"),
                allow_nan=False,
            ).encode("utf-8")
        )
    except (TypeError, ValueError, RecursionError, OverflowError):
        raise ValueError(f"{label} must contain only JSON-compatible values.") from None

    if serialized_bytes > max_serialized_bytes:
        raise ValueError(
            f"{label} must not exceed {max_serialized_bytes} serialized bytes."
        )


def _utf8_length(value: str, label: str) -> int:
    try:
        return len(value.encode("utf-8"))
    except UnicodeEncodeError:
        raise ValueError(f"{label} must contain valid Unicode text.") from None


class RequestBodyLimitMiddleware:
    """Enforce a raw ASGI request-body limit before application parsing."""

    def __init__(
        self,
        app: ASGIApp,
        max_body_bytes: int = MAX_REQUEST_BODY_BYTES,
    ) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes
        self._buffer_slots = threading.BoundedSemaphore(MAX_BUFFERED_REQUESTS)

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        if self._is_protected_route(scope):
            auth_status = self._authorization_status(scope)
            if auth_status == 503:
                await self._send_unavailable(
                    send, detail=AUTHENTICATION_UNAVAILABLE_DETAIL
                )
                return
            if auth_status != 200:
                await self._send_unauthorized(send)
                return

        content_lengths = [
            value.strip()
            for name, value in scope.get("headers", [])
            if name.lower() == b"content-length"
        ]
        if any(self._exceeds_limit(value) for value in content_lengths):
            await self._send_too_large(send)
            return

        if self._is_bodyless_request(scope):
            # Cheap reads never occupy a buffering slot, so slow provider
            # calls or slow uploads cannot starve them.
            await self.app(scope, self._empty_body_receive(receive), send)
            return

        acquired_buffer_slot = self._buffer_slots.acquire(blocking=False)
        if not acquired_buffer_slot:
            await self._send_unavailable(send)
            return

        messages: list[Message] = []
        try:
            total_bytes = 0
            while True:
                message = await receive()
                if message["type"] != "http.request":
                    messages.append(message)
                    break

                body = message.get("body", b"")
                total_bytes += len(body)
                if total_bytes > self.max_body_bytes:
                    await self._send_too_large(send)
                    return

                messages.append(message)
                if not message.get("more_body", False):
                    break

            if (
                scope.get("method") == "POST"
                and scope.get("path", "").endswith("/process-audio")
            ):
                request_body = b"".join(
                    message.get("body", b"")
                    for message in messages
                    if message["type"] == "http.request"
                )
                if self._request_context_exceeds_limit(request_body):
                    await self._send_too_large(
                        send,
                        "Request context exceeds the maximum allowed size.",
                    )
                    return
                messages = [
                    {
                        "type": "http.request",
                        "body": request_body,
                        "more_body": False,
                    }
                ]

        finally:
            # The slot bounds concurrent body buffering only; it is released
            # before the application (and any slow provider call) runs.
            self._buffer_slots.release()

        message_index = 0

        async def replay_receive() -> Message:
            nonlocal message_index
            if message_index < len(messages):
                replayed_message = messages[message_index]
                message_index += 1
                return replayed_message
            return await receive()

        await self.app(scope, replay_receive, send)

    @staticmethod
    def _is_bodyless_request(scope: Scope) -> bool:
        if scope.get("method") not in {"GET", "HEAD", "OPTIONS"}:
            return False
        for name, value in scope.get("headers", []):
            lowered = name.lower()
            if lowered == b"transfer-encoding":
                return False
            if lowered == b"content-length" and value.strip().strip(b"0"):
                return False
        return True

    @staticmethod
    def _empty_body_receive(receive: Receive) -> Receive:
        delivered_empty_body = False

        async def receive_without_body() -> Message:
            nonlocal delivered_empty_body
            if not delivered_empty_body:
                delivered_empty_body = True
                return {"type": "http.request", "body": b"", "more_body": False}
            while True:
                message = await receive()
                if message["type"] != "http.request":
                    return message

        return receive_without_body

    @staticmethod
    def _is_protected_route(scope: Scope) -> bool:
        path = scope.get("path", "")
        normalized_path = path.rstrip("/") or "/"
        return (
            normalized_path in {"/chat", "/generate-message"}
            or path == "/api/call-sessions"
            or path.startswith("/api/call-sessions/")
        )

    @staticmethod
    def _authorization_status(scope: Scope) -> int:
        credentials = Headers(scope=scope).get("authorization", "")
        return bearer_authorization_status(credentials)

    def _exceeds_limit(self, value: bytes) -> bool:
        if not value or any(byte < ord("0") or byte > ord("9") for byte in value):
            return False
        normalized = value.lstrip(b"0") or b"0"
        limit = str(self.max_body_bytes).encode("ascii")
        return len(normalized) > len(limit) or (
            len(normalized) == len(limit) and normalized > limit
        )

    def _request_context_exceeds_limit(self, body: bytes) -> bool:
        try:
            payload = json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return False
        except RecursionError:
            return True

        if not isinstance(payload, dict) or payload.get("context") is None:
            return False
        try:
            validate_json_value_limits(
                payload["context"],
                max_items=MAX_REQUEST_CONTEXT_ITEMS,
                max_depth=MAX_REQUEST_CONTEXT_DEPTH,
                max_serialized_bytes=MAX_REQUEST_CONTEXT_BYTES,
                label="request context",
            )
        except ValueError:
            return True
        return False

    async def _send_too_large(
        self,
        send: Send,
        detail: str = "Request body must not exceed 32 MiB.",
    ) -> None:
        body = json.dumps(
            {"detail": detail},
            separators=(",", ":"),
        ).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})

    async def _send_unauthorized(self, send: Send) -> None:
        body = b'{"detail":"Unauthorized."}'
        await send(
            {
                "type": "http.response.start",
                "status": 401,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                    (b"www-authenticate", b"Bearer"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})

    async def _send_unavailable(
        self,
        send: Send,
        detail: str = "Request capacity is temporarily unavailable.",
    ) -> None:
        body = json.dumps({"detail": detail}, separators=(",", ":")).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": 503,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                    (b"retry-after", b"1"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
