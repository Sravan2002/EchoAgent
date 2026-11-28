import logging

from openai import OpenAI

from app.config import (
    OPENROUTER_API_KEY,
    OPENROUTER_BASE_URL,
    MODEL_NAME,
)

from app.models.message_request import (
    Mode,
    Audience,
    Language,
    ContactMemory,
    DeviceContext,
    BroadcastAudience,
)

from app.prompts.busy import get_busy_prompt
from app.prompts.emergency import get_emergency_prompt
from app.prompts.travel import get_travel_prompt
from app.prompts.broadcast import get_broadcast_prompt
from app.prompts.hospital import get_hospital_prompt
from app.services.personalization_service import apply_preferred_names


logger = logging.getLogger(__name__)

client = OpenAI(
    api_key=OPENROUTER_API_KEY,
    base_url=OPENROUTER_BASE_URL,
)


# ==========================================================
# Developer Chat
# ==========================================================

def ask_echo(message: str) -> str:

    logger.info("Developer chat request received.")

    response = client.chat.completions.create(
        model=MODEL_NAME,
        max_tokens=200,
        temperature=0.7,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are EchoAgent, "
                    "a smart personal AI assistant."
                ),
            },
            {
                "role": "user",
                "content": message,
            },
        ],
    )

    logger.info("Developer chat response received.")

    return response.choices[0].message.content


# ==========================================================
# EchoAgent Communication Engine
# ==========================================================

def generate_message(
    mode: Mode,
    audience: Audience,
    language: Language,
    contacts: list[str],
    memories: list[ContactMemory],
    device_context: DeviceContext | None = None,
    broadcast_audience: BroadcastAudience | None = None,
) -> str:

    logger.info("Message generation request received.")

    # ======================================================
    # Busy Mode
    # ======================================================

    if mode == Mode.BUSY:

        prompt = get_busy_prompt(
            audience=audience.value,
            language=language.value,
            contacts=contacts,
            memories=memories,
        )

    # ======================================================
    # Emergency Mode
    # ======================================================

    elif mode == Mode.EMERGENCY:

        prompt = get_emergency_prompt(
            audience=audience.value,
            language=language.value,
            contacts=contacts,
            memories=memories,
            device_context=device_context,
        )

    # ======================================================
    # Travel Mode
    # ======================================================

    elif mode == Mode.TRAVEL:

        prompt = get_travel_prompt(
            audience=audience.value,
            language=language.value,
            contacts=contacts,
            memories=memories,
            device_context=device_context,
        )

    # ======================================================
    # Broadcast Mode
    # ======================================================

    elif mode == Mode.BROADCAST:

        if broadcast_audience is None:

            raise ValueError(
                "Broadcast audience is required "
                "for Broadcast mode."
            )

        prompt = get_broadcast_prompt(
            audience=broadcast_audience.value,
            language=language.value,
            contacts=contacts,
            memories=memories,
        )

    elif mode == Mode.HOSPITAL:

        prompt = get_hospital_prompt(
        audience=audience.value,
        language=language.value,
        contacts=contacts,
        memories=memories,
        device_context=device_context,
    )

    # ======================================================
    # Other Modes
    # ======================================================

    else:

        raise ValueError(
            f"{mode.value} mode is not implemented yet."
        )

    # ======================================================
    # LLM Call
    # ======================================================

    response = client.chat.completions.create(
        model=MODEL_NAME,
        max_tokens=100,
        temperature=0.5,
        messages=[
            {
                "role": "system",
                "content": prompt,
            }
        ],
    )

    logger.info("Message generation response received.")

    message = response.choices[0].message.content or ""
    if mode != Mode.BROADCAST:
        message = apply_preferred_names(message, memories)

    return message