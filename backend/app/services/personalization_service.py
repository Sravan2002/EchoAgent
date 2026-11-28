import re

from app.models.message_request import ContactMemory


def apply_preferred_names(
    message: str,
    memories: list[ContactMemory],
) -> str:
    replacements: dict[str, str] = {}
    ambiguous_names: set[str] = set()

    for memory in memories:
        contact_name = memory.contactName.strip()
        preferred_name = memory.preferredName.strip()

        if (
            not contact_name
            or not preferred_name
            or contact_name.casefold() == preferred_name.casefold()
        ):
            continue

        normalized_contact_name = contact_name.casefold()
        existing_name = replacements.get(normalized_contact_name)
        if existing_name is not None and existing_name != preferred_name:
            ambiguous_names.add(normalized_contact_name)
        else:
            replacements[normalized_contact_name] = preferred_name

    for name in ambiguous_names:
        replacements.pop(name, None)

    if not replacements:
        return message

    names = sorted(replacements, key=len, reverse=True)
    pattern = re.compile(
        rf"(?<!\w)(?:{'|'.join(re.escape(name) for name in names)})(?!\w)",
        re.IGNORECASE,
    )
    return pattern.sub(
        lambda match: replacements[match.group(0).casefold()],
        message,
    )
