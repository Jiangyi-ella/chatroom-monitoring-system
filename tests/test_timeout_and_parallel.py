import asyncio
import time

import pytest
from sqlalchemy import select

from app.models import AuditResult, Task
from app.services.image_module import ImageSecurityModule
from app.services.task_service import TaskService


class SlowTimeoutAIClient:
    async def classify_text(self, text: str) -> dict:
        await asyncio.sleep(2.5)
        return {"category": "normal", "is_rumor": 0, "confidence": 0.5, "normalized_text": text}

    async def asr_transcribe(self, audio_uri: str) -> dict:
        await asyncio.sleep(0.2)
        return {"text": "demo", "lang": "zh", "confidence": 0.9}

    async def detect_deepfake(self, audio_uri: str) -> dict:
        await asyncio.sleep(0.2)
        return {"deepfake_score": 0.1, "alert_level": "LOW"}


class ParallelAIClient:
    async def classify_text(self, text: str) -> dict:
        return {"category": "normal", "is_rumor": 0, "confidence": 0.9, "normalized_text": text}

    async def asr_transcribe(self, audio_uri: str) -> dict:
        await asyncio.sleep(0.25)
        return {"text": "parallel test", "lang": "zh", "confidence": 0.9}

    async def detect_deepfake(self, audio_uri: str) -> dict:
        await asyncio.sleep(0.25)
        return {"deepfake_score": 0.3, "alert_level": "LOW"}


@pytest.mark.asyncio
async def test_text_timeout_sets_task_failed_without_audit_row(db_session):
    service = TaskService(ai_client=SlowTimeoutAIClient(), image_module=ImageSecurityModule(SlowTimeoutAIClient()))

    task = await service.submit_text(db_session, "timeout case")

    assert task.status == "FAILED"
    assert task.error_message == "AI classify timeout"

    task_in_db = await db_session.scalar(select(Task).where(Task.id == task.id))
    assert task_in_db is not None
    assert task_in_db.status == "FAILED"

    audit = await db_session.scalar(select(AuditResult).where(AuditResult.task_id == task.id))
    assert audit is None


@pytest.mark.asyncio
async def test_audio_branches_run_in_parallel(db_session):
    service = TaskService(ai_client=ParallelAIClient(), image_module=ImageSecurityModule(ParallelAIClient()))

    start = time.perf_counter()
    task = await service.submit_audio(db_session, "audio://parallel.wav")
    elapsed = time.perf_counter() - start

    assert task.status == "DONE"
    assert elapsed < 0.42
