from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    course: str | None = None
    search_everything: bool = False
    message: str = Field(min_length=1, max_length=8000)
    chat_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")


class ChatRecord(BaseModel):
    session_id: str | None = None
    transcript: str
    course: str | None = None
