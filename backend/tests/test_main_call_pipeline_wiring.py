"""Tests for app.main's optional, off-by-default real call-pipeline wiring.

Reloads `app.config` and `app.main` under a patched environment to exercise
the startup wiring in isolation, then restores both modules to their
original state. Other test modules bind their own `app` reference from
`app.main` at collection time, so this reload does not affect them.

Environment overrides use an explicit empty string (not a popped/missing
key) to represent "unset", because `app.config` calls `load_dotenv()` with
its default `override=False`: if a key were actually absent from
`os.environ`, a developer's local `.env` file could re-populate it with a
real credential on reload. An explicit `""` is already "present" so dotenv
leaves it alone.
"""

import importlib
import os
import unittest
from contextlib import contextmanager

import app.config as app_config
import app.main as app_main


_ENV_KEYS = (
    "ECHOAGENT_ENABLE_CALL_PROCESSING",
    "ECHOAGENT_TRANSCRIBE_API_KEY",
    "ECHOAGENT_TRANSCRIBE_BASE_URL",
    "OPENROUTER_API_KEY",
    "OPENROUTER_BASE_URL",
    "ECHOAGENT_CALL_HISTORY_DB_PATH",
)


@contextmanager
def _reloaded_main_with_env(overrides: dict[str, str | None]):
    """Reload app.config/app.main with env overrides, then restore both."""
    previous_values = {key: os.environ.get(key) for key in _ENV_KEYS}
    try:
        for key, value in overrides.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        importlib.reload(app_config)
        importlib.reload(app_main)
        yield app_main.app
    finally:
        for key, value in previous_values.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        importlib.reload(app_config)
        importlib.reload(app_main)


class CallPipelineStartupWiringTests(unittest.TestCase):
    def test_flag_off_leaves_call_pipeline_unset(self):
        with _reloaded_main_with_env(
            {
                "ECHOAGENT_ENABLE_CALL_PROCESSING": None,
                "ECHOAGENT_TRANSCRIBE_API_KEY": "fake-transcribe-key",
                "OPENROUTER_API_KEY": "fake-chat-key",
                "ECHOAGENT_CALL_HISTORY_DB_PATH": ":memory:",
            }
        ) as app:
            self.assertIsNone(getattr(app.state, "call_pipeline", None))

    def test_flag_on_without_transcription_config_leaves_call_pipeline_unset(self):
        with _reloaded_main_with_env(
            {
                "ECHOAGENT_ENABLE_CALL_PROCESSING": "true",
                # Empty string (not None) defeats dotenv's override=False
                # re-population from a real local .env during reload.
                "ECHOAGENT_TRANSCRIBE_API_KEY": "",
                "OPENROUTER_API_KEY": "",
                "ECHOAGENT_CALL_HISTORY_DB_PATH": ":memory:",
            }
        ) as app:
            self.assertIsNone(getattr(app.state, "call_pipeline", None))

    def test_flag_on_without_analyzer_config_leaves_call_pipeline_unset(self):
        with _reloaded_main_with_env(
            {
                "ECHOAGENT_ENABLE_CALL_PROCESSING": "true",
                "ECHOAGENT_TRANSCRIBE_API_KEY": "fake-transcribe-key",
                "OPENROUTER_API_KEY": "",
                "ECHOAGENT_CALL_HISTORY_DB_PATH": ":memory:",
            }
        ) as app:
            self.assertIsNone(getattr(app.state, "call_pipeline", None))

    def test_flag_on_with_full_config_wires_a_real_call_pipeline(self):
        with _reloaded_main_with_env(
            {
                "ECHOAGENT_ENABLE_CALL_PROCESSING": "true",
                "ECHOAGENT_TRANSCRIBE_API_KEY": "fake-transcribe-key",
                "OPENROUTER_API_KEY": "fake-chat-key",
                "ECHOAGENT_CALL_HISTORY_DB_PATH": ":memory:",
            }
        ) as app:
            pipeline = getattr(app.state, "call_pipeline", None)
            self.assertIsNotNone(pipeline)
            from app.call_pipeline.processing import CallPipeline
            from app.call_pipeline.providers.llm_analyzer import LlmAnalyzer
            from app.call_pipeline.providers.whisper_transcriber import (
                WhisperTranscriber,
            )

            self.assertIsInstance(pipeline, CallPipeline)
            self.assertIsInstance(pipeline._transcriber, WhisperTranscriber)
            self.assertIsInstance(pipeline._analyzer, LlmAnalyzer)

    def test_restores_default_state_after_each_reload(self):
        """Guards that this test module leaves app.main's singleton untouched."""
        self.assertIsNone(getattr(app_main.app.state, "call_pipeline", None))


if __name__ == "__main__":
    unittest.main()
