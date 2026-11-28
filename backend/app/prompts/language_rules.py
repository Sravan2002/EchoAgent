def get_language_instructions(language: str) -> str:
    normalized_language = language.strip().lower()

    if normalized_language == "tinglish":
        language_guidance = """
Tinglish:
- Write the complete message in conversational Telugu using English letters.
- Telugu sentence structure and Telugu words must carry the message.
- Common English terms such as "meeting" or "call" may appear naturally,
  but an English sentence with a few Telugu words is not Tinglish.
- Do not use Telugu script.
- Example style: "Nenu ippudu busy ga unnanu. Free ayyaka meeku call chestanu."
- Adapt the example to the requested situation; do not copy it when irrelevant.
- English-only output is incorrect.
"""
    elif normalized_language == "telugu":
        language_guidance = """
Telugu:
- Write the complete message in natural conversational Telugu script.
- Do not substitute English for Telugu.
"""
    elif normalized_language == "hindi":
        language_guidance = """
Hindi:
- Write the complete message in natural conversational Hindi using Devanagari.
- Do not substitute English for Hindi.
"""
    else:
        language_guidance = """
English:
- Write the complete message in natural conversational English.
"""

    return f"""
MANDATORY OUTPUT LANGUAGE:
The user's selected language takes priority over saved-memory language preferences.
Follow this language instruction for the entire message:
{language_guidance}
"""
