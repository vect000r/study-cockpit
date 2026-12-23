from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class Expected(BaseModel):
    doc: str
    pages: list[int] = Field(min_length=1)


class GoldenItem(BaseModel):
    id: str
    question: str
    lang: Literal["pl", "en"]
    scope: str
    answerable: bool
    expected: list[Expected] = []
    reference_answer: str
    key_quotes: list[str] = []
    tags: list[str] = []

    @field_validator("id", "question", "reference_answer")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty")
        return value

    @model_validator(mode="after")
    def shape_matches_answerable(self) -> "GoldenItem":
        if self.answerable:
            if not self.expected:
                raise ValueError("answerable item needs expected pages")
            if not 1 <= len(self.key_quotes) <= 2:
                raise ValueError("answerable item needs one or two key quotes")
        elif self.expected or self.key_quotes:
            raise ValueError("unanswerable item must have no expected pages or key quotes")
        return self


class GoldenSet(BaseModel):
    course: str
    vault: str
    thresholds: dict[str, float] = {}
    items: list[GoldenItem]

    def by_id(self, item_id: str) -> GoldenItem:
        for item in self.items:
            if item.id == item_id:
                return item
        raise KeyError(item_id)
