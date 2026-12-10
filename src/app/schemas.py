"""Pydantic schemas for API contracts."""

from datetime import datetime

from pydantic import BaseModel, Field
from typing import Optional


class TextTaskRequest(BaseModel):
    text: str
    user_id: Optional[str] = None


class TextAuditRecord(BaseModel):
    task_id: int
    status: str
    user_id: str | None = None
    input_text: str | None = None
    normalized_text: str | None = None
    category: str | None = None
    is_rumor: bool | None = None
    confidence: float | None = None
    review_action: str | None = None
    review_category: str | None = None
    hits: list[str] = Field(default_factory=list)
    created_at: datetime | None = None


class AudioTaskRequest(BaseModel):
    audio_uri: str = Field(min_length=1, max_length=500)
    user_id: Optional[str] = None


class ImageTaskRequest(BaseModel):
    image_uri: str
    user_id: Optional[str] = None


class TaskResponse(BaseModel):
    task_id: int
    status: str
    message: str


# class TextAuditRecord(BaseModel):
#     task_id: int
#     status: str
#     input_text: str
#     normalized_text: str | None = None
#     category: str | None = None
#     is_rumor: int | None = None
#     confidence: float | None = None
#     review_action: str | None = None
#     review_category: str | None = None
#     hits: list[str] = Field(default_factory=list)
#     created_at: datetime


class DashboardStatsResponse(BaseModel):
    date: str
    total_tasks: int
    text_tasks: int
    audio_tasks: int
    image_tasks: int
    completed_tasks: int
    failed_tasks: int
    rumor_count: int
    high_risk_media_count: int


class ReportResponse(BaseModel):
    report_id: int
    report_date: str
    markdown_path: str
    generated_at: datetime
