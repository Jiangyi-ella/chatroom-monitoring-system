# file: chatroom/backend/app.py

import json
import os
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from backend.database import Base, SessionLocal, engine
from backend.schemas import RoomSnapshot, UserSummary
from backend.services import (
    create_error_event,
    create_presence_event,
    create_system_event,
    ensure_user_not_banned,
    fetch_recent_messages,
    is_high_risk_media_result,
    is_high_risk_text_result,
    get_banned_users,
    manager,
    register_high_risk_and_maybe_ban,
    register_medium_risk_and_maybe_ban,
    remove_media_file,
    review_audio_before_publish,
    review_image_before_publish,
    review_text_before_publish,
    save_media_file_for_review,
    save_media_message_from_file,
    save_text_message,
    upsert_user,
)

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
MEDIA_DIR = BASE_DIR / "data" / "uploads"


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Chatroom Monitoring Source", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:8000",
        "http://localhost:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")
app.mount("/media", StaticFiles(directory=MEDIA_DIR), name="media")


@app.get("/")
async def index():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/healthz")
async def healthz():
    return {"status": "ok"}


@app.get("/api/rooms/{room}/snapshot", response_model=RoomSnapshot)
async def room_snapshot(room: str, limit: int = Query(default=50, ge=1, le=200)):
    db = SessionLocal()
    try:
        messages = fetch_recent_messages(db, room, limit=limit)
        users = [UserSummary(username=name, online=True) for name in manager.list_users(room)]
        return RoomSnapshot(room=room, users=users, messages=messages)
    finally:
        db.close()

@app.get("/api/admin/banned-users")
async def banned_users(limit: int = Query(default=50, ge=1, le=200)):
    db = SessionLocal()
    try:
        return get_banned_users(db, limit=limit)
    finally:
        db.close()

# 把聊天室的内容传至后端
@app.websocket("/ws/chat")
async def websocket_chat(
    websocket: WebSocket,
    room: str = Query(...),
    username: str = Query(...),
):
    room = room.strip() or "monitor-room"
    username = username.strip()

    if not username:
        await websocket.close(code=4000, reason="Username is required")
        return

    db = SessionLocal()
    connected = False

    try:
        try:
            await manager.connect(room, username, websocket)
            connected = True
        except ValueError as exc:
            await websocket.accept()
            await websocket.send_json({"type": "error", "content": str(exc)})
            await websocket.close(code=4001, reason=str(exc))
            return

        upsert_user(db, username)

        try:
            ensure_user_not_banned(db, username)
        except PermissionError:
            await websocket.send_json(
                create_error_event(room, "你的账号已被封禁，无法继续连接。")
            )
            await websocket.close(code=4003, reason="banned")
            return

        await manager.broadcast(room, create_system_event(room, f"{username} joined the room"))
        await manager.broadcast(room, create_presence_event(room, manager.list_users(room)))

        while True:
            raw = await websocket.receive_text()
            payload = json.loads(raw)
            message_type = payload.get("type")
            print(f"[DEBUG] Received message type: {message_type}") 

            if message_type == "text":
                content = str(payload.get("content") or "").strip()
                client_message_id = str(payload.get("client_message_id") or "").strip() or None

                if not content:
                    continue

                try:
                    ensure_user_not_banned(db, username)
                except PermissionError:
                    await websocket.send_json(
                        create_error_event(
                            room,
                            "你的账号已被封禁，无法继续发言。",
                            client_message_id=client_message_id,
                        )
                    )
                    await websocket.close(code=4003, reason="banned")
                    break

                try:
                    moderation = await review_text_before_publish(content, username)
                    
                    # 中风险添加警告标识
                    action = str(moderation.get("review_action") or "").lower()
                    if action == "review":
                        content = '<span style="background:#ffc53d; color:#000; padding:2px 6px; border-radius:12px; font-size:12px; font_weight:bold; margin-right:8px;">⚠️ 警告</span> ' + content
                except Exception as exc:
                    await websocket.send_json(
                        create_error_event(
                            room,
                            f"文本审核失败，消息未发送：{exc}",
                            client_message_id=client_message_id,
                        )
                    )
                    continue


                # 处理中风险（累计次数，不拦截消息)
                action = str(moderation.get("review_action") or "").lower()
                warning_msg = None  # 初始化提示变量
                if action == "review":
                    user = register_medium_risk_and_maybe_ban(db, username)
                    medium_count = int(getattr(user, "medium_risk_count", 0) or 0)
                    remaining = 10 - medium_count
                    remaining = max(remaining, 0)
                    
                    if bool(getattr(user, "is_banned", False)):
                        await websocket.send_json(
                            create_error_event(
                                room,
                                f"检测到中风险内容，消息已发送。你的中风险次数已超过 10 次，账号已被封禁。",
                                client_message_id=client_message_id,
                            )
                        )
                        await manager.disconnect(room, username)
                        connected = False
                        await websocket.close(code=4003, reason="banned")
                        await manager.broadcast(
                            room,
                            create_system_event(room, f"用户 {username} 因多次发送中风险内容已被封禁。"),
                        )
                        await manager.broadcast(
                            room,
                            create_presence_event(room, manager.list_users(room)),
                        )
                        break
                    else:
                        # 先保存提示语，不立即发送
                        warning_msg = f"⚠️ 你的消息包含中风险内容，当前中风险次数 {medium_count}/10，再触发 {remaining} 次将被封号。"
                        print(f"用户 {username} 中风险次数: {medium_count}")



                # 处理高风险
                if is_high_risk_text_result(moderation):
                    user = register_high_risk_and_maybe_ban(db, username)
                    high_count = int(getattr(user, "high_risk_count", 0) or 0)

                    if bool(getattr(user, "is_banned", False)):
                        await websocket.send_json(
                            create_error_event(
                                room,
                                f"检测到高风险内容，消息已拦截。你的高风险次数为 {high_count}，已超过 5 次，账号已封禁。",
                                client_message_id=client_message_id,
                            )
                        )
                        await manager.disconnect(room, username)
                        connected = False
                        await websocket.close(code=4003, reason="banned")
                        await manager.broadcast(
                            room,
                            create_system_event(room, f"用户 {username} 因多次发送高风险内容已被封禁。"),
                        )
                        await manager.broadcast(
                            room,
                            create_presence_event(room, manager.list_users(room)),
                        )
                        break

                    await websocket.send_json(
                        create_error_event(
                            room,
                            f"检测到高风险内容，消息已拦截。当前高风险次数：{high_count}。",
                            client_message_id=client_message_id,
                        )
                    )
                    continue

                
                event = save_text_message(
                    db=db,
                    room=room,
                    username=username,
                    content=content,
                    auto_submit_moderation=False,
                    client_message_id=client_message_id,
                )
                await manager.broadcast(room, event)

                if warning_msg:
                    await websocket.send_json(create_system_event(room, warning_msg))
                
                continue
            
            import time

            # 处理图像与语音，收到消息后保存临时文件，并提交审核，处理中高风险内容后保存并发送提示
            if message_type in {"image", "voice"}:
                file_name = payload.get("file_name", "")
                mime_type = payload.get("mime_type", "application/octet-stream")
                content_base64 = payload.get("content_base64", "")
                client_message_id = str(payload.get("client_message_id") or "").strip() or None
                media_label = "图片" if message_type == "image" else "语音"
                temp_file_path = None
                warning_msg = None  # 初始化提示变量
                action = None  # 初始化 action 变量

                # 封号后不能发言
                try:
                    ensure_user_not_banned(db, username)
                except PermissionError:
                    await websocket.send_json(
                        create_error_event(
                            room,
                            "你的账号已被封禁，无法继续发言。",
                            client_message_id=client_message_id,
                        )
                    )
                    await websocket.close(code=4003, reason="banned")
                    break
                

                # 保存临时文件
                try:
                    temp_file_path = save_media_file_for_review(
                        message_type=message_type,
                        file_name=file_name,
                        content_base64=content_base64,
                    )

                    if message_type == "image":
                        moderation = await review_image_before_publish(str(temp_file_path), username)
                    else:
                        moderation = await review_audio_before_publish(str(temp_file_path), username)

                    # 中风险添加警告标识 
                    action = str(moderation.get("review_action") or "").lower()
                    if action == "review":
                        file_name = "⚠️警告 " + file_name

                    # 中风险累计（先不发送提示）
                    if action == "review":
                        user = register_medium_risk_and_maybe_ban(db, username)
                        medium_count = int(getattr(user, "medium_risk_count", 0) or 0)
                        remaining = 10 - medium_count
                        remaining = max(remaining, 0)
                        
                        if not getattr(user, "is_banned", False):
                            warning_msg = f"⚠️ 你的{media_label}包含中风险内容，当前中风险次数 {medium_count}/10，再触发 {remaining} 次将被封号。"
                            print(f"用户 {username} 中风险次数: {medium_count}")

                except Exception as exc:
                    remove_media_file(temp_file_path)
                    await websocket.send_json(
                        create_error_event(
                            room,
                            f"{media_label}审核失败，消息未发送：{exc}",
                            client_message_id=client_message_id,
                        )
                    )
                    continue

                # 处理高风险
                if is_high_risk_media_result(moderation):
                    user = register_high_risk_and_maybe_ban(db, username)
                    high_count = int(getattr(user, "high_risk_count", 0) or 0)

                    if bool(getattr(user, "is_banned", False)):
                        await websocket.send_json(
                            create_error_event(
                                room,
                                f"检测到高风险{media_label}内容，消息已拦截。你的高风险次数为 {high_count}，已超过 5 次，账号已封禁。",
                                client_message_id=client_message_id,
                            )
                        )
                        await manager.disconnect(room, username)
                        connected = False
                        await websocket.close(code=4003, reason="banned")
                        await manager.broadcast(
                            room,
                            create_system_event(room, f"用户 {username} 因多次发送高风险内容已被封禁。"),
                        )
                        await manager.broadcast(
                            room,
                            create_presence_event(room, manager.list_users(room)),
                        )
                        break

                    await websocket.send_json(
                        create_error_event(
                            room,
                            f"检测到高风险{media_label}内容，消息已拦截。当前高风险次数：{high_count}。",
                            client_message_id=client_message_id,
                        )
                    )
                    continue

                # 保存消息
                try:
                    event = save_media_message_from_file(
                        db=db,
                        room=room,
                        username=username,
                        message_type=message_type,
                        file_name=file_name,
                        mime_type=mime_type,
                        absolute_path=temp_file_path,
                        client_message_id=client_message_id,
                    )
                except Exception as exc:
                    remove_media_file(temp_file_path)
                    await websocket.send_json(
                        create_error_event(
                            room,
                            f"{media_label}保存失败，消息未发送：{exc}",
                            client_message_id=client_message_id,
                        )
                    )
                    continue

                # 先广播消息
                await manager.broadcast(room, event)

                # 消息发送后再发送中风险提示
                if warning_msg:
                    await websocket.send_json(create_system_event(room, warning_msg))

                continue

            await websocket.send_json(
                {"type": "error", "content": f"Unsupported message type: {message_type}"}
            )

    except ValueError as exc:
        await websocket.send_json({"type": "error", "content": str(exc)})
    except WebSocketDisconnect:
        pass
    finally:
        db.close()
        if connected:
            await manager.disconnect(room, username)
            await manager.broadcast(room, create_system_event(room, f"{username} left the room"))
            await manager.broadcast(room, create_presence_event(room, manager.list_users(room)))


def run() -> None:
    host = os.getenv("CHATROOM_HOST", "127.0.0.1")
    port = int(os.getenv("CHATROOM_PORT", "8001"))
    uvicorn.run("backend.app:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    run()