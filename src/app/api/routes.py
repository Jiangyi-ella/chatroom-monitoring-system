import asyncio
import json
import base64
import aiohttp
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc

from app.database import get_db, AsyncSessionLocal
from app.schemas import (
    AudioTaskRequest,
    ImageTaskRequest,
    TaskResponse,
    TextTaskRequest,
)
from app.services.ai_clients import AIClient
from app.services.config import VOICE_SERVICE_URL, HTTP_TIMEOUT
from app.services.task_service import TaskService
from app.models import Task, AuditResult, MediaSecurity

router = APIRouter(prefix="/api/v1", tags=["tasks"])

# 全局服务实例
ai_client = AIClient()
task_service = TaskService(ai_client=ai_client, image_module=None)


# ========== 后台处理函数 ==========

async def _process_image_background(task_id: int, image_uri: str, user_id: str = None):
    """后台处理图像检测"""
    async with AsyncSessionLocal() as db:
        try:
            from app.services.my_image_audit import get_engine
            engine = get_engine()
            
            if image_uri.startswith('file://'):
                image_path = image_uri[7:]
            else:
                image_path = image_uri
            
            result = await asyncio.to_thread(engine.get_audit_result, image_path)
            
            # 保存 user_id
            if user_id:
                result['user_id'] = user_id
            
            task = await db.get(Task, task_id)
            if task:
                task.status = "DONE"
                db.add(MediaSecurity(
                    task_id=task_id,
                    media_type="image",
                    nsfw_score=result.get("nsfw_score"),
                    yolo_objects=json.dumps({"objects": result.get("yolo_objects", [])}),
                    alert_level=result.get("alert_level"),
                    raw_model_output=result,
                ))
                await db.commit()
                print(f"✅ 图像检测完成: task_id={task_id}")
        except Exception as e:
            print(f"❌ 图像检测失败: {e}")
            task = await db.get(Task, task_id)
            if task:
                task.status = "FAILED"
                task.error_message = str(e)[:500]
                await db.commit()


async def _process_audio_background(task_id: int, audio_uri: str, user_id: str = None):
    async with AsyncSessionLocal() as db:
        try:
            if audio_uri.startswith('file://'):
                audio_path = audio_uri[7:]
            else:
                audio_path = audio_uri

            # 调用音频检测服务（获取转写和伪造检测）
            with open(audio_path, 'rb') as f:
                audio_base64 = base64.b64encode(f.read()).decode()

            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{VOICE_SERVICE_URL}/detect",
                    json={"source_type": "base64", "source": audio_base64, "async": False},
                    timeout=aiohttp.ClientTimeout(total=HTTP_TIMEOUT)
                ) as resp:
                    data = await resp.json()

            if data.get("status") != "success":
                raise RuntimeError(data.get("message", "Detection failed"))

            transcription = data.get("transcription", "")
            detection = data.get("detection", {})
            confidence = detection.get("confidence")
            verdict = detection.get("verdict", "bonafide")
            deepfake_score = confidence / 100.0 if confidence else 0.0
            alert_level = "HIGH" if verdict == "spoof" else "LOW"

            # ========== 新增：文本审核 ==========
            from app.services.ai_clients import AIClient
            ai_client = AIClient()
            if transcription:
                classify_result = await ai_client.classify_text(transcription)
            else:
                classify_result = ai_client.build_skipped_text_result(
                    reason="empty_transcription",
                    text="",
                    provider="text_service" if ai_client.text_service_url else "local_mock",
                )
                # 确保默认有 review_action = "pass"
                classify_result["review_action"] = "pass"
                classify_result["hits"] = []
                classify_result["normalized_text"] = ""

            # 如果文本审核通过，可以覆盖 alert_level 为 LOW（可选）
            # if classify_result.get("review_action") == "pass":
            #     alert_level = "LOW"

            # 保存 AuditResult（包含 action 和 hits）
            db.add(AuditResult(
                task_id=task_id,
                source_type="audio",
                input_text=transcription,
                normalized_text=classify_result.get("normalized_text"),
                category=classify_result.get("category"),
                is_rumor=classify_result.get("is_rumor"),
                confidence=classify_result.get("confidence"),
                raw_model_output={
                    "audio_result": data,
                    "text_review": classify_result,
                },
                action=classify_result.get("review_action"),   # 关键
                hits=classify_result.get("hits", []),          # 关键
            ))

            # 保存 MediaSecurity
            db.add(MediaSecurity(
                task_id=task_id,
                media_type="audio",
                deepfake_score=deepfake_score,
                alert_level=alert_level,
                raw_model_output={"detection": detection, "user_id": user_id},
            ))

            task = await db.get(Task, task_id)
            if task:
                task.status = "DONE"
            await db.commit()
            print(f"✅ 音频检测完成: task_id={task_id}")
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f"❌ 音频检测失败: {e}")
            task = await db.get(Task, task_id)
            if task:
                task.status = "FAILED"
                task.error_message = str(e)[:500]
                await db.commit()

# ========== API 端点 ==========

@router.post("/task/text", response_model=TaskResponse)
async def submit_text(req: TextTaskRequest, db: AsyncSession = Depends(get_db)):
    task = await task_service.submit_text(db, req.text, req.user_id)
    return TaskResponse(task_id=task.id, status=task.status, message="Text task accepted")

@router.post("/task/image", response_model=TaskResponse)
async def submit_image(req: ImageTaskRequest, db: AsyncSession = Depends(get_db)):
    task = await task_service._create_task(db, "IMAGE")
    await db.commit()
    asyncio.create_task(_process_image_background(task.id, req.image_uri, req.user_id))
    return TaskResponse(task_id=task.id, status="PENDING", message="Image task accepted")

@router.post("/task/audio", response_model=TaskResponse)
async def submit_audio(req: AudioTaskRequest, db: AsyncSession = Depends(get_db)):
    task = await task_service._create_task(db, "AUDIO")
    await db.commit()
    asyncio.create_task(_process_audio_background(task.id, req.audio_uri, req.user_id))
    return TaskResponse(task_id=task.id, status="PENDING", message="Audio task accepted")



@router.get("/dashboard/stats")
async def dashboard_stats(db: AsyncSession = Depends(get_db)):
    return await task_service.dashboard_stats(db)



@router.get("/report/generate")
async def generate_report(db: AsyncSession = Depends(get_db)):
    report = await task_service.generate_daily_report(db)
    return {
        "report_id": report.id,
        "report_date": str(report.report_date),
        "markdown_path": report.markdown_path,
        "generated_at": report.created_at.isoformat() if report.created_at else None,
    }


@router.get("/task/text/recent")
async def recent_text_results(limit: int = Query(default=20, ge=1, le=100), db: AsyncSession = Depends(get_db)):
    return await task_service.recent_text_results(db, limit)


@router.get("/task/image/recent")
async def recent_image_results(limit: int = Query(default=10, ge=1, le=50), db: AsyncSession = Depends(get_db)):
    stmt = select(MediaSecurity, Task).join(Task, Task.id == MediaSecurity.task_id).where(
        MediaSecurity.media_type == 'image',
        Task.status == 'DONE'
    ).order_by(desc(MediaSecurity.created_at)).limit(limit)
    result = await db.execute(stmt)
    rows = result.all()
    return [{
        "task_id": row.Task.id,
        "status": row.Task.status,
        "nsfw_score": row.MediaSecurity.nsfw_score,
        "alert_level": row.MediaSecurity.alert_level,
        "yolo_objects": row.MediaSecurity.yolo_objects,
        "created_at": row.MediaSecurity.created_at.isoformat(),
        "user_id": (row.MediaSecurity.raw_model_output or {}).get('user_id'),
    } for row in rows]



@router.get("/task/audio/recent")
async def recent_audio_results(limit: int = Query(default=10, ge=1, le=50), db: AsyncSession = Depends(get_db)):
    """获取最近的音频检测结果，包含文本审核信息"""
    stmt = (
        select(MediaSecurity, Task, AuditResult)
        .join(Task, Task.id == MediaSecurity.task_id)
        .outerjoin(AuditResult, AuditResult.task_id == MediaSecurity.task_id)  # 左连接，避免缺失审核记录
        .where(MediaSecurity.media_type == 'audio')
        .order_by(desc(MediaSecurity.created_at))
        .limit(limit)
    )
    result = await db.execute(stmt)
    rows = result.all()
    return [{
        "task_id": row.Task.id,
        "status": row.Task.status,
        "deepfake_score": row.MediaSecurity.deepfake_score,
        "alert_level": row.MediaSecurity.alert_level,
        "raw_model_output": row.MediaSecurity.raw_model_output,
        "created_at": row.MediaSecurity.created_at.isoformat(),
        "user_id": (row.MediaSecurity.raw_model_output or {}).get('user_id'),
        "normalized_text": row.AuditResult.normalized_text if row.AuditResult else None,
        "review_action": row.AuditResult.action if row.AuditResult else None,  # 映射为 review_action
    } for row in rows]



@router.get("/task/{task_id}")
async def get_task(task_id: int, db: AsyncSession = Depends(get_db)):
    print(f"=== get_task called with task_id={task_id} ===")
    task = await db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    print(f"task.task_type = {task.task_type}")

    # 初始化结果变量
    audit_result = None
    media_result = None

    # 查询 AuditResult（文本/音频）
    if task.task_type in ["TEXT", "AUDIO"]:
        stmt = select(AuditResult).where(AuditResult.task_id == task_id)
        result = await db.execute(stmt)
        audit_result = result.scalar_one_or_none()
        if audit_result:
            print(f"audit_result.action = {audit_result.action}")
        else:
            print("audit_result is None")

    # 查询 MediaSecurity（音频/图像）
    if task.task_type in ["AUDIO", "IMAGE"]:
        stmt = select(MediaSecurity).where(MediaSecurity.task_id == task_id)
        result = await db.execute(stmt)
        media_result = result.scalar_one_or_none()

    # 构建 audit_data（顶层返回）
    audit_data = None
    if audit_result:
        audit_data = {
            "input_text": audit_result.input_text,
            "normalized_text": audit_result.normalized_text,
            "category": audit_result.category,
            "is_rumor": audit_result.is_rumor,
            "confidence": audit_result.confidence,
            "review_action": audit_result.action or "pass",
            "review_category": audit_result.category,
            "hits": audit_result.hits if audit_result.hits else [],
            "raw_model_output": audit_result.raw_model_output,   # 包含 text_review 等
        }

    # 构建 media_data（顶层返回）
    media_data = None
    if media_result:
        media_data = {
            "nsfw_score": media_result.nsfw_score,
            "deepfake_score": media_result.deepfake_score,
            "alert_level": media_result.alert_level,
            "raw_model_output": media_result.raw_model_output,
        }

    # ========== 计算风险等级 risk_level ==========
    risk_level = "low"   # 默认低风险

    if task.task_type == "TEXT" and audit_data:
        action = audit_data["review_action"]
        if action == "block":
            risk_level = "high"
        elif action == "review":
            risk_level = "medium"
        else:
            risk_level = "low"

    elif task.task_type == "AUDIO":
        # 获取语音伪造结果
        verdict = "bonafide"
        if media_data and media_data.get("raw_model_output"):
            detection = media_data["raw_model_output"].get("detection") or {}
            verdict = detection.get("verdict", "bonafide")
        # 获取文本审核结果
        review_action = audit_data["review_action"] if audit_data else "pass"
        # 综合判定
        if verdict == "spoof" or review_action == "block":
            risk_level = "high"
        elif review_action == "review":
            risk_level = "medium"
        else:
            risk_level = "low"

    elif task.task_type == "IMAGE" and media_data:
        alert_level = (media_data.get("alert_level") or "LOW").upper()
        if alert_level == "HIGH":
            risk_level = "high"
        elif alert_level == "MEDIUM":
            risk_level = "medium"
        else:
            risk_level = "low"

    # ==========================================

    return {
        "id": task.id,
        "task_type": task.task_type,
        "status": task.status,
        "error_message": task.error_message,
        "created_at": task.created_at,
        "updated_at": task.updated_at,
        "audit_result": audit_data,
        "media_result": media_data,
        "risk_level": risk_level,
    }

from fastapi.responses import FileResponse
import os

@router.get("/task/{task_id}/image")
async def get_task_image(task_id: int, db: AsyncSession = Depends(get_db)):
    """根据任务ID返回检测的图片"""
    from app.models import MediaSecurity
    stmt = select(MediaSecurity).where(MediaSecurity.task_id == task_id, MediaSecurity.media_type == 'image')
    result = await db.execute(stmt)
    media = result.scalar_one_or_none()
    
    if not media:
        raise HTTPException(status_code=404, detail="Image not found")
    
    raw_output = media.raw_model_output or {}
    image_path = raw_output.get('image_path')
    
    # 调试输出
    print(f"[DEBUG] image_path from DB: {image_path}")
    print(f"[DEBUG] file exists: {os.path.exists(image_path) if image_path else False}")
    
    if not image_path or not os.path.exists(image_path):
        raise HTTPException(status_code=404, detail="Image file not found")
    
    return FileResponse(image_path)