import asyncio
import base64
import binascii
import json
import os
import uuid
from datetime import datetime
from pathlib import Path
from urllib import error, request
from sqlalchemy.orm import Session

import httpx
from fastapi import WebSocket
from sqlalchemy import select, func, desc

from backend.database import IMAGE_DIR, VOICE_DIR
from backend.models import Message, User
import base64
import aiohttp
import asyncio

_processing_audio_files = set()
_processing_audio_files_lock = asyncio.Lock()


# ========== 配置常量 ==========
HIGH_RISK_ACTIONS = {"block"}


class ConnectionManager:
    def __init__(self) -> None:
        self.active_rooms: dict[str, dict[str, WebSocket]] = {}
        self.lock = asyncio.Lock()

    async def connect(self, room: str, username: str, websocket: WebSocket) -> None:
        async with self.lock:
            room_clients = self.active_rooms.setdefault(room, {})
            if username in room_clients:
                raise ValueError(f"Username already online: {username}")
            await websocket.accept()
            room_clients[username] = websocket

    async def disconnect(self, room: str, username: str) -> None:
        async with self.lock:
            room_clients = self.active_rooms.get(room, {})
            room_clients.pop(username, None)
            if not room_clients and room in self.active_rooms:
                self.active_rooms.pop(room, None)

    async def broadcast(self, room: str, payload: dict) -> None:
        async with self.lock:
            room_clients = list(self.active_rooms.get(room, {}).items())

        stale_users: list[str] = []
        for username, websocket in room_clients:
            try:
                await websocket.send_json(payload)
            except Exception:
                stale_users.append(username)

        for username in stale_users:
            await self.disconnect(room, username)

    def list_users(self, room: str) -> list[str]:
        return sorted(self.active_rooms.get(room, {}).keys())


manager = ConnectionManager()


def get_or_create_user(db: Session, username: str) -> User:
    user = db.scalar(select(User).where(User.username == username))
    if user is None:
        user = User(
            username=username,
            high_risk_count=0,
            # medium_risk_count=0,
            is_banned=False,
            banned_at=None,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


def upsert_user(db: Session, username: str) -> User:
    user = get_or_create_user(db, username)
    user.last_seen_at = datetime.utcnow()
    db.commit()
    db.refresh(user)
    return user


def ensure_user_not_banned(db: Session, username: str) -> User:
    user = get_or_create_user(db, username)
    if bool(getattr(user, "is_banned", False)):
        raise PermissionError("账号已封禁")
    return user


def register_high_risk_and_maybe_ban(db: Session, username: str) -> User:
    user = get_or_create_user(db, username)
    current = int(getattr(user, "high_risk_count", 0) or 0) + 1
    user.high_risk_count = current
    user.last_seen_at = datetime.utcnow()

    if current > 5 and not bool(getattr(user, "is_banned", False)):
        user.is_banned = True
        user.banned_at = datetime.utcnow()

    db.commit()
    db.refresh(user)
    return user

# 中风险拦截 
def register_medium_risk_and_maybe_ban(db: Session, username: str) -> User:
    user = get_or_create_user(db, username)
    current = int(getattr(user, "medium_risk_count", 0) or 0) + 1
    user.medium_risk_count = current
    user.last_seen_at = datetime.utcnow()

    if current >= 10 and not bool(getattr(user, "is_banned", False)):
        user.is_banned = True
        user.banned_at = datetime.utcnow()

    db.commit()
    db.refresh(user)
    return user


def serialize_message(message: Message, client_message_id: str | None = None) -> dict:
    media_url = f"/media/{message.file_path}" if message.file_path else None
    return {
        "type": message.message_type,
        "room": message.room_name,
        "username": message.username,
        "content": message.text_content,
        "file_name": message.file_name,
        "mime_type": message.mime_type,
        "media_url": media_url,
        "created_at": message.created_at.isoformat(),
        "message_id": message.id,
        "client_message_id": client_message_id,
    }


def create_error_event(
    room: str,
    content: str,
    client_message_id: str | None = None,
) -> dict:
    return {
        "type": "error",
        "room": room,
        "username": "system",
        "content": content,
        "file_name": None,
        "mime_type": None,
        "media_url": None,
        "created_at": datetime.utcnow().isoformat(),
        "message_id": None,
        "client_message_id": client_message_id,
    }


def create_system_event(room: str, content: str) -> dict:
    return {
        "type": "system",
        "room": room,
        "username": "system",
        "content": content,
        "file_name": None,
        "mime_type": None,
        "media_url": None,
        "created_at": datetime.utcnow().isoformat(),
        "message_id": None,
    }


def create_presence_event(room: str, users: list[str]) -> dict:
    return {
        "type": "presence",
        "room": room,
        "username": "system",
        "content": None,
        "file_name": None,
        "mime_type": None,
        "media_url": None,
        "users": users,
        "created_at": datetime.utcnow().isoformat(),
        "message_id": None,
    }


def create_moderation_event(
    room: str,
    message_id: int,
    task_id: int,
    moderation_action: str,
    moderation_category: str | None,
    confidence: float | None,
    hits: list[str],
) -> dict:
    return {
        "type": "moderation",
        "room": room,
        "username": "system",
        "content": None,
        "file_name": None,
        "mime_type": None,
        "media_url": None,
        "created_at": datetime.utcnow().isoformat(),
        "message_id": message_id,
        "task_id": task_id,
        "moderation_action": moderation_action,
        "moderation_category": moderation_category,
        "confidence": confidence,
        "hits": hits,
    }


def save_text_message(
    db: Session,
    room: str,
    username: str,
    content: str,
    auto_submit_moderation: bool = False,
    client_message_id: str | None = None,
) -> dict:
    message = Message(
        room_name=room,
        username=username,
        message_type="text",
        text_content=content,
    )
    db.add(message)
    db.commit()
    db.refresh(message)

    if auto_submit_moderation:
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(forward_text_to_monitor(room, message.id, content))
        except RuntimeError:
            pass

    return serialize_message(message, client_message_id=client_message_id)


def save_media_message(
    db: Session,
    room: str,
    username: str,
    message_type: str,
    file_name: str,
    mime_type: str,
    content_base64: str,
) -> dict:
    print(f"[DEBUG] save_media_message 被调用: message_type={message_type}")
    try:
        raw = base64.b64decode(content_base64.encode("utf-8"), validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("Invalid base64 content") from exc

    extension = Path(file_name).suffix or (".webm" if message_type == "voice" else ".bin")
    stored_name = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex}{extension}"
    target_dir = IMAGE_DIR if message_type == "image" else VOICE_DIR
    absolute_path = target_dir / stored_name
    absolute_path.write_bytes(raw)

    relative_path = absolute_path.relative_to(target_dir.parent)
    message = Message(
        room_name=room,
        username=username,
        message_type=message_type,
        file_name=file_name,
        mime_type=mime_type,
        file_path=relative_path.as_posix(),
    )
    db.add(message)
    db.commit()
    db.refresh(message)

    if message_type == "image":
        asyncio.create_task(forward_image_to_monitor(room, message.id, str(absolute_path)))

    if message_type == "voice":
        asyncio.create_task(forward_audio_to_monitor(room, message.id, str(absolute_path)))

    return serialize_message(message)


def fetch_recent_messages(db: Session, room: str, limit: int = 50) -> list[dict]:
    rows = db.scalars(
        select(Message)
        .where(Message.room_name == room)
        .order_by(Message.created_at.desc())
        .limit(limit)
    ).all()
    return [serialize_message(row) for row in reversed(rows)]


def _monitor_api_base() -> str:
    return os.getenv("MONITOR_SYSTEM_API_BASE", "http://127.0.0.1:8000").rstrip("/")


def _submit_text_to_monitor(content: str, username: str = None) -> dict:
    url = f"{_monitor_api_base()}/api/v1/task/text"
    body = {"text": content}
    if username:
        body["user_id"] = username
    payload = json.dumps(body).encode("utf-8")
    req = request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=8) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"monitor_system HTTP {exc.code}: {detail}") from exc
    except error.URLError as exc:
        raise RuntimeError(f"monitor_system unavailable: {exc.reason}") from exc


def _submit_image_to_monitor(image_path: str, username: str = None) -> dict:
    url = f"{_monitor_api_base()}/api/v1/task/image"
    payload = {"image_uri": f"file://{image_path}"}
    if username:
        payload["user_id"] = username
    payload_json = json.dumps(payload).encode("utf-8")
    req = request.Request(
        url,
        data=payload_json,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=8) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"monitor_system HTTP {exc.code}: {detail}") from exc
    except error.URLError as exc:
        raise RuntimeError(f"monitor_system unavailable: {exc.reason}") from exc


def _submit_audio_to_monitor(audio_path: str, username: str = None) -> dict:
    url = f"{_monitor_api_base()}/api/v1/task/audio"
    payload = {"audio_uri": f"file://{audio_path}"}
    if username:
        payload["user_id"] = username
    payload_json = json.dumps(payload).encode("utf-8")
    req = request.Request(
        url,
        data=payload_json,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=8) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"monitor_system HTTP {exc.code}: {detail}") from exc
    except error.URLError as exc:
        raise RuntimeError(f"monitor_system unavailable: {exc.reason}") from exc

async def _call_audio_detection_directly(audio_file_path: str) -> str:
    """直接调用 detect_final.py 获取语音伪造判定 (verdict)"""
    try:
        with open(audio_file_path, 'rb') as f:
            audio_base64 = base64.b64encode(f.read()).decode()
        async with aiohttp.ClientSession() as session:
            payload = {"source_type": "base64", "source": audio_base64, "async": False}
            async with session.post("http://127.0.0.1:8093/detect", json=payload, timeout=aiohttp.ClientTimeout(total=45)) as resp:
                data = await resp.json()
                verdict = data.get("detection", {}).get("verdict", "bonafide")
                return verdict
    except Exception as e:
        print(f"Direct audio detection error: {e}")
        return "bonafide"  # 出错时默认不拦截

def _first_non_empty(*values):
    for value in values:
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
        if isinstance(value, list) and not value:
            continue
        if isinstance(value, dict) and not value:
            continue
        return value
    return None


def _risk_level_to_action(value: str | None) -> str | None:
    text = str(value or "").strip().lower()
    if not text:
        return None

    high_tokens = {"高风险", "high", "high_risk", "high-risk"}
    mid_tokens = {"中风险", "medium", "mid", "medium_risk", "medium-risk"}
    low_tokens = {"低风险", "low", "low_risk", "low-risk", "normal", "safe", "pass"}

    if text in high_tokens:
        return "block"
    if text in mid_tokens:
        return "review"
    if text in low_tokens:
        return "pass"
    return None


def _normalize_hits(value) -> list[str]:
    if value is None:
        return []

    if isinstance(value, list):
        items: list[str] = []
        for item in value:
            if isinstance(item, str):
                if item.strip():
                    items.append(item.strip())
            elif isinstance(item, dict):
                label = _first_non_empty(
                    item.get("label"),
                    item.get("name"),
                    item.get("tag"),
                    item.get("category"),
                    item.get("risk_label"),
                    item.get("review_category"),
                    item.get("type"),
                )
                if label:
                    items.append(str(label).strip())
            else:
                text = str(item).strip()
                if text:
                    items.append(text)
        return items

    if isinstance(value, dict):
        label = _first_non_empty(
            value.get("label"),
            value.get("name"),
            value.get("tag"),
            value.get("category"),
            value.get("risk_label"),
            value.get("review_category"),
            value.get("type"),
        )
        return [str(label).strip()] if label else []

    text = str(value).strip()
    return [text] if text else []


def _flatten_string_values(value) -> list[str]:
    values: list[str] = []

    if value is None:
        return values

    if isinstance(value, str):
        text = value.strip()
        if text:
            values.append(text)
        return values

    if isinstance(value, list):
        for item in value:
            values.extend(_flatten_string_values(item))
        return values

    if isinstance(value, dict):
        for item in value.values():
            values.extend(_flatten_string_values(item))
        return values

    text = str(value).strip()
    if text:
        values.append(text)
    return values


def _contains_high_risk_signal(*values) -> bool:
    high_risk_keywords = [
        "辱骂", "辱骂类", "abuse", "insult", "hate", "threat",
        "violence", "violent", "porn", "adult", "political",
        "scam", "fraud", "extrem", "仇恨", "威胁", "色情", "诈骗",
        "涉黄", "nsfw", "weapon", "武器", "违禁", "违规",
        "HIGH", "high", "CRITICAL", "critical", "BLOCK", "block",
    ]

    texts: list[str] = []
    for value in values:
        texts.extend(_flatten_string_values(value))

    lowered = [text.lower() for text in texts]
    return any(
        keyword in text
        for text in lowered
        for keyword in high_risk_keywords
    )


def _contains_low_risk_signal(*values) -> bool:
    low_risk_keywords = [
        "低风险", "normal", "safe", "pass", "ok", "clean",
    ]

    texts: list[str] = []
    for value in values:
        texts.extend(_flatten_string_values(value))

    lowered = [text.lower() for text in texts]
    return any(
        keyword in text
        for text in lowered
        for keyword in low_risk_keywords
    )



def _extract_monitor_result(data: dict, task_type: str) -> dict:
    audit = data.get("audit_result") or {}
    media_result = data.get("media_result") or {}
    
    review_action = _first_non_empty(
        data.get("review_action"),
        data.get("moderation_action"),
        data.get("final_action"),
        data.get("action"),
        audit.get("review_action"),
        audit.get("final_action"),
        audit.get("action"),
    )

    print(f"[DEBUG] review_action 原始值: review_action={review_action}, data.get('review_action')={data.get('review_action')}")

    # 原有 risk_level 获取逻辑（保持不变，用于非音频任务）
    risk_level = _first_non_empty(
        data.get("risk_level"),
        data.get("riskLevel"),
        data.get("level"),
        audit.get("risk_level"),
        audit.get("riskLevel"),
        audit.get("level"),
    )
    
    # 如果尚未确定 risk_level，则尝试从 alert_level 映射（原逻辑）
    if not risk_level:
        alert_level = _first_non_empty(
            data.get("alert_level"),
            media_result.get("alert_level"),
        )
        if alert_level:
            if alert_level.upper() == "HIGH":
                risk_level = "high"
            elif alert_level.upper() == "MEDIUM":
                risk_level = "medium"
            else:
                risk_level = "low"

    # ========== 新增：音频任务专用风险等级覆盖（不影响文本/图片） ==========
    if task_type == "audio":
        # 获取语音伪造检测结果（verdict）
        raw_model_output = media_result.get("raw_model_output") or {}
        detection = raw_model_output.get("detection") or {}
        verdict = detection.get("verdict", "bonafide")
        
        # 根据语音伪造和文本审核结果重新计算风险等级
        if verdict == "spoof" or review_action == "block":
            risk_level = "high"
        elif review_action == "review":
            risk_level = "medium"
        else:
            risk_level = "low"
    # ===============================================================

    review_category = _first_non_empty(
        data.get("review_category"),
        data.get("moderation_category"),
        data.get("category"),
        audit.get("review_category"),
        audit.get("category"),
    )
    
    confidence = _first_non_empty(
        data.get("confidence"),
        audit.get("confidence"),
        data.get("score"),
        audit.get("score"),
    )
    
    input_text = _first_non_empty(
        data.get("input_text"),
        audit.get("input_text"),
        audit.get("text"),
    )
    
    
    normalized_text = _first_non_empty(
        data.get("normalized_text"),
        audit.get("normalized_text"),
        data.get("raw_detail", {}).get("normalized_text"),
        data.get("raw_detail", {}).get("audit_result", {}).get("normalized_text"),
    )
    print(f"[DEBUG] _extract_monitor_result: normalized_text={normalized_text}")
    is_rumor = _first_non_empty(
        data.get("is_rumor"),
        audit.get("is_rumor"),
    )
    
    user_id = _first_non_empty(
        data.get("user_id"),
        data.get("username"),
        data.get("uid"),
        data.get("userid"),
        audit.get("user_id"),
        audit.get("username"),
        audit.get("uid"),
        audit.get("userid"),
    )
    
    hits = []
    root_hits = data.get("hits")
    if root_hits:
        if isinstance(root_hits, list):
            hits.extend([str(h) for h in root_hits])
        elif isinstance(root_hits, str):
            hits.append(root_hits)
    
    audit_hits = audit.get("hits")
    if audit_hits:
        if isinstance(audit_hits, list):
            hits.extend([str(h) for h in audit_hits])
        elif isinstance(audit_hits, str):
            hits.append(audit_hits)
    
    hits = list(dict.fromkeys(hits))
    
    alert_level = media_result.get("alert_level") or data.get("alert_level")
    nsfw_score = media_result.get("nsfw_score") or data.get("nsfw_score")
    
    # 确保 alert_level 有默认值
    if alert_level is None:
        alert_level = "LOW"

    # 根据 alert_level 优先设置 review_action 修改图片警告（原逻辑，保留）
    if not review_action:
        if alert_level == "MEDIUM":
            review_action = "review"
        elif alert_level == "HIGH":
            review_action = "block"

    normalized_action = str(review_action or "").strip().lower()
    
    if not normalized_action:
        if hits or (review_category and review_category not in ("normal", "safe", "pass")):
            normalized_action = "review"
        elif is_rumor in (1, "1", True, "true"):
            normalized_action = "review"
        else:
            normalized_action = "pass"
    
    normalized_status = str(data.get("status") or "").upper()
    
    result = {
        "task_id": int(data.get("task_id") or data.get("id") or 0),
        "status": normalized_status,
        "user_id": user_id,
        "username": user_id,
        "input_text": input_text,
        "normalized_text": normalized_text,
        "category": review_category or (f"IMAGE_{alert_level}" if alert_level else None),
        "is_rumor": is_rumor,
        "confidence": confidence,
        "review_action": normalized_action,
        "review_category": str(review_category) if review_category is not None else None,
        "risk_level": str(risk_level) if risk_level is not None else None,
        "hits": hits,
        "created_at": data.get("created_at"),
        "raw_detail": data,
        "nsfw_score": nsfw_score,
        "alert_level": alert_level,
    }
    
    if result["status"] == "DONE":
        pass
    
    return result


def _fetch_text_result(task_id: int) -> dict:
    try:
        recent_url = f"{_monitor_api_base()}/api/v1/task/text/recent?limit=100"
        req = request.Request(recent_url, method="GET")
        with request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if isinstance(data, list):
                for item in data:
                    item_id = item.get("task_id") or item.get("id")
                    if item_id == task_id:
                        print(f"[Text] Found task {task_id} in recent list")
                        # 直接返回原始数据，不做任何转换
                        return item
    except Exception as e:
        print(f"[Text] Failed to fetch recent list: {e}")

    endpoints = [
        f"{_monitor_api_base()}/api/v1/task/text/{task_id}",
        f"{_monitor_api_base()}/api/v1/task/{task_id}",
    ]
    
    for url in endpoints:
        try:
            req = request.Request(url, method="GET")
            with request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                print(f"[Text] Got response from {url}")
                return data
        except error.HTTPError as exc:
            if exc.code == 404:
                continue
            raise
        except Exception as e:
            continue
    
    raise RuntimeError(f"Failed to fetch task {task_id}")



def _fetch_media_result(task_id: int, task_type: str) -> dict:

    fallback_url = f"{_monitor_api_base()}/api/v1/task/{task_id}"
    fallback_req = request.Request(fallback_url, method="GET")
    with request.urlopen(fallback_req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        result = _extract_monitor_result(data, task_type)
        print(f"[DEBUG] _fetch_media_result (fallback) result review_action: {result.get('review_action')}")
        if result.get("review_action") is None:
            audit = data.get("audit_result") or {}
            if audit.get("review_action"):
                result["review_action"] = audit["review_action"]
                result["review_category"] = audit.get("review_category") or audit.get("category")
                result["hits"] = audit.get("hits", [])
                result["normalized_text"] = audit.get("normalized_text")
                result["confidence"] = audit.get("confidence")
            elif data.get("review_action"):
                result["review_action"] = data["review_action"]
        
        # 新增：根据 alert_level 设置 review_action
        if result.get("review_action") is None or result.get("review_action") == "pass":
            alert_level = result.get("alert_level", "").upper()
            if alert_level == "MEDIUM":
                result["review_action"] = "review"
            elif alert_level == "HIGH":
                result["review_action"] = "block"
        
        return result


def save_media_file_for_review(
    message_type: str,
    file_name: str,
    content_base64: str,
) -> Path:
    try:
        raw = base64.b64decode(content_base64.encode("utf-8"), validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("Invalid base64 content") from exc

    extension = Path(file_name).suffix or (".webm" if message_type == "voice" else ".bin")
    stored_name = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex}{extension}"
    target_dir = IMAGE_DIR if message_type == "image" else VOICE_DIR
    absolute_path = target_dir / stored_name
    absolute_path.write_bytes(raw)
    return absolute_path


def remove_media_file(file_path: str | Path | None) -> None:
    if not file_path:
        return
    path = Path(file_path)
    try:
        if path.exists():
            path.unlink()
    except Exception:
        pass

# 保存图片消息到数据库
def save_media_message_from_file(
    db: Session,
    room: str,
    username: str,
    message_type: str,
    file_name: str,
    mime_type: str,
    absolute_path: str | Path,
    client_message_id: str | None = None,
) -> dict:

    path = Path(absolute_path)
    target_dir = IMAGE_DIR if message_type == "image" else VOICE_DIR
    relative_path = path.relative_to(target_dir.parent)

    message = Message(
        room_name=room,
        username=username,
        message_type=message_type,
        file_name=file_name,
        mime_type=mime_type,
        file_path=relative_path.as_posix(),
    )

    db.add(message)
    db.commit()
    db.refresh(message)

    return serialize_message(message, client_message_id=client_message_id)

def get_banned_users(db: Session, limit: int = 50) -> dict:
    total = db.scalar(
        select(func.count()).select_from(User).where(User.is_banned.is_(True))
    ) or 0

    users = db.scalars(
        select(User)
        .where(User.is_banned.is_(True))
        .order_by(desc(User.banned_at), desc(User.id))
        .limit(limit)
    ).all()

    return {
        "total": int(total),
        "items": [
            {
                "user_id": user.id,
                "username": user.username,
                "high_risk_count": int(user.high_risk_count or 0),
                "banned_at": user.banned_at.isoformat() if user.banned_at else None,
                "created_at": user.created_at.isoformat() if user.created_at else None,
                "last_seen_at": user.last_seen_at.isoformat() if user.last_seen_at else None,
            }
            for user in users
        ],
    }

async def review_text_before_publish(content: str, username: str = None) -> dict:
    print(f"[DEBUG] review_text_before_publish called with content: '{content}', username: '{username}'")
    
    submit_result = await asyncio.to_thread(_submit_text_to_monitor, content, username)
    print(f"[DEBUG] Submit text result: {json.dumps(submit_result, ensure_ascii=False, indent=2)}")
    
    task_id = int(submit_result["task_id"])
    print(f"[DEBUG] Text task_id: {task_id}")
    
    initial_status = submit_result.get("status")
    if initial_status == "FAILED":
        print(f"[Text] Task {task_id} submitted with FAILED status, waiting for potential recovery...")
        await asyncio.sleep(2)
    
    result = None
    max_attempts = 60
    for i in range(max_attempts):
        print(f"[DEBUG] Polling text task {task_id}, attempt {i+1}/{max_attempts}")
        
        try:
            current = await asyncio.to_thread(_fetch_text_result, task_id)
        except Exception as e:
            print(f"[DEBUG] Error fetching task {task_id}: {e}")
            await asyncio.sleep(0.5)
            continue
        
        print(f"[DEBUG] Poll result for task {task_id}, attempt {i+1}: status={current.get('status')}, action={current.get('review_action')}, risk_level={current.get('risk_level')}, user_id={current.get('user_id')}")

        if current.get("status") == "DONE":
            result = current
            print(f"[DEBUG] Text task {task_id} DONE")
            break

        if current.get("status") == "FAILED":
            print(f"[DEBUG] Text task {task_id} FAILED on attempt {i+1}, will retry...")
            await asyncio.sleep(1)
            continue

        await asyncio.sleep(0.5)

    if not result:
        print(f"[DEBUG] Text task {task_id} still not completed after {max_attempts} attempts")
        result = {
            "task_id": task_id,
            "status": "TIMEOUT_OR_FAILED",
            "user_id": username,
            "username": username,
            "input_text": content,
            "normalized_text": content,
            "category": "unknown",
            "is_rumor": 0,
            "confidence": 1.0,
            "review_action": "review",
            "review_category": "pending_review",
            "risk_level": "medium",
            "hits": ["system_error_or_timeout"],
            "created_at": datetime.utcnow().isoformat(),
            "raw_detail": {},
            "nsfw_score": None,
            "alert_level": None,
        }
        print(f"[Text] Returning conservative result for task {task_id}: action=review, risk_level=medium, user_id={username}")

    if result:
        if not result.get("user_id"):
            result["user_id"] = username
            result["username"] = username
            print(f"[DEBUG] Override user_id to: {username}")
        
        if "raw_detail" in result and isinstance(result["raw_detail"], dict):
            if not result["raw_detail"].get("user_id"):
                result["raw_detail"]["user_id"] = username
                result["raw_detail"]["username"] = username

    print(f"[DEBUG] Final text review result: action={result.get('review_action')}, risk_level={result.get('risk_level')}, user_id={result.get('user_id')}, category={result.get('review_category')}")
    return result


async def review_image_before_publish(image_path: str, username: str = None) -> dict:
    submit_result = await asyncio.to_thread(_submit_image_to_monitor, image_path, username)
    task_id = int(submit_result["task_id"])

    result = None
    for _ in range(120):

        current = await asyncio.to_thread(_fetch_media_result, task_id, "image")

        if current.get("status") == "DONE":
            result = current
            break

        if current.get("status") == "FAILED":
            raise RuntimeError(f"image moderation failed: task_id={task_id}")

        await asyncio.sleep(0.5)

    if not result:
        raise RuntimeError(f"image moderation timeout: task_id={task_id}")

    return result



async def review_audio_before_publish(audio_path: str, username: str = None) -> dict:
    submit_result = await asyncio.to_thread(_submit_audio_to_monitor, audio_path, username)
    print(f"[DEBUG] submit_result = {submit_result}")
    task_id = int(submit_result["task_id"])
    print(f"[DEBUG] task_id = {task_id}")
    result = None
    for _ in range(120):   # 最多等待 60 秒
        current = await asyncio.to_thread(_fetch_media_result, task_id, "audio")
        print(f"[DEBUG] current full: {current}") 
        if current.get("status") == "DONE":
            # 关键修改：必须等到 review_action 不为 None 才退出
            if current.get("review_action") is not None:
                result = current
                break
            else:
                # 数据还未完全就绪，继续等待
                await asyncio.sleep(0.5)
                continue
        if current.get("status") == "FAILED":
            raise RuntimeError(f"audio moderation failed: task_id={task_id}")
        await asyncio.sleep(0.5)
    if not result:
        raise RuntimeError(f"audio moderation timeout or incomplete: task_id={task_id}")
    
   # 正确做法：直接使用 media_result 中的 alert_level
    raw_detail = result.get("raw_detail", {})
    media_result = raw_detail.get("media_result", {})
    if media_result.get("alert_level"):
        result["alert_level"] = media_result["alert_level"]

    print(f"[DEBUG] final result before return: {result}")
    return result

def is_high_risk_text_result(result: dict) -> bool:
    action = str(result.get("review_action") or "").lower().strip()
    risk_level = str(result.get("risk_level") or "").lower().strip()

    if action in {"block"}:
        return True

    if risk_level in {"高风险", "high", "high_risk", "high-risk"}:
        return True

    return False


def is_high_risk_media_result(result: dict) -> bool:
    # 优先检查语音伪造检测结果（从 raw_json 中提取）
    raw_json = result.get("raw_json", {})
    raw_model_output = raw_json.get("raw_model_output", {})
    detection = raw_model_output.get("detection", {})
    verdict = detection.get("verdict", "").lower()
    if verdict == "spoof":
        return True

    # 原有逻辑（文本审核、图像等）
    action = str(result.get("review_action") or "").lower().strip()
    risk_level = str(result.get("risk_level") or "").lower().strip()

    if action == "block":
        return True

    if risk_level in {"高风险", "high", "high_risk", "high-risk"}:
        return True

    return False


async def forward_text_to_monitor(
    room: str,
    message_id: int,
    content: str,
    username: str | None = None,
) -> None:
    try:
        submit_result = await asyncio.to_thread(_submit_text_to_monitor, content, username)
        task_id = int(submit_result["task_id"])
        print(
            f"[Text] submitted to monitor: "
            f"message_id={message_id}, username={username}, task_id={task_id}"
        )

        result = None
        for _ in range(40):
            try:
                current = await asyncio.to_thread(_fetch_text_result, task_id)

                if current.get("status") == "DONE":
                    result = current
                    print(f"[Text] moderation result ready: task_id={task_id}, result={result}")
                    break

                if current.get("status") == "FAILED":
                    print(f"[Text] moderation failed in monitor: task_id={task_id}")
                    return

            except Exception as e:
                print(f"[Text] poll error: task_id={task_id}, error={type(e).__name__}: {e}")

            await asyncio.sleep(0.5)

        if not result:
            print(f"[Text] moderation result timeout: task_id={task_id}")
            return

        await manager.broadcast(
            room,
            create_moderation_event(
                room=room,
                message_id=message_id,
                task_id=task_id,
                moderation_action=str(result.get("review_action") or "pass"),
                moderation_category=result.get("review_category") or result.get("category"),
                confidence=result.get("confidence"),
                # hits=[str(hit) for hit in (result.get("hits") or [])],
                hits=result.get("hits", []),
            ),
        )
    except Exception as e:
        print(f"[Text] moderation failed: {type(e).__name__}: {e}")


async def forward_image_to_monitor(room: str, message_id: int, image_path: str) -> None:
    """异步转发图像到监控系统，并根据检测结果决定是否拦截"""
    print(f"[DEBUG] forward_image_to_monitor 被调用: message_id={message_id}")
    try:
        result = await review_image_before_publish(image_path)
        
        task_id = result.get("task_id", 0)
        action = result.get("review_action", "pass")
        risk_level = result.get("risk_level", "low")
        
        # 广播审核结果
        await manager.broadcast(
            room,
            create_moderation_event(
                room=room,
                message_id=message_id,
                task_id=task_id,
                moderation_action=action,
                moderation_category=result.get("review_category"),
                confidence=result.get("confidence"),
                hits=result.get("hits", []),
            ),
        )
        
        from backend.database import SessionLocal
        db = SessionLocal()
        try:
            msg = db.get(Message, message_id)
            print(f"[DEBUG] msg = {msg}")
            if not msg:
                return
            
            print(f"[DEBUG] action={action}, risk_level={risk_level}")
            print(f"[DEBUG] action == 'review' = {action == 'review'}")
            print(f"[DEBUG] risk_level in list = {risk_level in ['medium', '中风险']}")


            # 中风险拦截
            if action == "review" or risk_level in ["medium", "中风险"]:
                print("[DEBUG] 条件满足，进入中风险累计")
                user = register_medium_risk_and_maybe_ban(db, msg.username)
                medium_count = getattr(user, "medium_risk_count", 0)
                remaining = 10 - medium_count
                remaining = max(remaining, 0)
                
                if getattr(user, "is_banned", False):
                    await manager.broadcast(
                        room,
                        create_system_event(room, f"用户 {msg.username} 因多次发送中风险内容已被封禁。")
                    )
                else:
                    warning_msg = f"⚠️ 你的图片包含中风险内容，当前中风险次数 {medium_count}/10，再触发 {remaining} 次将被封号。"
                    await manager.broadcast(
                        room,
                        create_system_event(room, warning_msg)
                    )
                    print(f"用户 {msg.username} 中风险次数: {medium_count}")
            
            # 高风险：拦截并增加高风险计数
            if action in HIGH_RISK_ACTIONS or risk_level in ["high", "高风险"]:
                msg.status = "blocked"
                db.commit()
                print(f"✅ 高风险图像已拦截: message_id={message_id}")
                
                user = register_high_risk_and_maybe_ban(db, msg.username)
                high_count = getattr(user, "high_risk_count", 0)
                
                if getattr(user, "is_banned", False):
                    await manager.broadcast(
                        room,
                        create_system_event(room, f"用户 {msg.username} 因多次发送高风险内容已被封禁。")
                    )
                else:
                    await manager.broadcast(
                        room,
                        create_system_event(room, f"图像已被拦截：检测到高风险内容（当前高风险次数：{high_count}）")
                    )
            else:
                print(f"✅ 图像已通过审核: task_id={task_id}, action={action}")
                
        finally:
            db.close()
            
    except Exception as e:
        print(f"❌ 图像检测失败: {e}")



async def forward_audio_to_monitor(room: str, message_id: int, audio_file_path: str) -> None:
    # 基于文件路径去重
    async with _processing_audio_files_lock:
        if audio_file_path in _processing_audio_files:
            print(f"Duplicate audio file {audio_file_path} already processing, skipping")
            return
        _processing_audio_files.add(audio_file_path)
    try:
        # 原有逻辑保持不变
        result = await review_audio_before_publish(audio_file_path)
        print(f"[DEBUG] full result in forward: {result}")
        print(f"[DEBUG] alert_level={result.get('alert_level')}, review_action={result.get('review_action')}")
        
        action = result.get("review_action", "pass")
        risk_level = result.get("risk_level", "low")
        
        # 广播审核结果
        await manager.broadcast(
            room,
            create_moderation_event(
                room=room,
                message_id=message_id,
                task_id=result.get("task_id", 0),
                moderation_action=action,
                moderation_category=result.get("review_category"),
                confidence=result.get("confidence"),
                hits=result.get("hits", []),
            ),
        )
        
        from backend.database import SessionLocal
        db = SessionLocal()
        try:
            msg = db.get(Message, message_id)
            if not msg:
                return
            
            # 中风险累计
            if action == "review" or risk_level in ["medium", "中风险"]:
                user = register_medium_risk_and_maybe_ban(db, msg.username)
                medium_count = getattr(user, "medium_risk_count", 0)
                remaining = 10 - medium_count
                remaining = max(remaining, 0)
                
                if getattr(user, "is_banned", False):
                    await manager.broadcast(
                        room,
                        create_system_event(room, f"用户 {msg.username} 因多次发送中风险内容已被封禁。")
                    )
                else:
                    warning_msg = f"⚠️ 你的语音包含中风险内容，当前中风险次数 {medium_count}/10，再触发 {remaining} 次将被封号。"
                    await manager.broadcast(
                        room,
                        create_system_event(room, warning_msg)
                    )
                    print(f"用户 {msg.username} 中风险次数: {medium_count}")
            
            # 高风险：拦截
            if action == "block" or risk_level in ["high", "高风险"]:
                db.delete(msg)
                db.commit()
                print(f"✅ 高风险音频已拦截: message_id={message_id}")
                
                user = register_high_risk_and_maybe_ban(db, msg.username)
                high_count = getattr(user, "high_risk_count", 0)
                
                if getattr(user, "is_banned", False):
                    await manager.broadcast(
                        room,
                        create_system_event(room, f"用户 {msg.username} 因多次发送高风险内容已被封禁。")
                    )
                else:
                    await manager.broadcast(
                        room,
                        create_system_event(room, f"音频已被拦截：检测到高风险内容（当前高风险次数：{high_count}）")
                    )
            else:
                print(f"✅ 音频已通过审核: action={action}")
                
        finally:
            db.close()
    finally:
        async with _processing_audio_files_lock:
            _processing_audio_files.discard(audio_file_path)