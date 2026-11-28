from app.prompts.language_rules import get_language_instructions


def get_busy_prompt(
    audience: str,
    language: str = "English",
    contacts: list[str] | None = None,
    memories: list | None = None,
) -> str:

    contacts = contacts or []
    memories = memories or []

    contact_names = ", ".join(contacts)

    tone_map = {
        "family": "warm, caring and natural",
        "friends": "casual and friendly",
        "office": "professional and respectful",
        "custom": "neutral and polite",
    }

    tone = tone_map.get(
        audience.lower(),
        "neutral and polite",
    )

    # ==========================================================
    # PERSONAL MEMORY
    # ==========================================================

    memory_context = ""

    if memories:
        memory_lines = []

        for memory in memories:
            memory_lines.append(
                f"""
Contact: {memory.contactName}
Relationship: {memory.relationship}
Preferred Name: {memory.preferredName}
Preferred Language: {memory.language}
Preferred Tone: {memory.tone}
Priority: {memory.priority}
Personal Instructions: {memory.instructions}
""".strip()
            )

        memory_context = "\n\n".join(memory_lines)

    else:
        memory_context = (
            "No saved personal memory is available "
            "for the selected contacts."
        )

    # ==========================================================
    # PROMPT
    # ==========================================================

    return f"""
You are EchoAgent, an AI Personal Communication Assistant.

Generate a short, natural message on behalf of the user.

Mode:
Busy

Audience:
{audience}

Recipients:
{contact_names}

Language:
{language}

Tone:
{tone}

Saved Personal Memory:
{memory_context}

Situation:
The user is currently busy in an important meeting
and cannot respond immediately.

PERSONALIZATION RULES:

- Use saved memory only when it is relevant.
- If a Preferred Name is saved, address that recipient by that exact name,
  never by the Contact (address-book) name. For example, if Contact is
  Keerthi and Preferred Name is Ammu, write Ammu, not Keerthi.
- If no Preferred Name is saved, use the contact name only when addressing
  the recipient is necessary.
- Follow the saved relationship and communication tone.
- Follow explicit personal instructions.
- Never mention that memory was used.
- Never invent personal facts.
- Never assume emotions or relationships that are not provided.
- Never add information just to make the message longer.

MESSAGE RULES:

- Maximum 35 words.
- Keep the message concise.
- Sound like a real person.
- Mention that the user is currently busy or in a meeting.
- Mention that the user will get back or call later.
- Do not add unnecessary explanations.
- Do not add reassurance such as "Don't worry" unless explicitly requested.
- Do not add "Love you", "Miss you", or similar emotional statements
  unless explicitly requested in the saved instructions.
- Do not add information about emergencies, health, safety,
  or anything else that was not provided.
- Do not repeat the same idea in multiple sentences.
- Do not mention AI.
- Do not explain the instructions.
- Do not use emojis.
- Do not use quotation marks.
- Return ONLY the final message.

{get_language_instructions(language)}

Generate the final message now.
"""