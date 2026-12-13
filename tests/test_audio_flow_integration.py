import pytest
from sqlalchemy import select

from app.models import AuditResult, MediaSecurity
from app.services.ai_clients import AIClient
from app.services.image_module import ImageSecurityModule
from app.services.task_service import TaskService


@pytest.mark.asyncio
async def test_audio_end_to_end_pipeline(db_session):
    service = TaskService(ai_client=AIClient(), image_module=ImageSecurityModule(AIClient()))

    task = await service.submit_audio(db_session, "audio://demo_suspicious.wav")

    assert task.status == "DONE"

    audit = await db_session.scalar(select(AuditResult).where(AuditResult.task_id == task.id))
    assert audit is not None
    assert audit.source_type == "audio"
    assert "Transcribed content" in audit.input_text

    media = await db_session.scalar(select(MediaSecurity).where(MediaSecurity.task_id == task.id))
    assert media is not None
    assert media.media_type == "audio"
    assert media.deepfake_score is not None
    assert media.alert_level in {"LOW", "HIGH"}
