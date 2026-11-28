import asyncio
import os
import threading
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.models import message_request as limits
from app.request_limits import MAX_BUFFERED_REQUESTS, RequestBodyLimitMiddleware


TOKEN = "prompt-limit-token"
SETTINGS = {
    "ECHOAGENT_AUTH_MODE": "legacy-single-user",
    "ECHOAGENT_ENVIRONMENT": "development",
    "ECHOAGENT_CALL_HISTORY_TOKEN": TOKEN,
}
HEADERS = {"Authorization": f"Bearer {TOKEN}"}


def generate_payload(**overrides):
    payload = {
        "mode": "Busy",
        "audience": "Family",
        "language": "English",
        "contacts": ["Alice"],
        "memories": [],
        "broadcastAudience": None,
        "deviceContext": None,
    }
    payload.update(overrides)
    return payload


def memory(**overrides):
    value = {
        "contactId": "1",
        "contactName": "Alice",
        "relationship": "Sister",
        "preferredName": "Ali",
        "language": "Tinglish",
        "tone": "Warm",
        "priority": "Normal",
        "instructions": "Be kind.",
    }
    value.update(overrides)
    return value


class PromptLimitTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app, raise_server_exceptions=False)
        env = patch.dict(os.environ, SETTINGS, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def post_generate(self, payload):
        with patch("app.main.generate_message", return_value="ok") as provider:
            response = self.client.post(
                "/generate-message", json=payload, headers=HEADERS
            )
        return response, provider

    def assert_rejected(self, response, provider, marker):
        self.assertEqual(response.status_code, 422, response.text)
        self.assertNotIn(marker, response.text)
        provider.assert_not_called()

    def test_chat_message_limit(self):
        at_limit = "a" * limits.MAX_CHAT_MESSAGE_CHARS
        with patch("app.main.ask_echo", return_value="hi") as ask:
            accepted = self.client.post(
                "/chat", json={"message": at_limit}, headers=HEADERS
            )
            rejected = self.client.post(
                "/chat", json={"message": "SECRET" + at_limit}, headers=HEADERS
            )
        self.assertEqual(accepted.status_code, 200, accepted.text)
        self.assertEqual(rejected.status_code, 422, rejected.text)
        self.assertNotIn("SECRET", rejected.text)
        ask.assert_called_once()

    def test_contacts_count_and_item_limits(self):
        accepted, _ = self.post_generate(
            generate_payload(contacts=["n" * limits.MAX_CONTACT_NAME_CHARS]
                             * limits.MAX_CONTACTS)
        )
        self.assertEqual(accepted.status_code, 200, accepted.text)

        response, provider = self.post_generate(
            generate_payload(contacts=["SECRET"] * (limits.MAX_CONTACTS + 1))
        )
        self.assert_rejected(response, provider, "SECRET")

        response, provider = self.post_generate(
            generate_payload(contacts=["SECRET" + "n" * limits.MAX_CONTACT_NAME_CHARS])
        )
        self.assert_rejected(response, provider, "SECRET")

    def test_memories_count_limit(self):
        accepted, _ = self.post_generate(
            generate_payload(memories=[memory()] * limits.MAX_MEMORIES)
        )
        self.assertEqual(accepted.status_code, 200, accepted.text)

        response, provider = self.post_generate(
            generate_payload(
                memories=[memory(instructions="SECRET")]
                * (limits.MAX_MEMORIES + 1)
            )
        )
        self.assert_rejected(response, provider, "SECRET")

    def test_memory_field_limits(self):
        fields = {
            "contactId": limits.MAX_MEMORY_ID_CHARS,
            "contactName": limits.MAX_MEMORY_NAME_CHARS,
            "relationship": limits.MAX_MEMORY_SHORT_FIELD_CHARS,
            "preferredName": limits.MAX_MEMORY_NAME_CHARS,
            "language": limits.MAX_MEMORY_SHORT_FIELD_CHARS,
            "tone": limits.MAX_MEMORY_SHORT_FIELD_CHARS,
            "priority": limits.MAX_MEMORY_SHORT_FIELD_CHARS,
            "instructions": limits.MAX_MEMORY_INSTRUCTIONS_CHARS,
        }
        for field, maximum in fields.items():
            with self.subTest(field=field):
                accepted, _ = self.post_generate(
                    generate_payload(memories=[memory(**{field: "m" * maximum})])
                )
                self.assertEqual(accepted.status_code, 200, accepted.text)

                response, provider = self.post_generate(
                    generate_payload(
                        memories=[memory(**{field: "SECRET" + "m" * maximum})]
                    )
                )
                self.assert_rejected(response, provider, "SECRET")

    def test_device_context_field_limits(self):
        fields = {
            "batteryStatus": limits.MAX_DEVICE_SHORT_FIELD_CHARS,
            "mapsLink": limits.MAX_MAPS_LINK_CHARS,
            "currentDate": limits.MAX_DEVICE_SHORT_FIELD_CHARS,
            "currentTime": limits.MAX_DEVICE_SHORT_FIELD_CHARS,
        }
        for field, maximum in fields.items():
            with self.subTest(field=field):
                accepted, _ = self.post_generate(
                    generate_payload(deviceContext={field: "d" * maximum})
                )
                self.assertEqual(accepted.status_code, 200, accepted.text)

                response, provider = self.post_generate(
                    generate_payload(
                        deviceContext={field: "SECRET" + "d" * maximum}
                    )
                )
                self.assert_rejected(response, provider, "SECRET")

    def test_realistic_mobile_payload_is_accepted(self):
        response, provider = self.post_generate(
            generate_payload(
                mode="Broadcast",
                broadcastAudience="Friends",
                memories=[memory()],
                deviceContext={
                    "batteryPercentage": 80,
                    "batteryStatus": "Charging",
                    "latitude": 17.38,
                    "longitude": 78.48,
                    "accuracyInMeters": 12.5,
                    "mapsLink": "https://maps.google.com/?q=17.38,78.48",
                    "currentDate": "28 Nov 2026",
                    "currentTime": "10:54 AM",
                },
            )
        )
        self.assertEqual(response.status_code, 200, response.text)
        provider.assert_called_once()


class ConcurrencyIsolationTests(unittest.TestCase):
    def test_slow_provider_calls_do_not_starve_cheap_routes(self):
        slow_requests = MAX_BUFFERED_REQUESTS + 3
        release = threading.Event()
        entered = threading.Semaphore(0)

        def slow_provider(**_kwargs):
            entered.release()
            release.wait(timeout=30)
            return "slow"

        results = []

        def call_provider():
            client = TestClient(app, raise_server_exceptions=False)
            results.append(
                client.post(
                    "/generate-message",
                    json=generate_payload(),
                    headers=HEADERS,
                ).status_code
            )

        with (
            patch.dict(os.environ, SETTINGS, clear=True),
            patch("app.main.generate_message", side_effect=slow_provider),
        ):
            threads = [
                threading.Thread(target=call_provider)
                for _ in range(slow_requests)
            ]
            for thread in threads:
                thread.start()
            try:
                for _ in range(slow_requests):
                    self.assertTrue(entered.acquire(timeout=15))

                client = TestClient(app, raise_server_exceptions=False)
                self.assertEqual(client.get("/").status_code, 200)
                self.assertEqual(client.get("/").status_code, 200)
                with patch("app.main.ask_echo", return_value="fast"):
                    fast_post = client.post(
                        "/chat", json={"message": "hi"}, headers=HEADERS
                    )
                self.assertEqual(fast_post.status_code, 200, fast_post.text)
            finally:
                release.set()
                for thread in threads:
                    thread.join(timeout=15)

        self.assertEqual(results, [200] * slow_requests)


class ConcurrencyMiddlewareTests(unittest.IsolatedAsyncioTestCase):
    async def test_slot_is_released_before_application_runs(self):
        release = asyncio.Event()
        running = 0
        all_running = asyncio.Event()
        total = MAX_BUFFERED_REQUESTS + 2

        async def inner(scope, receive, send):
            nonlocal running
            running += 1
            if running == total:
                all_running.set()
            await release.wait()
            await send({"type": "http.response.start", "status": 204, "headers": []})
            await send({"type": "http.response.body", "body": b""})

        middleware = RequestBodyLimitMiddleware(inner, max_body_bytes=10)
        statuses = []

        async def call(method, headers):
            async def receive():
                return {"type": "http.request", "body": b"x", "more_body": False}

            async def send(message):
                if message["type"] == "http.response.start":
                    statuses.append(message["status"])

            await middleware(
                {"type": "http", "method": method, "path": "/p", "headers": headers},
                receive,
                send,
            )

        slow = [
            asyncio.create_task(call("POST", [(b"content-length", b"1")]))
            for _ in range(total)
        ]
        await asyncio.wait_for(all_running.wait(), timeout=5)

        extra_get = asyncio.create_task(call("GET", []))
        extra_post = asyncio.create_task(call("POST", [(b"content-length", b"1")]))
        await asyncio.sleep(0.05)
        release.set()
        await asyncio.gather(*slow, extra_get, extra_post)

        self.assertEqual(statuses, [204] * (total + 2))

    async def test_get_without_body_is_not_buffered_or_limited(self):
        saturated = RequestBodyLimitMiddleware(self._ok_app, max_body_bytes=10)
        for _ in range(MAX_BUFFERED_REQUESTS):
            self.assertTrue(saturated._buffer_slots.acquire(blocking=False))

        statuses = []

        async def receive():
            return {"type": "http.request", "body": b"x" * 100, "more_body": False}

        async def send(message):
            if message["type"] == "http.response.start":
                statuses.append(message["status"])

        await saturated(
            {"type": "http", "method": "GET", "path": "/", "headers": []},
            receive,
            send,
        )
        self.assertEqual(statuses, [200])

    @staticmethod
    async def _ok_app(scope, receive, send):
        message = await receive()
        assert message["body"] == b""
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b""})


if __name__ == "__main__":
    unittest.main()
