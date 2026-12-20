import re
import secrets
from dataclasses import dataclass

from cockpit.flashcards.models import CardSource, NewCard

TAG_PREFIX = "#flashcards/"
ID_LINE = re.compile(r"^\^(sc-[0-9a-f]{8})\s*$")
SINGLE = re.compile(r"^(?P<front>.+?)(?P<sep>:{2,3})(?P<back>.+)$")
SCHEDULE = re.compile(r"(\s*<!--SR:.*?-->)\s*$")
SOURCE_LINE = re.compile(
    r"^Source: \[\[Sources/(?P<slug>[^#|\]]+)#page=(?P<page>\d+)\|(?P<title>.+?) p\. \d+\]\] "
    r'"(?P<quote>.*)"$'
)
LINES = re.compile(r"[^\n]*\n|[^\n]+")
MARKERS = {"?", "??"}


@dataclass
class Card:
    id: str | None
    front: str
    back: str
    source: CardSource | None
    marker: str | None
    separator: str
    trailing: str
    start: int
    body_end: int
    end: int


def content(line: str) -> str:
    return line.rstrip("\r\n")


def is_tail(text: str) -> bool:
    return (
        text.startswith("Source: ")
        or bool(ID_LINE.match(text))
        or text.lstrip().startswith("<!--SR:")
    )


def read_card(lines: list[str], start: int, end: int) -> Card | None:
    texts = [content(line) for line in lines[start:end]]
    marker_at = next((i for i, text in enumerate(texts) if text.strip() in MARKERS), 0)
    if marker_at:
        tail_at = next((i for i in range(marker_at + 1, len(texts)) if is_tail(texts[i])), None)
        tail_at = len(texts) if tail_at is None else tail_at
        if tail_at == marker_at + 1:
            return None
        front, back = texts[:marker_at], texts[marker_at + 1 : tail_at]
        marker, separator, trailing = texts[marker_at].strip(), "", ""
    else:
        found = SINGLE.match(texts[0])
        if found is None:
            return None
        scheduled = SCHEDULE.search(found["back"])
        trailing = scheduled[1] if scheduled else ""
        back_text = found["back"][: scheduled.start()] if scheduled else found["back"]
        if not back_text.strip():
            return None
        front, back, tail_at = [found["front"]], [back_text], 1
        marker, separator = None, found["sep"]
    tail = texts[tail_at:]
    ids = [ID_LINE.match(text)[1] for text in tail if ID_LINE.match(text)]
    sources = [SOURCE_LINE.match(text) for text in tail if SOURCE_LINE.match(text)]
    source = (
        CardSource(
            slug=sources[0]["slug"],
            title=sources[0]["title"],
            page=int(sources[0]["page"]),
            quote=sources[0]["quote"],
        )
        if sources
        else None
    )
    return Card(
        id=ids[0] if ids else None,
        front="\n".join(front),
        back="\n".join(back),
        source=source,
        marker=marker,
        separator=separator,
        trailing=trailing,
        start=start,
        body_end=start + tail_at,
        end=end,
    )


def find_cards(lines: list[str]) -> list[Card]:
    cards: list[Card] = []
    index = 0
    while index < len(lines):
        if not content(lines[index]).strip():
            index += 1
            continue
        end = index
        while end < len(lines) and content(lines[end]).strip():
            end += 1
        start = index + 1 if content(lines[index]).startswith(TAG_PREFIX) else index
        card = read_card(lines, start, end) if start < end else None
        if card:
            cards.append(card)
        index = end
    return cards


def clean_text(text: str) -> str:
    lines = text.replace("\r\n", "\n").strip().split("\n")
    if any(not line.strip() or line.strip() in MARKERS or is_tail(line) for line in lines):
        raise ValueError("Card text cannot be stored")
    return "\n".join(lines)


def body_lines(front: str, back: str, previous: Card | None, newline: str) -> list[str]:
    front, back = clean_text(front), clean_text(back)
    multi = "\n" in front + back or "::" in front or (previous is not None and previous.marker)
    if multi:
        marker = previous.marker if previous and previous.marker else "?"
        return [text + newline for text in [*front.split("\n"), marker, *back.split("\n")]]
    separator = previous.separator if previous and previous.separator else "::"
    trailing = previous.trailing if previous else ""
    return [f"{front}{separator}{back}{trailing}{newline}"]


def source_line(source: CardSource, newline: str) -> str:
    quote = " ".join(source.quote.split())
    title = " ".join(source.title.split())
    link = f"Sources/{source.slug}#page={source.page}|{title} p. {source.page}"
    return f'Source: [[{link}]] "{quote}"{newline}'


def new_id(used: set[str]) -> str:
    while (candidate := f"sc-{secrets.token_hex(4)}") in used:
        continue
    used.add(candidate)
    return candidate


class Document:
    def __init__(self, text: str) -> None:
        self.lines = LINES.findall(text)
        self.cards = find_cards(self.lines)

    @property
    def newline(self) -> str:
        return "\r\n" if self.lines and self.lines[0].endswith("\r\n") else "\n"

    def text(self) -> str:
        return "".join(self.lines)

    def ids(self) -> set[str]:
        return {card.id for card in self.cards if card.id}

    def terminate(self) -> None:
        if self.lines and not self.lines[-1].endswith("\n"):
            self.lines[-1] += self.newline

    def assign_ids(self) -> None:
        used = self.ids()
        for card in reversed([card for card in self.cards if card.id is None]):
            if card.end == len(self.lines):
                self.terminate()
            self.lines.insert(card.end, f"^{new_id(used)}{self.newline}")
        self.cards = find_cards(self.lines)

    def replace(self, card: Card, front: str, back: str) -> None:
        lines = body_lines(front, back, card, self.newline)
        if card.body_end == len(self.lines) and not self.lines[-1].endswith("\n"):
            lines[-1] = lines[-1].rstrip("\r\n")
        self.lines[card.start : card.body_end] = lines
        self.cards = find_cards(self.lines)

    def append(self, cards: list[NewCard], tag: str) -> list[str]:
        self.terminate()
        if not self.lines:
            self.lines.append(tag + self.newline)
        used, added = self.ids(), []
        for card in cards:
            if content(self.lines[-1]).strip():
                self.lines.append(self.newline)
            card_id = new_id(used)
            self.lines.extend(body_lines(card.front, card.back, None, self.newline))
            if card.source:
                self.lines.append(source_line(card.source, self.newline))
            self.lines.append(f"^{card_id}{self.newline}")
            added.append(card_id)
        self.cards = find_cards(self.lines)
        return added
