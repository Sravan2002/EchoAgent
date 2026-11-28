import os

from dotenv import load_dotenv


load_dotenv()

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_BASE_URL = os.getenv("OPENROUTER_BASE_URL")
MODEL_NAME = os.getenv("MODEL_NAME")

# Optional real call-audio transcription provider. Many OpenRouter-style
# proxies only implement chat completions, not Whisper-style audio
# transcription, so this is deliberately a *separate* key/URL from the chat
# settings above rather than silently reusing OPENROUTER_API_KEY for an
# endpoint that may not support it. If unset, these fall back to the
# OPENROUTER_* chat settings so a single OpenAI-compatible deployment that
# does support transcription can still be used without duplicate config.
ECHOAGENT_TRANSCRIBE_API_KEY = os.getenv("ECHOAGENT_TRANSCRIBE_API_KEY") or OPENROUTER_API_KEY
ECHOAGENT_TRANSCRIBE_BASE_URL = (
    os.getenv("ECHOAGENT_TRANSCRIBE_BASE_URL") or OPENROUTER_BASE_URL
)
ECHOAGENT_TRANSCRIBE_MODEL = os.getenv("ECHOAGENT_TRANSCRIBE_MODEL", "whisper-1")

# Feature flag: when "true", and the transcription provider's required
# configuration is present, app.main wires a real CallPipeline into
# app.state.call_pipeline at startup. Off by default; the processing route
# returns 503 until this is enabled and configured.
ECHOAGENT_ENABLE_CALL_PROCESSING = (
    os.getenv("ECHOAGENT_ENABLE_CALL_PROCESSING", "").strip().lower() == "true"
)
