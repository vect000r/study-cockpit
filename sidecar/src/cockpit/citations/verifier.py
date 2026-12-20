import re
from collections.abc import Collection, Mapping

from cockpit.citations.models import Marker, MarkerCheck, Reason
from cockpit.citations.normalise import normalise
from cockpit.index.models import Chunk

MIN_QUOTE_WORDS = 3
WORD = re.compile(r"\w+")


def quote_offset(chunk: Chunk, quote: str) -> tuple[str, int]:
    normalised_chunk, _ = normalise(chunk.text)
    normalised_quote, _ = normalise(quote)
    return normalised_quote, normalised_chunk.find(normalised_quote)


def check_marker(
    marker: Marker, chunks: Mapping[str, Chunk], allowed: Collection[str] | None = None
) -> MarkerCheck:
    chunk = chunks.get(marker.chunk_id)
    if chunk is None:
        return MarkerCheck(marker=marker, reason=Reason.unknown_chunk)
    if allowed is not None and marker.chunk_id not in allowed:
        return MarkerCheck(marker=marker, reason=Reason.out_of_scope)
    quote, offset = quote_offset(chunk, marker.quote)
    if len(WORD.findall(quote)) < MIN_QUOTE_WORDS:
        return MarkerCheck(marker=marker, reason=Reason.too_short)
    if offset < 0:
        return MarkerCheck(marker=marker, reason=Reason.not_found)
    return MarkerCheck(marker=marker)
