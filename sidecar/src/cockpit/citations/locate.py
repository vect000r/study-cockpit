from cockpit.citations.models import Location
from cockpit.citations.normalise import normalise
from cockpit.index.chunker import SEPARATOR
from cockpit.index.models import Chunk


def locate(chunk: Chunk, quote: str) -> list[Location]:
    normalised_chunk, offsets = normalise(chunk.text)
    normalised_quote, _ = normalise(quote)
    found = normalised_chunk.find(normalised_quote)
    if found < 0 or not normalised_quote:
        return []
    first = offsets[found]
    last = offsets[found + len(normalised_quote) - 1]
    locations: list[Location] = []
    cursor = 0
    for span in chunk.spans:
        end = cursor + span.md_end - span.md_start
        if first < end and last >= cursor:
            merge(locations, span.page, span.bboxes)
        cursor = end + len(SEPARATOR)
    return locations


def merge(locations: list[Location], page: int | None, bboxes: list[list[float]]) -> None:
    for location in locations:
        if location.page == page:
            location.bboxes.extend(box for box in bboxes if box not in location.bboxes)
            return
    locations.append(Location(page=page, bboxes=[list(box) for box in bboxes]))
