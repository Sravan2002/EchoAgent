import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.models.message_request import (
    Audience,
    BroadcastAudience,
    ContactMemory,
    Language,
    Mode,
)
from app.services.chat_service import generate_message
from app.services.personalization_service import apply_preferred_names


def memory(
    contact_name: str = "Keerthi",
    preferred_name: str = "Ammu",
) -> ContactMemory:
    return ContactMemory(
        contactId="contact-1",
        contactName=contact_name,
        preferredName=preferred_name,
        language="Tinglish",
        tone="Warm",
    )


class ContactPreferredNameTests(unittest.TestCase):
    def test_replaces_saved_contact_name_with_preferred_name(self):
        self.assertEqual(
            apply_preferred_names(
                "Keerthi, nenu busy ga unnanu.",
                [memory()],
            ),
            "Ammu, nenu busy ga unnanu.",
        )

    def test_replacement_is_case_insensitive_and_does_not_match_part_of_a_name(self):
        self.assertEqual(
            apply_preferred_names(
                "KEERTHI, Keerthika ki message pampu.",
                [memory()],
            ),
            "Ammu, Keerthika ki message pampu.",
        )

    def test_conflicting_aliases_for_same_contact_name_are_not_guessed(self):
        self.assertEqual(
            apply_preferred_names(
                "Keerthi, call me.",
                [memory(preferred_name="Ammu"), memory(preferred_name="Kiki")],
            ),
            "Keerthi, call me.",
        )

    def test_generated_messages_use_preferred_name_in_each_individual_mode(self):
        generated = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content="Keerthi, nenu call chestanu.")
                )
            ]
        )

        for mode in (
            Mode.BUSY,
            Mode.EMERGENCY,
            Mode.TRAVEL,
            Mode.HOSPITAL,
        ):
            with self.subTest(mode=mode.value):
                with patch(
                    "app.services.chat_service.client.chat.completions.create",
                    return_value=generated,
                ) as create:
                    result = generate_message(
                        mode=mode,
                        audience=Audience.FAMILY,
                        language=Language.TINGLISH,
                        contacts=["Keerthi"],
                        memories=[memory()],
                    )

                self.assertEqual(result, "Ammu, nenu call chestanu.")
                prompt = create.call_args.kwargs["messages"][0]["content"]
                self.assertIn("Preferred Name is saved", prompt)
                self.assertIn("write Ammu, not Keerthi", prompt)

    def test_broadcast_keeps_group_message_names_unchanged(self):
        generated = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content="Keerthi and friends, hello.")
                )
            ]
        )

        with patch(
            "app.services.chat_service.client.chat.completions.create",
            return_value=generated,
        ):
            result = generate_message(
                mode=Mode.BROADCAST,
                audience=Audience.CUSTOM,
                language=Language.TINGLISH,
                contacts=["Keerthi"],
                memories=[memory()],
                broadcast_audience=BroadcastAudience.PERSONAL,
            )

        self.assertEqual(result, "Keerthi and friends, hello.")


if __name__ == "__main__":
    unittest.main()
