"""Core task orchestration services."""

import asyncio
import os
import json
import base64
import aiohttp
from datetime import date

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditResult, DailyReport, MediaSecurity, Task
from app.services.ai_clients import AIClient


class TaskService:
    def __init__(self, ai_client: AIClient, image_module=None):
        self.ai_client = ai_client
        self.image_module = image_module

    async def _create_task(self, db: AsyncSession, task_type: str) -> Task:
        task = Task(task_type=task_type, status="PENDING")
        db.add(task)
        await db.commit()
        await db.refresh(task)
        return task

    async def _set_status(self, db: AsyncSession, task: Task, status: str) -> Task:
        task.status = status
        await db.commit()
        await db.refresh(task)
        return task

    async def _mark_failed(self, db: AsyncSession, task_id: int, error: str) -> Task:
        await db.rollback()
        task = await db.get(Task, task_id)
        if task is None:
            raise RuntimeError(f"task {task_id} not found while marking failed")
        task.status = "FAILED"
        task.error_message = error[:500]
        await db.commit()
        await db.refresh(task)
        return task

    async def submit_text(self, db: AsyncSession, text: str, user_id: str = None) -> Task:
        task = await self._create_task(db, "TEXT")

        try:
            task = await self._set_status(db, task, "RUNNING")
            result = await asyncio.wait_for(
                self.ai_client.classify_text(text),
                timeout=self._text_classify_timeout(),
            )

            # 保存 user_id
            if user_id:
                result['user_id'] = user_id

            db.add(
                AuditResult(
                    task_id=task.id,
                    source_type="text",
                    input_text=text,
                    normalized_text=result.get("normalized_text"),
                    category=result.get("category"),
                    is_rumor=result.get("is_rumor"),
                    confidence=result.get("confidence"),
                    raw_model_output=result,
                )
            )
            task.status = "DONE"
            await db.commit()
            await db.refresh(task)
            return task
        except asyncio.TimeoutError:
            return await self._mark_failed(db, task.id, "AI classify timeout")
        except Exception as exc:
            return await self._mark_failed(db, task.id, f"text flow error: {exc}")

    def _text_classify_timeout(self) -> float:
        raw = os.getenv("TEXT_CLASSIFY_TIMEOUT_SECONDS", "").strip()
        if not raw:
            return 15.0
        try:
            timeout = float(raw)
        except ValueError:
            return 15.0
        return timeout if timeout > 0 else 15.0

    # async def submit_audio(self, db: AsyncSession, audio_uri: str, user_id: str = None) -> Task:
    #     print(f"=== submit_audio 被调用, audio_uri={audio_uri} ===")
    #     task = await self._create_task(db, "AUDIO")
    #     try:
    #         task = await self._set_status(db, task, "RUNNING")
            
    #         if audio_uri.startswith('file://'):
    #             audio_path = audio_uri[7:]
    #         else:
    #             audio_path = audio_uri
            
    #         # 本地 Whisper 转写
    #         import whisper
    #         if not hasattr(self, '_whisper_model'):
    #             print("加载 Whisper 模型...")
    #             self._whisper_model = whisper.load_model("base", device="cpu")
    #             print("Whisper 模型加载完成")
            
    #         result = self._whisper_model.transcribe(audio_path, language="zh")
    #         transcription = result["text"]
    #         print(f"转写结果: {transcription}")
            
    #         # 云端伪造检测
    #         with open(audio_path, 'rb') as f:
    #             audio_base64 = base64.b64encode(f.read()).decode()
            
    #         try:
    #             async with aiohttp.ClientSession() as session:
    #                 async with session.post(
    #                     "http://127.0.0.1:8093/predict",
    #                     json={"audio": audio_base64},
    #                     timeout=aiohttp.ClientTimeout(total=10)
    #                 ) as resp:
    #                     data = await resp.json()
    #                 confidence = data.get('confidence', 0)
    #                 verdict = data.get('verdict', 'bonafide')
    #         except Exception as e:
    #             print(f"云端检测失败: {e}")
    #             confidence = 0
    #             verdict = 'bonafide'
            
    #         deepfake_score = confidence / 100.0
    #         alert_level = "HIGH" if verdict == "spoof" else "LOW"
            
    #         raw_output = {
    #             "transcription": transcription,
    #             "detection": {"verdict": verdict, "confidence": confidence}
    #         }
    #         if user_id:
    #             raw_output['user_id'] = user_id
            
    #         db.add(
    #             MediaSecurity(
    #                 task_id=task.id,
    #                 media_type="audio",
    #                 deepfake_score=deepfake_score,
    #                 alert_level=alert_level,
    #                 raw_model_output=raw_output,
    #             )
    #         )
    #         db.add(
    #             AuditResult(
    #                 task_id=task.id,
    #                 source_type="audio",
    #                 input_text=transcription,
    #                 normalized_text=transcription,
    #                 category="normal",
    #                 is_rumor=0,
    #                 confidence=1.0,
    #                 raw_model_output={"transcription": transcription, "user_id": user_id} if user_id else {"transcription": transcription},
    #             )
    #         )
    #         task.status = "DONE"
    #         await db.commit()
    #         await db.refresh(task)
    #         return task
    #     except Exception as exc:
    #         return await self._mark_failed(db, task.id, f"audio flow error: {exc}")
    async def submit_audio(self, db: AsyncSession, audio_uri: str, user_id: str = None) -> Task:
        import traceback
        traceback.print_stack()   # 打印调用栈
        print("submit_audio 被调用，audio_uri =", audio_uri)
        task = await self._create_task(db, "AUDIO")

        try:
            task = await self._set_status(db, task, "RUNNING")

        # 1. 调用音频检测服务（包含 ASR + 伪造检测）
        # 这里复用原来的 AIClient.get_full_audio_result，而不是本地 Whisper
            print("准备调用 get_full_audio_result...")
            full = await asyncio.wait_for(
                self.ai_client.get_full_audio_result(audio_uri),
                timeout=self._audio_flow_timeout(),
        )
            print("get_full_audio_result 返回:", full)
            

            asr_text = str(full.get("transcription") or "").strip()
            detection = full.get("detection") or {}

            print(f"[TaskService] audio transcription = {asr_text!r}")

        # 2. 如果有转写文本，调用文本审核；否则生成默认结果
            if asr_text:
                classify_result = await asyncio.wait_for(
                    self.ai_client.classify_text(asr_text),
                    timeout=self._audio_text_timeout(),
            )
            else:
                print("[TaskService] skip text review because transcription is empty")
                classify_result = self.ai_client.build_skipped_text_result(
                    reason="empty_transcription",
                    text="",
                    provider="text_service" if self.ai_client.text_service_url else "local_mock",
            )
            # 确保默认有 review_action = "pass"
                classify_result["review_action"] = "pass"
                classify_result["hits"] = []
                classify_result["normalized_text"] = ""

        # 3. 处理伪造检测结果，计算 deepfake_score 和 alert_level
            fake_confidence = detection.get("confidence")
            fake_verdict = str(detection.get("verdict", "bonafide")).lower()
            deepfake_score = fake_confidence / 100.0 if fake_confidence is not None else None
            alert_level = "HIGH" if fake_verdict == "spoof" else "LOW"

        # 4. 保存 MediaSecurity
            db.add(
                MediaSecurity(
                    task_id=task.id,
                    media_type="audio",
                    deepfake_score=deepfake_score,
                    alert_level=alert_level,
                    raw_model_output=detection,
                )
            )

        # 5. 保存 AuditResult（必须包含 action 和 hits）
            db.add(
                AuditResult(
                    task_id=task.id,
                    source_type="audio",
                    input_text=asr_text,
                    normalized_text=classify_result.get("normalized_text"),
                    category=classify_result.get("category"),
                    is_rumor=classify_result.get("is_rumor"),
                    confidence=classify_result.get("confidence"),
                    raw_model_output={
                        "audio_result": full,
                        "text_review": classify_result,
                },
                    action=classify_result.get("review_action"),   # 关键
                    hits=classify_result.get("hits", []),          # 关键
            )
        )

            task.status = "DONE"
            await db.commit()
            await db.refresh(task)
            return task

        except asyncio.TimeoutError:
            return await self._mark_failed(db, task.id, "audio flow timeout")
        except Exception as exc:
            import traceback
            traceback.print_exc()
            print(f"[ERROR] Audio task {task.id} failed: {exc}")
            return await self._mark_failed(db, task.id, f"audio flow error: {exc}")

    async def submit_image(self, db: AsyncSession, image_uri: str, user_id: str = None) -> Task:
        task = await self._create_task(db, "IMAGE")

        try:
            task = await self._set_status(db, task, "RUNNING")
            
            from app.services.my_image_audit import get_engine
            engine = get_engine()
            
            if image_uri.startswith('file://'):
                image_path = image_uri[7:]
            else:
                image_path = image_uri
            
            result = engine.get_audit_result(image_path)
            
            # 保存图片路径和 user_id
            result['image_path'] = image_path
            if user_id:
                result['user_id'] = user_id
            
            db.add(
                MediaSecurity(
                    task_id=task.id,
                    media_type="image",
                    nsfw_score=result.get("nsfw_score"),
                    yolo_objects=json.dumps({"objects": result.get("yolo_objects", [])}),
                    alert_level=result.get("alert_level"),
                    raw_model_output=result,
                )
            )
            task.status = "DONE"
            await db.commit()
            await db.refresh(task)
            return task
        except asyncio.TimeoutError:
            return await self._mark_failed(db, task.id, "image flow timeout")
        except Exception as exc:
            return await self._mark_failed(db, task.id, f"image flow error: {exc}")

    async def generate_daily_report(self, db: AsyncSession) -> DailyReport:
        today = date.today()

        total = await db.scalar(select(func.count(Task.id)))
        done = await db.scalar(
            select(func.count(Task.id)).where(Task.status == "DONE")
        )
        failed = await db.scalar(
            select(func.count(Task.id)).where(Task.status == "FAILED")
        )
        rumors = await db.scalar(
            select(func.count(AuditResult.id)).where(AuditResult.is_rumor == 1)
        )
        high_risk_media = await db.scalar(
            select(func.count(MediaSecurity.id)).where(MediaSecurity.alert_level == "HIGH")
        )

        markdown = (
            f"# Daily Monitor Report ({today})\n\n"
            "## Count Summary\n"
            f"- Total Tasks: {int(total or 0)}\n"
            f"- Completed: {int(done or 0)}\n"
            f"- Failed: {int(failed or 0)}\n\n"
            "## Risk Summary\n"
            f"- Rumor Count: {int(rumors or 0)}\n"
            f"- High Risk Media: {int(high_risk_media or 0)}\n"
        )

        existing = await db.scalar(select(DailyReport).where(DailyReport.report_date == today))
        if existing:
            existing.markdown_content = markdown
            existing.markdown_path = f"/reports/{today}.md"
            await db.commit()
            await db.refresh(existing)
            return existing

        report = DailyReport(
            report_date=today,
            markdown_content=markdown,
            markdown_path=f"/reports/{today}.md",
        )
        db.add(report)
        await db.commit()
        await db.refresh(report)
        return report

    async def dashboard_stats(self, db: AsyncSession) -> dict:
        total = await db.scalar(select(func.count(Task.id)))
        text_count = await db.scalar(
            select(func.count(Task.id)).where(Task.task_type == "TEXT")
        )
        audio_count = await db.scalar(
            select(func.count(Task.id)).where(Task.task_type == "AUDIO")
        )
        image_count = await db.scalar(
            select(func.count(Task.id)).where(Task.task_type == "IMAGE")
        )
        completed = await db.scalar(
            select(func.count(Task.id)).where(Task.status == "DONE")
        )
        failed = await db.scalar(
            select(func.count(Task.id)).where(Task.status == "FAILED")
        )
        rumors = await db.scalar(
            select(func.count(AuditResult.id)).where(AuditResult.is_rumor == 1)
        )
        high_risk_media = await db.scalar(
            select(func.count(MediaSecurity.id)).where(MediaSecurity.alert_level == "HIGH")
        )

        return {
            "date": str(date.today()),
            "total_tasks": int(total or 0),
            "text_tasks": int(text_count or 0),
            "audio_tasks": int(audio_count or 0),
            "image_tasks": int(image_count or 0),
            "completed_tasks": int(completed or 0),
            "failed_tasks": int(failed or 0),
            "rumor_count": int(rumors or 0),
            "high_risk_media_count": int(high_risk_media or 0),
        }

    async def recent_text_results(self, db: AsyncSession, limit: int = 20) -> list[dict]:
        stmt = (
            select(AuditResult, Task)
            .join(Task, Task.id == AuditResult.task_id)
            .where(AuditResult.source_type == "text")
            .order_by(desc(AuditResult.created_at))
            .limit(limit)
        )
        rows = (await db.execute(stmt)).all()
        return [self._serialize_text_result(audit, task) for audit, task in rows]

    async def text_result_by_task_id(self, db: AsyncSession, task_id: int) -> dict | None:
        stmt = (
            select(AuditResult, Task)
            .join(Task, Task.id == AuditResult.task_id)
            .where(AuditResult.task_id == task_id, AuditResult.source_type == "text")
        )
        row = (await db.execute(stmt)).first()
        if row is None:
            return None
        audit, task = row
        return self._serialize_text_result(audit, task)

    def _serialize_text_result(self, audit: AuditResult, task: Task) -> dict:
        raw = audit.raw_model_output or {}
        hits = raw.get("hits") if isinstance(raw, dict) else []
        if not isinstance(hits, list):
            hits = []
        return {
            "task_id": audit.task_id,
            "status": task.status,
            "input_text": audit.input_text,
            "normalized_text": audit.normalized_text,
            "category": audit.category,
            "is_rumor": audit.is_rumor,
            "confidence": audit.confidence,
            "review_action": raw.get("review_action") if isinstance(raw, dict) else None,
            "review_category": raw.get("review_category") if isinstance(raw, dict) else None,
            "hits": [str(hit) for hit in hits],
            "created_at": audit.created_at,
            "user_id": raw.get("user_id"),
        }
    def _audio_flow_timeout(self) -> float:
        return 30.0   # 或从环境变量读取 
    