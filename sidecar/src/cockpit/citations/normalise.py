import unicodedata
from collections.abc import Iterator

SOFT_HYPHEN = "\u00ad"
TABLE = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201a": "'",
        "\u201b": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u201e": '"',
        "\u201f": '"',
        "\u2010": "-",
        "\u2011": "-",
        "\u2012": "-",
        "\u2013": "-",
        "\u2014": "-",
        "\u2015": "-",
        "\u2212": "-",
    }
)

Marked = list[tuple[str, int]]


def clusters(text: str) -> Iterator[tuple[int, str]]:
    start = 0
    for index in range(1, len(text) + 1):
        if index == len(text) or not unicodedata.combining(text[index]):
            yield start, text[start:index]
            start = index


def fold(text: str) -> Marked:
    marked: Marked = []
    for start, group in clusters(text):
        for char in unicodedata.normalize("NFKC", group).translate(TABLE):
            if char != SOFT_HYPHEN:
                marked.append((char, start))
    return marked


def join_hyphenation(marked: Marked) -> Marked:
    joined: Marked = []
    index = 0
    while index < len(marked):
        char = marked[index][0]
        if char == "-" and joined and joined[-1][0].isalpha():
            probe = index + 1
            while probe < len(marked) and marked[probe][0].isspace():
                probe += 1
            broke_line = any(item[0] == "\n" for item in marked[index + 1 : probe])
            if broke_line and probe < len(marked) and marked[probe][0].isalpha():
                index = probe
                continue
        joined.append(marked[index])
        index += 1
    return joined


def collapse_whitespace(marked: Marked) -> Marked:
    collapsed: Marked = []
    for char, offset in marked:
        if char.isspace():
            if collapsed and collapsed[-1][0] != " ":
                collapsed.append((" ", offset))
        else:
            collapsed.append((char, offset))
    if collapsed and collapsed[-1][0] == " ":
        collapsed.pop()
    return collapsed


def normalise(text: str) -> tuple[str, list[int]]:
    marked = collapse_whitespace(join_hyphenation(fold(text)))
    return "".join(char for char, _ in marked), [offset for _, offset in marked]
