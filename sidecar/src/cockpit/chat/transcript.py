from collections.abc import Mapping
from datetime import date
from pathlib import Path

from cockpit.citations.models import AnswerResult, AnswerStatus, Citation
from cockpit.vault.paths import safe_join, safe_name, slugify

REFUSED_TEXT = "_The sources do not support an answer._"


def one_line(text: str) -> str:
    return " ".join(text.split())


def inert(text: str) -> str:
    """Stop model output from planting runnable Obsidian blocks (DataviewJS, Templater)."""
    return text.replace("```", "\\`\\`\\`").replace("<%", "&lt;%")


def link_target(path: str) -> str:
    stem = Path(path).stem
    return f"Sources/{stem}" if "/Sources/" in f"/{path}" else stem


def citation_links(citation: Citation, target: str) -> list[str]:
    pages = sorted({place.page for place in citation.locations if place.page is not None})
    return [f"[[{target}#page={page}|p. {page}]]" for page in pages] or [f"[[{target}]]"]


def render_turn(question: str, result: AnswerResult, targets: Mapping[str, str]) -> str:
    lines = ["**Question**", "", inert(question.strip()), "", "**Answer**", ""]
    if result.status is AnswerStatus.refused:
        lines += [REFUSED_TEXT, ""]
    for segment in result.segments:
        links: list[str] = []
        for citation in segment.citations:
            target = targets.get(citation.chunk_id, citation.chunk_id)
            links += [link for link in citation_links(citation, target) if link not in links]
        lines += [" ".join([inert(segment.text.strip()), *links]), ""]
        lines += [f"> {one_line(citation.quote)}" for citation in segment.citations] + [""]
    if result.dropped:
        lines += ["> [!note]- Dropped"]
        lines += [f"> - {one_line(item.text)} ({item.reason.value})" for item in result.dropped]
        lines += [""]
    return "\n".join(lines)


def chat_path(vault: Path, courses_dir: str, course: str | None, day: date, topic: str) -> Path:
    try:
        slug = slugify(topic)
    except ValueError:
        slug = "chat"
    folder = vault / "Chats"
    if course is not None:
        folder = safe_join(safe_join(vault, courses_dir), safe_name(course)) / "Chats"
    return folder / f"{day.isoformat()}-{slug}.md"


def append_turn(path: Path, chat_id: str, turn: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    header = "" if path.exists() else f"---\nchat_id: {chat_id}\n---\n"
    with path.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(f"{header}\n{turn}\n")
