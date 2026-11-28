from enum import Enum
from typing import Annotated

from pydantic import BaseModel, Field, model_validator


# ==========================================================
# Language
# ==========================================================

class Language(str, Enum):
    ENGLISH = "English"
    TELUGU = "Telugu"
    TINGLISH = "Tinglish"
    HINDI = "Hindi"


# ==========================================================
# Existing Audience
# ==========================================================

class Audience(str, Enum):
    FAMILY = "Family"
    FRIENDS = "Friends"
    OFFICE = "Office"
    CUSTOM = "Custom"


# ==========================================================
# Broadcast Audience
# ==========================================================

class BroadcastAudience(str, Enum):
    PERSONAL = "Personal"
    FRIENDS = "Friends"
    PROFESSIONAL = "Professional"


# ==========================================================
# Mode
# ==========================================================

class Mode(str, Enum):
    BUSY = "Busy"
    EMERGENCY = "Emergency"
    TRAVEL = "Travel"
    HOSPITAL = "Hospital"
    BROADCAST = "Broadcast"


# ==========================================================
# Prompt Size Limits
# ==========================================================

MAX_CHAT_MESSAGE_CHARS = 4_000
MAX_CONTACTS = 300
MAX_CONTACT_NAME_CHARS = 200
MAX_MEMORIES = 300
MAX_MEMORY_ID_CHARS = 128
MAX_MEMORY_NAME_CHARS = 200
MAX_MEMORY_SHORT_FIELD_CHARS = 100
MAX_MEMORY_INSTRUCTIONS_CHARS = 2_000
MAX_DEVICE_SHORT_FIELD_CHARS = 100
MAX_MAPS_LINK_CHARS = 2_048


# ==========================================================
# Contact Memory
# ==========================================================

class ContactMemory(BaseModel):
    contactId: str = Field(default="", max_length=MAX_MEMORY_ID_CHARS)
    contactName: str = Field(default="", max_length=MAX_MEMORY_NAME_CHARS)
    relationship: str = Field(
        default="", max_length=MAX_MEMORY_SHORT_FIELD_CHARS
    )
    preferredName: str = Field(default="", max_length=MAX_MEMORY_NAME_CHARS)
    language: str = Field(
        default="Tinglish", max_length=MAX_MEMORY_SHORT_FIELD_CHARS
    )
    tone: str = Field(default="Warm", max_length=MAX_MEMORY_SHORT_FIELD_CHARS)
    priority: str = Field(
        default="Normal", max_length=MAX_MEMORY_SHORT_FIELD_CHARS
    )
    instructions: str = Field(
        default="", max_length=MAX_MEMORY_INSTRUCTIONS_CHARS
    )


# ==========================================================
# Device Context
# ==========================================================

class DeviceContext(BaseModel):
    batteryPercentage: int | None = None

    batteryStatus: str = Field(
        default="", max_length=MAX_DEVICE_SHORT_FIELD_CHARS
    )

    latitude: float | None = None
    longitude: float | None = None

    accuracyInMeters: float | None = None

    mapsLink: str = Field(default="", max_length=MAX_MAPS_LINK_CHARS)

    currentDate: str = Field(
        default="", max_length=MAX_DEVICE_SHORT_FIELD_CHARS
    )
    currentTime: str = Field(
        default="", max_length=MAX_DEVICE_SHORT_FIELD_CHARS
    )


# ==========================================================
# Message Request
# ==========================================================

class MessageRequest(BaseModel):

    # --------------------------------------------------------
    # Mode
    # --------------------------------------------------------

    mode: Mode

    # --------------------------------------------------------
    # Existing Audience
    #
    # Used by:
    # Busy
    # Emergency
    # Travel
    # --------------------------------------------------------

    audience: Audience = Audience.CUSTOM

    # --------------------------------------------------------
    # Broadcast Audience
    #
    # Used only when:
    #
    # mode == Broadcast
    #
    # Values:
    # Personal
    # Friends
    # Professional
    # --------------------------------------------------------

    broadcastAudience: BroadcastAudience | None = None

    # --------------------------------------------------------
    # Language
    # --------------------------------------------------------

    language: Language = Language.ENGLISH

    # --------------------------------------------------------
    # Contacts
    # --------------------------------------------------------

    contacts: list[
        Annotated[str, Field(max_length=MAX_CONTACT_NAME_CHARS)]
    ] = Field(
        default_factory=list,
        max_length=MAX_CONTACTS,
    )

    # --------------------------------------------------------
    # Contact Memories
    # --------------------------------------------------------

    memories: list[ContactMemory] = Field(
        default_factory=list,
        max_length=MAX_MEMORIES,
    )

    # --------------------------------------------------------
    # Device Context
    # --------------------------------------------------------

    deviceContext: DeviceContext | None = None

    @model_validator(mode="after")
    def validate_broadcast_audience(self):
        if self.mode is Mode.BROADCAST and self.broadcastAudience is None:
            raise ValueError(
                "broadcastAudience is required when mode is Broadcast."
            )
        return self
