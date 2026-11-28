import asyncio
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.request_limits import RequestBodyLimitMiddleware


class Phase5AuthGateTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app, raise_server_exceptions=False)
        self.valid_settings = {
            "ECHOAGENT_AUTH_MODE": "legacy-single-user",
            "ECHOAGENT_ENVIRONMENT": "development",
            "ECHOAGENT_CALL_HISTORY_TOKEN": "dev-test-token",
        }

    def request_with_auth_settings(self, method, path, *, settings, **kwargs):
        with patch.dict(os.environ, settings, clear=True):
            return self.client.request(method, path, **kwargs)

    def test_development_legacy_token_is_accepted_and_invalid_token_rejected(self):
        with (
            patch.dict(os.environ, self.valid_settings, clear=True),
            patch("app.main.ask_echo", return_value="hello"),
        ):
            accepted = self.client.post(
                "/chat",
                json={"message": "hello"},
                headers={"Authorization": "Bearer dev-test-token"},
            )
            rejected = self.client.post(
                "/chat",
                json={"message": "hello"},
                headers={"Authorization": "Bearer wrong-token"},
            )

        self.assertEqual(accepted.status_code, 200, accepted.text)
        self.assertEqual(rejected.status_code, 401, rejected.text)

    def test_root_remains_public(self):
        with patch.dict(os.environ, {}, clear=True):
            response = self.client.get("/")

        self.assertEqual(response.status_code, 200)

    def test_legacy_token_is_unavailable_outside_development(self):
        settings = {**self.valid_settings, "ECHOAGENT_ENVIRONMENT": "production"}
        response = self.request_with_auth_settings(
            "GET",
            "/api/call-sessions",
            settings=settings,
            headers={"Authorization": "Bearer dev-test-token"},
        )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": "Authentication is unavailable."})

    def test_disabled_and_unsupported_modes_fail_closed(self):
        configurations = (
            (
                "disabled",
                {**self.valid_settings, "ECHOAGENT_AUTH_MODE": "disabled"},
            ),
            ("unsupported", {**self.valid_settings, "ECHOAGENT_AUTH_MODE": "oidc"}),
            (
                "missing-token",
                {
                    "ECHOAGENT_AUTH_MODE": "legacy-single-user",
                    "ECHOAGENT_ENVIRONMENT": "development",
                },
            ),
        )
        for label, settings in configurations:
            with self.subTest(configuration=label):
                response = self.request_with_auth_settings(
                    "GET",
                    "/api/call-sessions",
                    settings=settings,
                    headers={"Authorization": "Bearer dev-test-token"},
                )
                self.assertEqual(response.status_code, 503)
                self.assertEqual(
                    response.json(),
                    {"detail": "Authentication is unavailable."},
                )

    def test_protected_body_routes_reject_before_reading_body(self):
        async def verify_route(path):
            received = []
            sent = []

            async def receive():
                received.append(True)
                return {"type": "http.request", "body": b"request body"}

            async def send(message):
                sent.append(message)

            middleware = RequestBodyLimitMiddleware(app, max_body_bytes=1024)
            scope = {
                "type": "http",
                "asgi": {"version": "3.0"},
                "http_version": "1.1",
                "method": "POST",
                "scheme": "http",
                "path": path,
                "raw_path": path.encode("ascii"),
                "query_string": b"",
                "headers": [],
                "server": ("testserver", 80),
                "client": ("testclient", 1234),
            }
            await middleware(scope, receive, send)
            return received, sent

        async def run_checks():
            with patch.dict(os.environ, self.valid_settings, clear=True):
                return [
                    await verify_route(path)
                    for path in (
                        "/chat",
                        "/chat/",
                        "/generate-message",
                        "/generate-message/",
                        "/api/call-sessions",
                    )
                ]

        results = asyncio.run(run_checks())
        for received, sent in results:
            self.assertEqual(received, [])
            self.assertEqual(sent[0]["status"], 401)

    def test_invalid_body_value_is_not_reflected(self):
        sentinel = "invalid-body-secret-sentinel"
        with patch.dict(os.environ, self.valid_settings, clear=True):
            response = self.client.post(
                "/chat",
                json={"message": {"value": sentinel}},
                headers={"Authorization": "Bearer dev-test-token"},
            )

        self.assertEqual(response.status_code, 422)
        self.assertNotIn(sentinel, response.text)
        details = response.json()["detail"]
        self.assertTrue(details)
        self.assertTrue(
            all(
                set(error) == {"loc", "msg", "type"}
                and error["msg"] == "Invalid request."
                for error in details
            )
        )
