import unittest
from unittest.mock import patch

import httpx
from fastapi import HTTPException
from openai import RateLimitError

from app.main import generate_ai_message
from app.models.message_request import Language, MessageRequest, Mode


class ProviderRateLimitTests(unittest.TestCase):
    def test_generation_returns_clear_unavailable_response_on_provider_429(self):
        response = httpx.Response(
            429,
            request=httpx.Request("POST", "https://provider.test/chat"),
        )
        rate_limit_error = RateLimitError(
            "Provider temporarily rate-limited",
            response=response,
            body={"error": {"code": 429}},
        )
        request = MessageRequest(
            mode=Mode.BUSY,
            language=Language.TINGLISH,
        )

        with patch("app.main.generate_message", side_effect=rate_limit_error):
            with self.assertRaises(HTTPException) as raised:
                generate_ai_message(request)

        self.assertEqual(raised.exception.status_code, 503)
        self.assertIn("temporarily busy", raised.exception.detail)
        self.assertNotIn("temporarily rate-limited", raised.exception.detail)


if __name__ == "__main__":
    unittest.main()
