import re
from collections.abc import Collection, Mapping

from cockpit.citations.locate import locate
from cockpit.citations.models import (
    AnswerResult,
    AnswerStatus,
    Citation,
    Dropped,
    ParsedAnswer,
    Reason,
    Segment,
    Sentence,
)
from cockpit.citations.verifier import WORD, check_marker
from cockpit.index.models import Chunk

SHORT_SENTENCE_WORDS = 4


def exempt(sentence: Sentence) -> bool:
    text = sentence.text.strip()
    if sentence.markers:
        return False
    if text.startswith("#") or text.endswith(":"):
        return True
    return len(WORD.findall(text)) < SHORT_SENTENCE_WORDS and not re.search(r"\d", text)


def apply_policy(
    parsed: ParsedAnswer, chunks: Mapping[str, Chunk], allowed: Collection[str] | None = None
) -> AnswerResult:
    segments: list[Segment] = []
    dropped: list[Dropped] = []
    claims = 0
    for sentence in parsed.sentences:
        checks = [check_marker(marker, chunks, allowed) for marker in sentence.markers]
        passed = [check.marker for check in checks if check.ok]
        if passed:
            claims += 1
            citations = [
                Citation(
                    chunk_id=marker.chunk_id,
                    quote=marker.quote,
                    locations=locate(chunks[marker.chunk_id], marker.quote),
                )
                for marker in passed
            ]
            segments.append(Segment(text=sentence.text, citations=citations))
        elif exempt(sentence):
            segments.append(Segment(text=sentence.text, citations=[]))
        else:
            reason = checks[0].reason if checks else Reason.no_citation
            dropped.append(Dropped(text=sentence.text, reason=reason or Reason.no_citation))
    if parsed.no_support or claims == 0:
        return AnswerResult(status=AnswerStatus.refused, segments=[], dropped=dropped)
    return AnswerResult(status=AnswerStatus.answered, segments=segments, dropped=dropped)
