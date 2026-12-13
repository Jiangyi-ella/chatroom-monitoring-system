import pytest
from sqlalchemy import select

from app.models import AuditResult, Task
from app.services.ai_clients import AIClient
from app.services.image_module import ImageSecurityModule
from app.services.task_service import TaskService


@pytest.mark.asyncio
async def test_text_audit_result_persisted(db_session):
    service = TaskService(ai_client=AIClient(), image_module=ImageSecurityModule(AIClient()))

    task = await service.submit_text(db_session, "这是一条普通消息")

    assert task.status == "DONE"

    task_in_db = await db_session.scalar(select(Task).where(Task.id == task.id))
    assert task_in_db is not None
    assert task_in_db.task_type == "TEXT"

    audit = await db_session.scalar(select(AuditResult).where(AuditResult.task_id == task.id))
    assert audit is not None
    assert audit.source_type == "text"
    assert audit.input_text == "这是一条普通消息"
    assert audit.category in {"normal", "rumor"}
    assert audit.confidence is not None
