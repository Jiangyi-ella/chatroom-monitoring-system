# file: chatroom/backend/schemas.py

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


MessageType = Literal["text", "image", "voice", "system", "error", "moderation"]


class EventEnvelope(BaseModel):
    type: MessageType
    room: str
    username: str
    content: str | None = None
    file_name: str | None = None
    mime_type: str | None = None
    media_url: str | None = None
    created_at: datetime
    message_id: int | None = None
    client_message_id: str | None = None
    task_id: int | None = None
    moderation_action: str | None = None
    moderation_category: str | None = None
    confidence: float | None = None
    hits: list[str] | None = None


class UserSummary(BaseModel):
    username: str
    online: bool


class RoomSnapshot(BaseModel):
    room: str
    users: list[UserSummary]
    messages: list[EventEnvelope]