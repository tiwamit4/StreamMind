"""Request and response schemas for the StreamMind feature."""

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    id: int | None = None
    role: str
    content: str
    created_at: str | None = None


class AskRequest(BaseModel):
    session_id: str | None = None
    question: str
    web_search: bool = False
    persona: str | None = None


class WebSource(BaseModel):
    title: str
    url: str
    snippet: str = ""
    published_date: str | None = None


class TranscriptionResponse(BaseModel):
    text: str


class AskResponse(BaseModel):
    session_id: str
    answer: str
    sources: list[WebSource] = Field(default_factory=list)


class HistoryResponse(BaseModel):
    session_id: str
    title: str
    title_source: str | None = None
    persona: str | None = None
    pinned: bool = False
    chat_summary: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    messages: list[ChatMessage]


class SessionSummary(BaseModel):
    session_id: str
    title: str
    title_source: str | None = None
    persona: str | None = None
    pinned: bool = False
    chat_summary: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    message_count: int


class SessionsResponse(BaseModel):
    sessions: list[SessionSummary]


class RenameSessionRequest(BaseModel):
    title: str


class PinSessionRequest(BaseModel):
    pinned: bool


class PersonaRequest(BaseModel):
    persona: str


class SettingsRequest(BaseModel):
    model: str | None = None
    temperature: float | None = None
    max_tokens: int | None = None
    max_history_messages: int | None = None


class EditMessageRequest(BaseModel):
    question: str
    web_search: bool = False
    persona: str | None = None


class RegenerateRequest(BaseModel):
    web_search: bool = False
    persona: str | None = None
