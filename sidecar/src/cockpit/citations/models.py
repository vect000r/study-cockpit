from enum import StrEnum

from pydantic import BaseModel


class Marker(BaseModel):
    chunk_id: str
    quote: str


class Sentence(BaseModel):
    text: str
    markers: list[Marker] = []


class ParsedAnswer(BaseModel):
    sentences: list[Sentence]
    no_support: bool = False


class Reason(StrEnum):
    unknown_chunk = "unknown_chunk"
    out_of_scope = "out_of_scope"
    too_short = "too_short"
    not_found = "not_found"
    no_citation = "no_citation"


class MarkerCheck(BaseModel):
    marker: Marker
    reason: Reason | None = None

    @property
    def ok(self) -> bool:
        return self.reason is None


class Location(BaseModel):
    page: int | None
    bboxes: list[list[float]]


class Citation(BaseModel):
    chunk_id: str
    title: str = ""
    quote: str
    locations: list[Location]


class Segment(BaseModel):
    text: str
    citations: list[Citation]


class Dropped(BaseModel):
    text: str
    reason: Reason


class AnswerStatus(StrEnum):
    answered = "answered"
    refused = "refused"


class AnswerResult(BaseModel):
    status: AnswerStatus
    segments: list[Segment]
    dropped: list[Dropped]
