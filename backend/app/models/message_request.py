from enum import Enum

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
# Contact Memory
# ==========================================================

class ContactMemory(BaseModel):
    contactId: str = ""
    contactName: str = ""
    relationship: str = ""
    preferredName: str = ""
    language: str = "Tinglish"
    tone: str = "Warm"
    priority: str = "Normal"
    instructions: str = ""


# ==========================================================
# Device Context
# ==========================================================

class DeviceContext(BaseModel):
    batteryPercentage: int | None = None

    batteryStatus: str = ""

    latitude: float | None = None
    longitude: float | None = None

    accuracyInMeters: float | None = None

    mapsLink: str = ""

    currentDate: str = ""
    currentTime: str = ""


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

    contacts: list[str] = Field(
        default_factory=list
    )

    # --------------------------------------------------------
    # Contact Memories
    # --------------------------------------------------------

    memories: list[ContactMemory] = Field(
        default_factory=list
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
