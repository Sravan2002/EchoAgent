import unittest

from app.prompts.broadcast import get_broadcast_prompt
from app.prompts.busy import get_busy_prompt
from app.prompts.emergency import get_emergency_prompt
from app.prompts.hospital import get_hospital_prompt
from app.prompts.language_rules import get_language_instructions
from app.prompts.travel import get_travel_prompt


class LanguageRulesTests(unittest.TestCase):
    def test_tinglish_requires_romanized_telugu_for_every_mode(self):
        prompts = [
            get_busy_prompt("Family", "Tinglish", ["Keerthi"]),
            get_emergency_prompt("Family", "Tinglish", ["Keerthi"]),
            get_travel_prompt("Family", "Tinglish", ["Keerthi"]),
            get_hospital_prompt("Family", "Tinglish", ["Keerthi"]),
            get_broadcast_prompt("Personal", "Tinglish", ["Keerthi"]),
        ]

        for prompt in prompts:
            with self.subTest(mode=prompt.split("Mode:\n")[1].splitlines()[0]):
                self.assertIn("English-only output is incorrect.", prompt)
                self.assertIn(
                    "Nenu ippudu busy ga unnanu.",
                    prompt,
                )
                self.assertIn(
                    "takes priority over saved-memory language preferences",
                    prompt,
                )

    def test_other_language_guidance_is_explicit(self):
        self.assertIn(
            "natural conversational Telugu script",
            get_language_instructions("Telugu"),
        )
        self.assertIn(
            "natural conversational Hindi using Devanagari",
            get_language_instructions("Hindi"),
        )
        self.assertIn(
            "natural conversational English",
            get_language_instructions("English"),
        )


if __name__ == "__main__":
    unittest.main()
