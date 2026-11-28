"""Versioned, conservative text normalization for benchmark scoring."""

from __future__ import annotations

import unicodedata


NORMALIZATION_VERSION = "echo-normalization/1.0.0"


def _is_latin_letter(character: str) -> bool:
    return character.isalpha() and "LATIN" in unicodedata.name(character, "")


def normalize_telugu_text(text: str) -> str:
    """Apply NFC, punctuation token boundaries, and whitespace folding only."""
    return normalize_scoring_text(text, casefold_latin=False)


def normalize_english_text(text: str) -> str:
    """Normalize English punctuation/spacing and case-fold Latin words."""
    return normalize_scoring_text(text, casefold_latin=True)


def normalize_code_switch_text(text: str) -> str:
    """Case-fold Latin words while preserving Telugu script and lexical content."""
    return normalize_scoring_text(text, casefold_latin=True)


def normalize_scoring_text(text: str, *, casefold_latin: bool = True) -> str:
    """Return canonical scoring text without transliteration or lexical rewriting.

    Unicode punctuation becomes a token boundary, except an apostrophe between
    Latin letters. Telugu combining marks and other non-punctuation characters
    remain untouched. English words in code-switched text are case-folded based
    on script; Telugu words are not transformed.
    """
    if not isinstance(text, str):
        raise TypeError("text must be str")

    value = unicodedata.normalize("NFC", text)
    characters = list(value)
    output: list[str] = []
    for index, character in enumerate(characters):
        category = unicodedata.category(character)
        if category.startswith("P"):
            is_internal_apostrophe = (
                character in {"'", "\u2019"}
                and index > 0
                and index + 1 < len(characters)
                and _is_latin_letter(characters[index - 1])
                and _is_latin_letter(characters[index + 1])
            )
            output.append(character if is_internal_apostrophe else " ")
        else:
            output.append(character)

    tokens = "".join(output).split()
    if casefold_latin:
        tokens = [
            token.casefold()
            if any(_is_latin_letter(character) for character in token)
            and all(
                not character.isalpha() or _is_latin_letter(character)
                for character in token
            )
            else token
            for token in tokens
        ]
    return " ".join(tokens)


def normalize_scoring_token(text: str, language: str | None = None) -> str:
    """Normalize one annotated word without splitting it into multiple WER units."""
    if language is not None and hasattr(language, "value"):
        language = language.value
    if language not in {None, "te-IN", "en-IN", "und"}:
        raise ValueError(f"unsupported word language label: {language}")
    return normalize_scoring_text(
        text,
        casefold_latin=language in {None, "en-IN"},
    )


__all__ = [
    "NORMALIZATION_VERSION",
    "normalize_code_switch_text",
    "normalize_english_text",
    "normalize_scoring_text",
    "normalize_scoring_token",
    "normalize_telugu_text",
]
