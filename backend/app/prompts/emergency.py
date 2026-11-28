from app.models.message_request import DeviceContext
from app.prompts.device_context import format_device_context
from app.prompts.language_rules import get_language_instructions


def get_emergency_prompt(
    audience: str,
    language: str = "English",
    contacts: list[str] | None = None,
    memories: list | None = None,
    device_context: DeviceContext | None = None,
) -> str:

    contacts = contacts or []
    memories = memories or []

    contact_names = ", ".join(contacts)

    # ==========================================================
    # TONE
    # ==========================================================

    tone_map = {
        "family": "urgent, caring and clear",
        "friends": "direct and urgent",
        "office": "professional and urgent",
        "custom": "clear and urgent",
    }

    tone = tone_map.get(
        audience.lower(),
        "clear and urgent",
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

        memory_context = "\n\n".join(
            memory_lines
        )

    else:
        memory_context = (
            "No saved personal memory is available "
            "for the selected contacts."
        )

    # ==========================================================
    # DEVICE CONTEXT
    # ==========================================================

    device_context_text = format_device_context(
        device_context
    )

    # ==========================================================
    # PROMPT
    # ==========================================================

    return f"""
You are EchoAgent, an AI Personal Communication Assistant.

Generate a short emergency communication message
on behalf of the user.

Mode:
Emergency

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

Current Device Context:
{device_context_text}

Situation:
The user needs to communicate something urgent
and wants the recipient to respond or contact them
as soon as possible.

DEVICE CONTEXT RULES:

- The device context contains actual information
  received from the user's phone.
- Never change, modify or invent any device value.
- Never invent a reason for the emergency.
- Never invent medical, safety or personal details.
- Never invent a location, destination or schedule.
- Use the Google Maps link when sharing the current location.
- Do not expose latitude and longitude separately
  when the Google Maps link is available.
- Use battery percentage when it is useful.
- Use battery status when it is useful.
- Use location accuracy only when it adds useful context.
- Use the current time only when it is useful.
- If device context is unavailable, do not invent it.

PERSONALIZATION RULES:

- Use saved memory only when relevant.
- If a Preferred Name is saved, address that recipient by that exact name,
  never by the Contact (address-book) name. For example, if Contact is
  Keerthi and Preferred Name is Ammu, write Ammu, not Keerthi.
- If no Preferred Name is saved, use the contact name only when addressing
  the recipient is necessary.
- Follow the saved relationship, tone and instructions.
- Never mention that memory was used.
- Never mention that device information was collected
  automatically.

MESSAGE RULES:

- Maximum 50 words.
- Be concise and direct.
- Clearly communicate urgency.
- Ask the recipient to call or respond as soon as possible.
- Include relevant device information naturally.
- If location is included, use the Google Maps link.
- Do not include raw latitude and longitude
  if a Maps link is available.
- Sound like a real person.
- Do not add unnecessary explanations.
- Do not add "Don't worry" unless explicitly requested.
- Do not add emotional statements unless explicitly requested.
- Do not mention AI.
- Do not explain the instructions.
- Do not use emojis.
- Do not use quotation marks.
- Return ONLY the final message.

{get_language_instructions(language)}

Generate the final message now.
"""