import re

from cockpit.citations.models import Marker, ParsedAnswer, Sentence

NO_SUPPORT = "NO_SUPPORT"
MARKER = re.compile(r'\[\[cite:([^|\]\s]+)\|"((?:[^"\\]|\\.)*)"\]\]')
SLOT = re.compile(r"\x00(\d+)\x00")
LEADING = re.compile(r"\s*(?:\x00\d+\x00\s*)+")
BOUNDARY = re.compile(r"(?<=[.!?…])\s+")
ABBREVIATIONS = frozenset(
    {
        "e.g.",
        "i.e.",
        "fig.",
        "sec.",
        "np.",
        "tzn.",
        "m.in.",
        "itd.",
        "itp.",
        "tj.",
        "prof.",
        "dr.",
        "rys.",
        "tab.",
        "wg.",
        "ok.",
        "r.",
        "etc.",
        "vs.",
        "no.",
        "zob.",
    }
)


def unescape(quote: str) -> str:
    return re.sub(r"\\(.)", r"\1", quote)


def is_abbreviation(word: str) -> bool:
    lowered = word.lower()
    return lowered in ABBREVIATIONS or bool(re.fullmatch(r"\w\.", word))


def split_line(line: str) -> list[str]:
    parts: list[str] = []
    cursor = 0
    for boundary in BOUNDARY.finditer(line):
        words = line[cursor : boundary.start()].split()
        if words and is_abbreviation(words[-1]):
            continue
        parts.append(line[cursor : boundary.start()])
        cursor = boundary.end()
    parts.append(line[cursor:])
    return [part for part in parts if part.strip()]


def tidy(text: str) -> str:
    return re.sub(r"\s+([.,;:!?])", r"\1", re.sub(r"\s+", " ", text)).strip()


def parse_answer(raw_reply: str) -> ParsedAnswer:
    reply = raw_reply.replace("\x00", "")
    if reply.strip() == NO_SUPPORT:
        return ParsedAnswer(sentences=[], no_support=True)
    markers: list[Marker] = []

    def slot(found: re.Match[str]) -> str:
        markers.append(Marker(chunk_id=found.group(1), quote=unescape(found.group(2))))
        return f"\x00{len(markers) - 1}\x00"

    sentences: list[Sentence] = []
    for line in MARKER.sub(slot, reply).splitlines():
        previous: Sentence | None = None
        for part in split_line(line):
            lead = LEADING.match(part)
            if lead and previous is not None:
                previous.markers.extend(markers[int(n)] for n in SLOT.findall(lead.group()))
                part = part[lead.end() :]
            found = [markers[int(number)] for number in SLOT.findall(part)]
            text = tidy(SLOT.sub("", part))
            if text:
                previous = Sentence(text=text, markers=found)
                sentences.append(previous)
            elif previous is not None:
                previous.markers.extend(found)
    return ParsedAnswer(sentences=sentences)
