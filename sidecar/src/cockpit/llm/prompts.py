from cockpit.citations.parser import NO_SUPPORT

CITATION_RULES = "\n".join(
    [
        "Answer study questions using only the course sources behind the cockpit tools.",
        "Always call mcp__cockpit__search before answering.",
        "Use mcp__cockpit__get_passage to read a chunk in full.",
        "Use mcp__cockpit__verify_quote to check a quote.",
        "Every sentence that states a claim must end with one or more citation markers",
        'of the exact form [[cite:<chunk_id>|"<exact quote>"]].',
        "The chunk_id is the id returned by the tools.",
        "The quote must be copied verbatim from that chunk and be at least 3 words long.",
        "Put a backslash before any double quote or backslash inside the quote.",
        "Never cite from memory and never invent a quote or a chunk_id.",
        f"If the sources do not support an answer, reply with exactly {NO_SUPPORT} only.",
        "Answer in the language of the question.",
    ]
)

CARD_RULES = "\n".join(
    [
        "Write flashcards that test understanding of the course material given below.",
        "Reply with one fenced json block holding an array and nothing else of value.",
        'Every item has the exact keys "front", "back", "chunk_id" and "quote".',
        "The chunk_id is the id of the passage the card comes from.",
        "The quote must be copied verbatim from that passage and be at least 3 words long.",
        "Never invent a quote or a chunk_id.",
        "Write the cards in the language of the material.",
    ]
)

CARD_STYLES = {
    "basic": "Each card has a short question as the front and a short answer as the back.",
    "cloze": (
        "Each front is one sentence from the material with the key term wrapped in ==marks==."
        " The back is the hidden term."
    ),
}


def card_prompt(style: str, count: int, material: str, search_tools: bool) -> str:
    lines = [CARD_RULES, CARD_STYLES[style], f"Write at most {count} cards."]
    if search_tools:
        lines.append(
            "The material has no chunk ids: use mcp__cockpit__search and mcp__cockpit__get_passage"
            " to find the passages it comes from and cite those."
        )
    return "\n\n".join([*lines, "Material:", material])


def repair_prompt(previous: str) -> str:
    return "\n\n".join(
        [
            "Your previous reply was not valid. Reply again with only one fenced json block"
            ' holding an array of objects with the keys "front", "back", "chunk_id" and "quote".',
            "Previous reply:",
            previous,
        ]
    )
