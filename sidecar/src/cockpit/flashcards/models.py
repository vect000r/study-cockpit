from pydantic import BaseModel, Field


class CardSource(BaseModel):
    slug: str = Field(pattern=r"^[^\s#|\[\]]+$")
    title: str = Field(pattern=r"^[^|\[\]]+$")
    page: int = Field(ge=1)
    quote: str = Field(min_length=1)


class NewCard(BaseModel):
    front: str
    back: str
    source: CardSource | None = None


class CardRecord(BaseModel):
    id: str | None
    course: str
    deck: str
    front: str
    back: str
    source: CardSource | None
